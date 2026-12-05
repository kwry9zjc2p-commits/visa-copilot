from fastapi import APIRouter,Depends,Query,HTTPException
from sqlalchemy.orm import Session
from ..database import get_db
from ..models import User,VisaApplication
from ..auth import get_current_admin
import logging
logger=logging.getLogger("uvicorn")
router=APIRouter(prefix="/api/admin",tags=["admin"])
def user_dict(u:User): return {"id":u.id,"email":u.email,"is_admin":u.is_admin,"mfa_enabled":u.mfa_enabled,"created_at":str(u.created_at)}
def app_dict(a:VisaApplication): return {"id":a.id,"user_id":a.user_id,"nationality":a.nationality,"destination":a.destination,"visa_type":a.visa_type,"purpose":a.purpose,"status":a.status,"created_at":str(a.created_at)}
@router.get("/users")
def list_users(db:Session=Depends(get_db),admin=Depends(get_current_admin),page:int=Query(1,ge=1),size:int=Query(10,ge=1,le=100)):
    q=db.query(User)
    total=q.count()
    items=q.offset((page-1)*size).limit(size).all()
    return {"total":total,"page":page,"size":size,"items":[user_dict(u) for u in items]}
@router.get("/applications")
def list_applications(db:Session=Depends(get_db),admin=Depends(get_current_admin),page:int=Query(1,ge=1),size:int=Query(10,ge=1,le=100),status:str|None=None):
    q=db.query(VisaApplication)
    if status: q=q.filter(VisaApplication.status==status)
    total=q.count()
    items=q.offset((page-1)*size).limit(size).all()
    return {"total":total,"page":page,"size":size,"items":[app_dict(a) for a in items]}
@router.post("/users/{user_id}/toggle_admin")
def toggle_admin(user_id:int,db:Session=Depends(get_db),admin=Depends(get_current_admin)):
    u=db.query(User).filter(User.id==user_id).first()
    if not u: raise HTTPException(404,"User not found")
    if u.id==admin.id: raise HTTPException(400,"Cannot change own role")
    u.is_admin=not u.is_admin
    db.commit()
    logger.info(f"Admin {admin.email} toggled role for {u.email}")
    return {"user_id":user_id,"is_admin":u.is_admin}
