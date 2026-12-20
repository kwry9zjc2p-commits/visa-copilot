from datetime import datetime, timedelta, timezone
import os
import uuid

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.security import OAuth2PasswordRequestForm
from pydantic import BaseModel
from sqlalchemy.orm import Session

from ..auth import (
    MFA_CHALLENGE_MINUTES,
    PASSWORD_MAX_LENGTH,
    PASSWORD_MIN_LENGTH,
    REFRESH_SECRET,
    SECRET_KEY,
    access_minutes,
    create_access_token,
    create_mfa_challenge_token,
    create_refresh_token,
    MFA_AUDIENCE,
    JWTError,
    decode_token,
    find_user_by_email,
    get_current_user,
    hash_password,
    invalidate_sessions,
    normalize_email,
    refresh_days,
    session_claims,
    user_for_session,
    verify_password_or_dummy,
)
from .. import rate_limit
from ..automation.catalog import SECTORS
from ..database import get_db
from ..models import AuthChallenge, User
from ..schemas import UserCreate
from ..security import advance_totp_step, decrypt_secret, verify_totp
from ..token_store import consume as consume_token, is_revoked, revoke

router = APIRouter(prefix="/api/auth", tags=["auth"])
MFA_COOKIE = "vc_mfa"
MFA_MAX_ATTEMPTS = 5


class MFAVerify(BaseModel):
    code: str
    # Kept for compatibility with the existing frontend. It is never sufficient on its own:
    # the signed challenge cookie set by /login is what identifies the user.
    email: str | None = None


LOCAL_ENVIRONMENTS = {"dev", "development", "test", "local"}


def environment() -> str:
    # Fail closed: without an explicit local ENV, production rules apply (Secure cookies, checks).
    return os.getenv("ENV", "production").strip().lower()


def _secure() -> bool:
    return environment() not in LOCAL_ENVIRONMENTS


def client_ip(request: Request) -> str:
    # Behind a reverse proxy, run uvicorn with --proxy-headers --forwarded-allow-ips=<proxy ip>.
    return request.client.host if request.client else "unknown"


def set_cookies(response: Response, access: str, refresh: str):
    secure = _secure()
    response.set_cookie(key="vc_token", value=access, httponly=True, secure=secure, samesite="lax", max_age=60 * access_minutes())
    response.set_cookie(key="vc_refresh", value=refresh, httponly=True, secure=secure, samesite="lax", max_age=60 * 60 * 24 * refresh_days(), path="/api/auth")


def issue_session(response: Response, user: User):
    claims = session_claims(user)
    access = create_access_token(claims)
    refresh = create_refresh_token(claims)
    set_cookies(response, access, refresh)


def validate_password(p: str):
    if len(p) < PASSWORD_MIN_LENGTH:
        raise HTTPException(400, f"Password must be at least {PASSWORD_MIN_LENGTH} characters")
    if len(p) > PASSWORD_MAX_LENGTH:
        raise HTTPException(400, f"Password must be at most {PASSWORD_MAX_LENGTH} characters")
    try:
        p.encode("utf-8")
    except UnicodeEncodeError:
        raise HTTPException(400, "Password contains invalid Unicode")


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _utc(value: datetime) -> datetime:
    return value if value.tzinfo else value.replace(tzinfo=timezone.utc)


@router.post("/register")
def register(user: UserCreate, request: Request, response: Response, db: Session = Depends(get_db)):
    rate_limit.enforce(db, rate_limit.register_ip_limit(), client_ip(request))
    validate_password(user.password)
    email = normalize_email(user.email)
    # Self-service sign-up has to say the address is taken; the per-IP limit above slows enumeration.
    if find_user_by_email(db, email): raise HTTPException(400, "Email already registered")
    sector = user.business_sector
    if sector is not None and sector not in SECTORS: raise HTTPException(400, "Unknown business sector")
    u = User(email=email, hashed_password=hash_password(user.password), business_sector=sector)
    db.add(u); db.commit(); db.refresh(u)
    issue_session(response, u)
    return {"message": "registered"}


@router.post("/login")
def login(request: Request, response: Response, form: OAuth2PasswordRequestForm = Depends(), db: Session = Depends(get_db)):
    email, ip = normalize_email(form.username), client_ip(request)
    account_limit, ip_limit = rate_limit.login_account_limit(), rate_limit.login_ip_limit()
    # Same answer whether or not the account exists, so the lock does not reveal registered e-mails.
    if not rate_limit.consume(db, account_limit, email) or not rate_limit.consume(db, ip_limit, ip):
        raise HTTPException(429, rate_limit.TOO_MANY)
    u = find_user_by_email(db, email)
    previous_hash = u.hashed_password if u is not None else None
    if not verify_password_or_dummy(form.password, u):
        raise HTTPException(401, "Invalid credentials")
    if u.hashed_password != previous_hash:
        db.commit()
    rate_limit.reset(db, account_limit, email)
    if u.mfa_enabled:
        # Password verified: hand out a short-lived, single-use challenge instead of a session.
        jti = uuid.uuid4().hex
        expires_at = _now() + timedelta(minutes=MFA_CHALLENGE_MINUTES)
        db.add(AuthChallenge(id=jti, user_id=u.id, expires_at=expires_at))
        db.commit()
        response.set_cookie(
            key=MFA_COOKIE, value=create_mfa_challenge_token(u.id, jti, expires_at), httponly=True,
            secure=_secure(), samesite="strict", max_age=60 * MFA_CHALLENGE_MINUTES, path="/api/auth",
        )
        return {"mfa_required": True, "email": u.email}
    issue_session(response, u)
    return {"message": "logged_in"}


