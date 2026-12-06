from datetime import datetime, timedelta, timezone
import os
import re
import uuid

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.security import OAuth2PasswordRequestForm
from jose import JWTError
from pydantic import BaseModel
from sqlalchemy.orm import Session

from ..auth import (
    MFA_CHALLENGE_MINUTES,
    REFRESH_SECRET,
    SECRET_KEY,
    access_minutes,
    create_access_token,
    create_mfa_challenge_token,
    create_refresh_token,
    decode_token,
    hash_password,
    refresh_days,
    verify_password,
)
from ..automation.catalog import SECTORS
from ..database import get_db
from ..models import AuthChallenge, User
from ..schemas import UserCreate
from ..security import decrypt_secret, verify_totp
from ..token_store import is_revoked, revoke

router = APIRouter(prefix="/api/auth", tags=["auth"])
MFA_COOKIE = "vc_mfa"
MFA_MAX_ATTEMPTS = 5


class MFAVerify(BaseModel):
    code: str
    # Kept for compatibility with the existing frontend. It is never sufficient on its own:
    # the signed challenge cookie set by /login is what identifies the user.
    email: str | None = None


def _secure() -> bool:
    return os.getenv("ENV", "dev").strip().lower() not in {"dev", "development", "test", "local"}


def set_cookies(response: Response, access: str, refresh: str):
    secure = _secure()
    response.set_cookie(key="vc_token", value=access, httponly=True, secure=secure, samesite="lax", max_age=60 * access_minutes())
    response.set_cookie(key="vc_refresh", value=refresh, httponly=True, secure=secure, samesite="lax", max_age=60 * 60 * 24 * refresh_days(), path="/api/auth")


def issue_session(response: Response, user: User):
    access = create_access_token({"sub": user.email, "is_admin": user.is_admin})
    refresh = create_refresh_token({"sub": user.email})
    set_cookies(response, access, refresh)


def validate_password(p: str):
    if len(p) < 8: raise HTTPException(400, "Password too short (min 8)")
    if not re.search(r"[A-Z]", p): raise HTTPException(400, "Password must contain uppercase")
    if not re.search(r"[a-z]", p): raise HTTPException(400, "Password must contain lowercase")
    if not re.search(r"[0-9]", p): raise HTTPException(400, "Password must contain digit")


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _utc(value: datetime) -> datetime:
    return value if value.tzinfo else value.replace(tzinfo=timezone.utc)


@router.post("/register")
def register(user: UserCreate, response: Response, db: Session = Depends(get_db)):
    validate_password(user.password)
    if db.query(User).filter(User.email == user.email).first(): raise HTTPException(400, "Email already registered")
    sector = user.business_sector
    if sector is not None and sector not in SECTORS: raise HTTPException(400, "Unknown business sector")
    u = User(email=user.email, hashed_password=hash_password(user.password), business_sector=sector)
    db.add(u); db.commit(); db.refresh(u)
    issue_session(response, u)
    return {"message": "registered"}


@router.post("/login")
def login(response: Response, form: OAuth2PasswordRequestForm = Depends(), db: Session = Depends(get_db)):
    u = db.query(User).filter(User.email == form.username).first()
    if not u or not verify_password(form.password, u.hashed_password): raise HTTPException(401, "Invalid credentials")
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
        claims = decode_token(token, SECRET_KEY)
    except JWTError:
        raise invalid
    if claims.get("type") != "mfa_challenge":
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

    step = verify_totp(decrypt_secret(u.mfa_secret), payload.code, u.mfa_last_step)
    if step is None:
        challenge.attempts += 1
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
    u.mfa_last_step = step
    db.commit()
    response.delete_cookie(key=MFA_COOKIE, path="/api/auth")
    issue_session(response, u)
    return {"message": "logged_in"}


@router.post("/refresh")
def refresh(request: Request, response: Response, db: Session = Depends(get_db)):
    token = request.cookies.get("vc_refresh")
    if not token: raise HTTPException(401, "No refresh token")
    try:
        payload = decode_token(token, REFRESH_SECRET)
    except JWTError:
        raise HTTPException(401, "Invalid refresh token")
    if payload.get("type") != "refresh": raise HTTPException(401, "Invalid token type")
    if is_revoked(db, payload.get("jti")): raise HTTPException(401, "Refresh token revoked")
    u = db.query(User).filter(User.email == payload.get("sub")).first()
    if not u: raise HTTPException(401, "User not found")
    revoke(db, payload.get("jti"), datetime.fromtimestamp(payload["exp"], timezone.utc))
    issue_session(response, u)
    return {"message": "refreshed"}


def _revoke_cookie(db: Session, token: str | None, key: str) -> None:
    if not token:
        return
    try:
        claims = decode_token(token, key, verify_exp=False)
    except JWTError:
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
