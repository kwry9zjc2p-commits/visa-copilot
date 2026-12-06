from fastapi import Depends, HTTPException, status, Request
from jose import JWTError, jwt
from passlib.context import CryptContext
from sqlalchemy.orm import Session
from .database import get_db
from .models import User
from .token_store import is_revoked
import os
import uuid
from datetime import datetime, timedelta, timezone

SECRET_KEY = os.getenv("JWT_SECRET", "change_me")
REFRESH_SECRET = os.getenv("JWT_REFRESH_SECRET", "change_me_refresh")
ALGORITHM = os.getenv("JWT_ALG", "HS256")
MFA_CHALLENGE_MINUTES = 5
pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")


def hash_password(p):
    return pwd_context.hash(p)


def verify_password(p, h):
    return pwd_context.verify(p, h)


def access_minutes() -> int:
    return int(os.getenv("ACCESS_TOKEN_EXPIRE_MINUTES", 15))


def refresh_days() -> int:
    return int(os.getenv("REFRESH_TOKEN_EXPIRE_DAYS", 7))


def _encode(data: dict, lifetime: timedelta, token_type: str, key: str) -> str:
    to_encode = data.copy()
    to_encode.update({"exp": datetime.now(timezone.utc) + lifetime, "type": token_type, "jti": uuid.uuid4().hex})
    return jwt.encode(to_encode, key, algorithm=ALGORITHM)


def create_access_token(data: dict):
    return _encode(data, timedelta(minutes=access_minutes()), "access", SECRET_KEY)


def create_refresh_token(data: dict):
    return _encode(data, timedelta(days=refresh_days()), "refresh", REFRESH_SECRET)


def create_mfa_challenge_token(user_id: int, jti: str, expires_at: datetime) -> str:
    """Signed proof that the password step succeeded. Bound to one stored, single-use challenge."""
    payload = {"sub": str(user_id), "type": "mfa_challenge", "jti": jti, "exp": expires_at}
    return jwt.encode(payload, SECRET_KEY, algorithm=ALGORITHM)


def decode_token(token: str, key: str, verify_exp: bool = True) -> dict:
    return jwt.decode(token, key, algorithms=[ALGORITHM], options={"verify_exp": verify_exp})


def get_current_user(request: Request, db: Session = Depends(get_db)):
    token = request.cookies.get("vc_token")
    if not token:
        raise HTTPException(status_code=401, detail="Not authenticated")
    creds = HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid credentials")
    try:
        payload = decode_token(token, SECRET_KEY)
    except JWTError:
        raise creds
    if payload.get("type") != "access" or payload.get("sub") is None:
        raise creds
    if is_revoked(db, payload.get("jti")):
        raise HTTPException(status_code=401, detail="Token revoked")
    user = db.query(User).filter(User.email == payload["sub"]).first()
    if user is None:
        raise creds
    return user


def get_current_admin(user: User = Depends(get_current_user)):
    if not user.is_admin:
        raise HTTPException(status_code=403, detail="Admin access required")
    return user
