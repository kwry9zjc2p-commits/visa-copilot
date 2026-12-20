"""JWT sessions (PyJWT) and password hashing.

Every token carries an issuer, an audience, a type, an identifier (``jti``), issue/expiry
dates and, for sessions, the account id (``uid``) and session version (``ver``). Decoding
checks all of them: an expired token, a token of another type (refresh used as access, MFA
challenge used as session...), another audience or issuer, or a token issued before the
account's sessions were invalidated is refused.
"""

from fastapi import Depends, HTTPException, status, Request
import jwt
from jwt import InvalidTokenError
from passlib.context import CryptContext
from sqlalchemy import func
from sqlalchemy.orm import Session
from .database import get_db
from .models import User
from .token_store import is_revoked
import os
import uuid
from datetime import datetime, timedelta, timezone

SECRET_KEY = os.getenv("JWT_SECRET", "change_me")
REFRESH_SECRET = os.getenv("JWT_REFRESH_SECRET", "change_me_refresh")
ALLOWED_ALGORITHMS = {"HS256", "HS384", "HS512"}
ALGORITHM = os.getenv("JWT_ALG", "HS256")
ISSUER = os.getenv("JWT_ISSUER", "copilote-pme")
SESSION_AUDIENCE = "copilote-pme-api"
MFA_AUDIENCE = "copilote-pme-mfa"
MFA_CHALLENGE_MINUTES = 5
REQUIRED_CLAIMS = ["exp", "iat", "iss", "aud", "sub", "jti", "type"]
PASSWORD_MIN_LENGTH = 15
PASSWORD_MAX_LENGTH = 128
BCRYPT_MAX_BYTES = 72
pwd_context = CryptContext(
    schemes=["argon2", "bcrypt"],
    deprecated=["bcrypt"],
    argon2__type="ID",
    argon2__memory_cost=19456,
    argon2__rounds=2,
    argon2__parallelism=1,
)
_DUMMY_PASSWORD = "not-a-real-password-" + uuid.uuid4().hex
_DUMMY_ARGON2_HASH = pwd_context.hash(_DUMMY_PASSWORD, scheme="argon2")
_DUMMY_BCRYPT_HASH = pwd_context.hash(_DUMMY_PASSWORD, scheme="bcrypt")

# Kept for the existing imports: JWT decoding errors.
JWTError = InvalidTokenError


def hash_password(password: str) -> str:
    return pwd_context.hash(password)


def _safe_verify(password: str, encoded_hash: str) -> bool:
    try:
        return pwd_context.verify(password, encoded_hash)
    except (TypeError, ValueError):
        return False


def verify_password(password: str, encoded_hash: str) -> bool:
    """Verify a hash without allowing bcrypt's 72-byte truncation to match a longer input."""
    try:
        if pwd_context.identify(encoded_hash) == "bcrypt" and len(password.encode("utf-8")) >= BCRYPT_MAX_BYTES:
            return False
    except (TypeError, ValueError):
        return False
    return _safe_verify(password, encoded_hash)


def _dummy_password_work() -> None:
    """Do one comparison per supported scheme, regardless of whether an account exists."""
    _safe_verify(_DUMMY_PASSWORD, _DUMMY_ARGON2_HASH)
    _safe_verify(_DUMMY_PASSWORD, _DUMMY_BCRYPT_HASH)


def verify_password_or_dummy(password: str, user: User | None) -> bool:
    """Equalize Argon2/bcrypt work for unknown accounts and migrate valid legacy hashes."""
    if user is None or len(password) > PASSWORD_MAX_LENGTH:
        _dummy_password_work()
        return False
    try:
        scheme = pwd_context.identify(user.hashed_password)
        password_bytes = password.encode("utf-8")
    except (TypeError, ValueError):
        scheme = None
        password_bytes = b""
    if scheme not in {"argon2", "bcrypt"} or (scheme == "bcrypt" and len(password_bytes) >= BCRYPT_MAX_BYTES):
        _dummy_password_work()
        return False

    valid = _safe_verify(password, user.hashed_password)
    if scheme == "argon2":
        _safe_verify(_DUMMY_PASSWORD, _DUMMY_BCRYPT_HASH)
    else:
        _safe_verify(_DUMMY_PASSWORD, _DUMMY_ARGON2_HASH)
    if valid and pwd_context.needs_update(user.hashed_password):
        user.hashed_password = hash_password(password)
    return valid


