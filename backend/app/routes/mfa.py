from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy.orm import Session
from pyotp import TOTP, random_base32
from pydantic import BaseModel
import qrcode, io, base64
from ..database import get_db
from ..auth import get_current_user, invalidate_sessions
from .. import rate_limit
from ..security import advance_totp_step, decrypt_secret, encrypt_secret, verify_totp

router = APIRouter(prefix="/api/mfa", tags=["mfa"])


class MfaCode(BaseModel):
    code: str


@router.post("/setup")
def setup(db: Session = Depends(get_db), user=Depends(get_current_user)):
    # Re-running setup used to silently switch MFA off. Disabling now always requires a code.
    if user.mfa_enabled:
        raise HTTPException(409, "MFA already enabled: disable it with a valid code first")
    secret = random_base32()
    user.mfa_secret = encrypt_secret(secret)
    user.mfa_last_step = None
    db.commit()
    uri = TOTP(secret).provisioning_uri(name=user.email, issuer_name="CopilotePME")
    img = qrcode.make(uri)
    buf = io.BytesIO(); img.save(buf, format="PNG")
    return {"secret": secret, "qr_base64": base64.b64encode(buf.getvalue()).decode()}


def _check(db: Session, user, code: str):
    """Verify a TOTP code; wrong codes count against the same per-account limit as the login step."""
    limit = rate_limit.mfa_account_limit()
    if not rate_limit.consume(db, limit, str(user.id)):
        raise HTTPException(429, rate_limit.TOO_MANY)
    step = verify_totp(decrypt_secret(user.mfa_secret), code, user.mfa_last_step)
    if step is None:
        raise HTTPException(401, "Invalid code")
    if not advance_totp_step(db, user.id, step):
        db.rollback()
        raise HTTPException(401, "Invalid code")
    rate_limit.reset(db, limit, str(user.id), commit=False)


def _reissue(response: Response, db: Session, user) -> None:
    """Security setting changed: other sessions are invalidated, the current one is renewed."""
    from .auth import issue_session

    invalidate_sessions(user)
    db.commit()
    db.refresh(user)
    issue_session(response, user)


@router.post("/verify")
def verify(payload: MfaCode, response: Response, db: Session = Depends(get_db), user=Depends(get_current_user)):
    if not user.mfa_secret: raise HTTPException(400, "MFA not set up")
    if user.mfa_enabled: return {"message": "MFA enabled"}
    _check(db, user, payload.code)
    user.mfa_enabled = True
    _reissue(response, db, user)
    return {"message": "MFA enabled"}


@router.post("/disable")
def disable(payload: MfaCode, response: Response, db: Session = Depends(get_db), user=Depends(get_current_user)):
    if not user.mfa_enabled: raise HTTPException(400, "MFA not enabled")
    _check(db, user, payload.code)
    user.mfa_enabled = False
    user.mfa_secret = None
    _reissue(response, db, user)
    return {"message": "MFA disabled"}
