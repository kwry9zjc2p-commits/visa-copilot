from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from pyotp import TOTP, random_base32
from pydantic import BaseModel
import qrcode, io, base64
from ..database import get_db
from ..auth import get_current_user
from ..security import decrypt_secret, encrypt_secret, verify_totp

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


def _check(user, code: str):
    step = verify_totp(decrypt_secret(user.mfa_secret), code, user.mfa_last_step)
    if step is None:
        raise HTTPException(401, "Invalid code")
    user.mfa_last_step = step


@router.post("/verify")
def verify(payload: MfaCode, db: Session = Depends(get_db), user=Depends(get_current_user)):
    if not user.mfa_secret: raise HTTPException(400, "MFA not set up")
    if user.mfa_enabled: return {"message": "MFA enabled"}
    _check(user, payload.code)
    user.mfa_enabled = True
    db.commit()
    return {"message": "MFA enabled"}


@router.post("/disable")
def disable(payload: MfaCode, db: Session = Depends(get_db), user=Depends(get_current_user)):
    if not user.mfa_enabled: raise HTTPException(400, "MFA not enabled")
    _check(user, payload.code)
    user.mfa_enabled = False
    user.mfa_secret = None
    db.commit()
    return {"message": "MFA disabled"}
