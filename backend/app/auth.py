from fastapi import Depends,HTTPException,status,Request
from fastapi.security import OAuth2PasswordBearer
from jose import JWTError,jwt
from passlib.context import CryptContext
from sqlalchemy.orm import Session
from .database import get_db
from .models import User
from .token_store import is_revoked, revoke
import os
from datetime import datetime,timedelta
SECRET_KEY=os.getenv("JWT_SECRET","change_me")
REFRESH_SECRET=os.getenv("JWT_REFRESH_SECRET","change_me_refresh")
ALGORITHM=os.getenv("JWT_ALG","HS256")
pwd_context=CryptContext(schemes=["bcrypt"],deprecated="auto")
def hash_password(p): return pwd_context.hash(p)
def verify_password(p,h): return pwd_context.verify(p,h)
def create_access_token(data:dict):
    to_encode=data.copy()
    to_encode.update({"exp":datetime.utcnow()+timedelta(minutes=int(os.getenv("ACCESS_TOKEN_EXPIRE_MINUTES",15))),"type":"access","jti":os.urandom(8).hex()})
    return jwt.encode(to_encode,SECRET_KEY,algorithm=ALGORITHM)
def create_refresh_token(data:dict):
    to_encode=data.copy()
    to_encode.update({"exp":datetime.utcnow()+timedelta(days=int(os.getenv("REFRESH_TOKEN_EXPIRE_DAYS",7))),"type":"refresh","jti":os.urandom(8).hex()})
    return jwt.encode(to_encode,REFRESH_SECRET,algorithm=ALGORITHM)
def get_current_user(request:Request,db:Session=Depends(get_db)):
    token=request.cookies.get("vc_token")
    if not token: raise HTTPException(status_code=401,detail="Not authenticated")
    if is_revoked(token): raise HTTPException(status_code=401,detail="Token revoked")
    creds=HTTPException(status_code=status.HTTP_401_UNAUTHORIZED,detail="Invalid credentials")
    try:
        payload=jwt.decode(token,SECRET_KEY,algorithms=[ALGORITHM])
        if payload.get("type")!="access": raise creds
        email=payload.get("sub")
        if email is None: raise creds
    except JWTError: raise creds
    user=db.query(User).filter(User.email==email).first()
    if user is None: raise creds
    return user
def get_current_admin(user:User=Depends(get_current_user)):
    if not user.is_admin: raise HTTPException(status_code=403,detail="Admin access required")
    return user