def normalize_email(value: str) -> str:
    return (value or "").strip().lower()


def find_user_by_email(db: Session, email: str) -> User | None:
    return db.query(User).filter(func.lower(User.email) == normalize_email(email)).first()


def access_minutes() -> int:
    return int(os.getenv("ACCESS_TOKEN_EXPIRE_MINUTES", 15))


def refresh_days() -> int:
    return int(os.getenv("REFRESH_TOKEN_EXPIRE_DAYS", 7))


def _algorithm() -> str:
    if ALGORITHM not in ALLOWED_ALGORITHMS:
        raise RuntimeError("JWT_ALG must be HS256, HS384 or HS512")
    return ALGORITHM


def _encode(claims: dict, lifetime: timedelta, token_type: str, key: str, audience: str = SESSION_AUDIENCE) -> str:
    now = datetime.now(timezone.utc)
    payload = dict(claims)
    payload.update({
        "iss": ISSUER, "aud": audience, "type": token_type, "jti": uuid.uuid4().hex,
        "iat": now, "exp": now + lifetime,
    })
    return jwt.encode(payload, key, algorithm=_algorithm())


def session_claims(user: User) -> dict:
    return {"sub": user.email, "uid": user.id, "ver": user.token_version or 0, "is_admin": bool(user.is_admin)}


def create_access_token(data: dict):
    return _encode(data, timedelta(minutes=access_minutes()), "access", SECRET_KEY)


def create_refresh_token(data: dict):
    claims = {k: v for k, v in data.items() if k != "is_admin"}
    return _encode(claims, timedelta(days=refresh_days()), "refresh", REFRESH_SECRET)


def create_mfa_challenge_token(user_id: int, jti: str, expires_at: datetime) -> str:
    """Signed proof that the password step succeeded. Bound to one stored, single-use challenge."""
    payload = {
        "sub": str(user_id), "type": "mfa_challenge", "jti": jti, "exp": expires_at,
        "iat": datetime.now(timezone.utc), "iss": ISSUER, "aud": MFA_AUDIENCE,
    }
    return jwt.encode(payload, SECRET_KEY, algorithm=_algorithm())


def decode_token(token: str, key: str, verify_exp: bool = True, audience: str = SESSION_AUDIENCE,
                 expected_type: str | None = None) -> dict:
    claims = jwt.decode(
        token, key, algorithms=[_algorithm()], audience=audience, issuer=ISSUER,
        options={"verify_exp": verify_exp, "require": REQUIRED_CLAIMS},
        leeway=0,
    )
    if expected_type is not None and claims.get("type") != expected_type:
        raise InvalidTokenError("unexpected token type")
    return claims


def user_for_session(db: Session, claims: dict) -> User | None:
    """The account a session token belongs to, or None if it was replaced or invalidated."""
    user = db.get(User, claims.get("uid")) if isinstance(claims.get("uid"), int) else None
    if user is None or user.email != claims.get("sub"):
        return None
    if (user.token_version or 0) != claims.get("ver"):
        return None
    return user


def get_current_user(request: Request, db: Session = Depends(get_db)):
    token = request.cookies.get("vc_token")
    if not token:
        raise HTTPException(status_code=401, detail="Not authenticated")
    creds = HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid credentials")
    try:
        payload = decode_token(token, SECRET_KEY, expected_type="access")
    except InvalidTokenError:
        raise creds
    if is_revoked(db, payload.get("jti")):
        raise HTTPException(status_code=401, detail="Token revoked")
    user = user_for_session(db, payload)
    if user is None:
        raise creds
    return user


def get_current_admin(user: User = Depends(get_current_user)):
    if not user.is_admin:
        raise HTTPException(status_code=403, detail="Admin access required")
    return user


def invalidate_sessions(user: User) -> None:
    """Every access/refresh token issued before this call stops working (caller commits)."""
    user.token_version = (user.token_version or 0) + 1
