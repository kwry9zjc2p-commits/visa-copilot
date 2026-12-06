from fastapi import APIRouter,Depends,HTTPException,Response,Request
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy.orm import Session
from jose import JWTError,jwt
from pyotp import TOTP
from pydantic import BaseModel
from ..database import get_db
from ..models import User
from ..schemas import UserCreate,Token
from ..auth import hash_password,verify_password,create_access_token,create_refresh_token
from ..token_store import revoke,is_revoked
from ..automation.catalog import SECTORS
import os,re
REFRESH_SECRET=os.getenv("JWT_REFRESH_SECRET","change_me_refresh")
ALGORITHM=os.getenv("JWT_ALG","HS256")
router=APIRouter(prefix="/api/auth",tags=["auth"])
class MFAVerify(BaseModel):
    email:str
    code:str
def set_cookies(response:Response,access:str,refresh:str):
    environment=os.getenv("ENV","dev").strip().lower()
    secure=environment not in {"dev","development","test","local"}
    response.set_cookie(key="vc_token",value=access,httponly=True,secure=secure,samesite="lax",max_age=60*15)
    response.set_cookie(key="vc_refresh",value=refresh,httponly=True,secure=secure,samesite="lax",max_age=60*60*24*7,path="/api/auth")
def validate_password(p:str):
    if len(p)<8: raise HTTPException(400,"Password too short (min 8)")
    if not re.search(r"[A-Z]",p): raise HTTPException(400,"Password must contain uppercase")
    if not re.search(r"[a-z]",p): raise HTTPException(400,"Password must contain lowercase")
    if not re.search(r"[0-9]",p): raise HTTPException(400,"Password must contain digit")
@router.post("/register")
def register(user:UserCreate,response:Response,db:Session=Depends(get_db)):
    validate_password(user.password)
    if db.query(User).filter(User.email==user.email).first(): raise HTTPException(400,"Email already registered")
    sector=user.business_sector
    if sector is not None and sector not in SECTORS: raise HTTPException(400,"Unknown business sector")
    u=User(email=user.email,hashed_password=hash_password(user.password),business_sector=sector)
    db.add(u);db.commit();db.refresh(u)
    access=create_access_token({"sub":u.email,"is_admin":u.is_admin}); refresh=create_refresh_token({"sub":u.email})
    set_cookies(response,access,refresh)
    return {"message":"registered"}
@router.post("/login")
def login(response:Response,form:OAuth2PasswordRequestForm=Depends(),db:Session=Depends(get_db)):
    u=db.query(User).filter(User.email==form.username).first()
    if not u or not verify_password(form.password,u.hashed_password): raise HTTPException(401,"Invalid credentials")
    if u.mfa_enabled:
        return {"mfa_required":True,"email":u.email}
    access=create_access_token({"sub":u.email,"is_admin":u.is_admin}); refresh=create_refresh_token({"sub":u.email})
    set_cookies(response,access,refresh)
    return {"message":"logged_in"}
@router.post("/mfa/verify")
def mfa_verify(payload:MFAVerify,response:Response,db:Session=Depends(get_db)):
    u=db.query(User).filter(User.email==payload.email).first()
    if not u or not u.mfa_enabled: raise HTTPException(401,"MFA not enabled")
    totp=TOTP(u.mfa_secret)
    if not totp.verify(payload.code,valid_window=1): raise HTTPException(401,"Invalid code")
    access=create_access_token({"sub":u.email,"is_admin":u.is_admin}); refresh=create_refresh_token({"sub":u.email})
    set_cookies(response,access,refresh)
    return {"message":"logged_in"}
@router.post("/refresh")
def refresh(request:Request,response:Response,db:Session=Depends(get_db)):
    token=request.cookies.get("vc_refresh")
    if not token: raise HTTPException(401,"No refresh token")
    if is_revoked(token): raise HTTPException(401,"Refresh token revoked")
    try:
        payload=jwt.decode(token,REFRESH_SECRET,algorithms=[ALGORITHM])
        if payload.get("type")!="refresh": raise HTTPException(401,"Invalid token type")
        email=payload.get("sub")
    except JWTError: raise HTTPException(401,"Invalid refresh token")
    u=db.query(User).filter(User.email==email).first()
    if not u: raise HTTPException(401,"User not found")
    revoke(token)
    access=create_access_token({"sub":u.email,"is_admin":u.is_admin}); refresh=create_refresh_token({"sub":u.email})
    set_cookies(response,access,refresh)
    return {"message":"refreshed"}
@router.post("/logout")
def logout(request:Request,response:Response):
    access=request.cookies.get("vc_token")
    refresh=request.cookies.get("vc_refresh")
    if access: revoke(access)
    if refresh: revoke(refresh)
    response.delete_cookie(key="vc_token",path="/")
    response.delete_cookie(key="vc_refresh",path="/api/auth")
    return {"message":"logged_out"}
