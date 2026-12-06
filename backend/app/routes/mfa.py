from fastapi import APIRouter,Depends,HTTPException,Request
from sqlalchemy.orm import Session
from pyotp import TOTP,random_base32
from pydantic import BaseModel
import qrcode,io,base64
from ..database import get_db
from ..models import User
from ..auth import get_current_user
router=APIRouter(prefix="/api/mfa",tags=["mfa"])
class MfaCode(BaseModel):
    code:str
@router.post("/setup")
def setup(request:Request,db:Session=Depends(get_db),user=Depends(get_current_user)):
    secret=random_base32()
    user.mfa_secret=secret
    user.mfa_enabled=False
    db.commit()
    uri=TOTP(secret).provisioning_uri(name=user.email,issuer_name="CopilotePME")
    img=qrcode.make(uri)
    buf=io.BytesIO();img.save(buf,format="PNG")
    b64=base64.b64encode(buf.getvalue()).decode()
    return {"secret":secret,"qr_base64":b64}
@router.post("/verify")
def verify(payload:MfaCode,request:Request,db:Session=Depends(get_db),user=Depends(get_current_user)):
    if not user.mfa_secret: raise HTTPException(400,"MFA not set up")
    totp=TOTP(user.mfa_secret)
    if not totp.verify(payload.code,valid_window=1): raise HTTPException(401,"Invalid code")
    user.mfa_enabled=True
    db.commit()
    return {"message":"MFA enabled"}
@router.post("/disable")
def disable(payload:MfaCode,request:Request,db:Session=Depends(get_db),user=Depends(get_current_user)):
    if not user.mfa_enabled: raise HTTPException(400,"MFA not enabled")
    totp=TOTP(user.mfa_secret)
    if not totp.verify(payload.code,valid_window=1): raise HTTPException(401,"Invalid code")
    user.mfa_enabled=False
    user.mfa_secret=None
    db.commit()
    return {"message":"MFA disabled"}