@router.post("/mfa/verify")
def mfa_verify(payload: MFAVerify, request: Request, response: Response, db: Session = Depends(get_db)):
    """Second login step. Requires the challenge cookie issued by /login after the password check."""
    invalid = HTTPException(401, "MFA challenge missing or expired: sign in again")
    token = request.cookies.get(MFA_COOKIE)
    if not token:
        raise invalid
    try:
        claims = decode_token(token, SECRET_KEY, audience=MFA_AUDIENCE, expected_type="mfa_challenge")
    except JWTError:
        raise invalid
    challenge = db.get(AuthChallenge, claims.get("jti"))
    if (
        challenge is None
        or str(challenge.user_id) != str(claims.get("sub"))
        or challenge.consumed_at is not None
        or _utc(challenge.expires_at) < _now()
        or challenge.attempts >= MFA_MAX_ATTEMPTS
    ):
        raise invalid
    u = db.get(User, challenge.user_id)
    if u is None or not u.mfa_enabled or not u.mfa_secret:
        raise invalid
    if payload.email is not None and payload.email.strip().lower() != u.email.lower():
        raise invalid

    # Per-account limit across every challenge: new logins cannot reset the TOTP guess budget.
    mfa_limit = rate_limit.mfa_account_limit()
    if not rate_limit.consume(db, mfa_limit, str(u.id)):
        raise HTTPException(429, rate_limit.TOO_MANY)
    step = verify_totp(decrypt_secret(u.mfa_secret), payload.code, u.mfa_last_step)
    if step is None:
        db.query(AuthChallenge).filter(
            AuthChallenge.id == challenge.id,
            AuthChallenge.consumed_at.is_(None),
            AuthChallenge.attempts < MFA_MAX_ATTEMPTS,
        ).update({AuthChallenge.attempts: AuthChallenge.attempts + 1}, synchronize_session=False)
        db.commit()
        raise HTTPException(401, "Invalid code")
    # Atomic single use: only one concurrent request can consume the challenge.
    consumed = (
        db.query(AuthChallenge)
        .filter(AuthChallenge.id == challenge.id, AuthChallenge.consumed_at.is_(None))
        .update({AuthChallenge.consumed_at: _now()}, synchronize_session=False)
    )
    if consumed != 1:
        db.rollback()
        raise invalid
    if not advance_totp_step(db, u.id, step):
        db.rollback()
        raise HTTPException(401, "Invalid code")
    db.commit()
    rate_limit.reset(db, mfa_limit, str(u.id))
    response.delete_cookie(key=MFA_COOKIE, path="/api/auth")
    issue_session(response, u)
    return {"message": "logged_in"}


@router.post("/refresh")
def refresh(request: Request, response: Response, db: Session = Depends(get_db)):
    token = request.cookies.get("vc_refresh")
    if not token: raise HTTPException(401, "No refresh token")
    try:
        payload = decode_token(token, REFRESH_SECRET, expected_type="refresh")
    except JWTError:
        raise HTTPException(401, "Invalid refresh token")
    u = user_for_session(db, payload)
    if not u: raise HTTPException(401, "Invalid refresh token")
    if not consume_token(db, payload.get("jti"), datetime.fromtimestamp(payload["exp"], timezone.utc)):
        raise HTTPException(401, "Refresh token revoked")
    issue_session(response, u)
    return {"message": "refreshed"}


def _revoke_cookie(db: Session, token: str | None, key: str) -> None:
    if not token:
        return
    try:
        claims = decode_token(token, key, verify_exp=False)
    except (JWTError, RuntimeError):
        return
    if claims.get("exp"):
        revoke(db, claims.get("jti"), datetime.fromtimestamp(claims["exp"], timezone.utc))


@router.post("/logout")
def logout(request: Request, response: Response, db: Session = Depends(get_db)):
    _revoke_cookie(db, request.cookies.get("vc_token"), SECRET_KEY)
    _revoke_cookie(db, request.cookies.get("vc_refresh"), REFRESH_SECRET)
    response.delete_cookie(key="vc_token", path="/")
    response.delete_cookie(key="vc_refresh", path="/api/auth")
    response.delete_cookie(key=MFA_COOKIE, path="/api/auth")
    return {"message": "logged_out"}


def clear_session_cookies(response: Response) -> None:
    response.delete_cookie(key="vc_token", path="/")
    response.delete_cookie(key="vc_refresh", path="/api/auth")
    response.delete_cookie(key=MFA_COOKIE, path="/api/auth")


@router.post("/logout-all")
def logout_all(response: Response, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    """Invalidate every session of the account, on every device (e.g. after a suspected leak)."""
    invalidate_sessions(user)
    db.commit()
    clear_session_cookies(response)
    return {"message": "logged_out_everywhere"}
