from fastapi import APIRouter,Depends,Query,HTTPException
from sqlalchemy.orm import Session
from ..database import get_db
from ..models import User,Automation
from ..auth import get_current_admin, invalidate_sessions
from ..retention import policy as retention_policy, purge_expired
import logging
logger=logging.getLogger("uvicorn")
router=APIRouter(prefix="/api/admin",tags=["admin"])
def user_dict(u:User): return {"id":u.id,"email":u.email,"is_admin":u.is_admin,"mfa_enabled":u.mfa_enabled,"business_sector":u.business_sector,"created_at":str(u.created_at)}
# Metadata only: admins never see automation inputs, outputs or drafts.
def automation_dict(a:Automation): return {"id":a.id,"user_id":a.user_id,"template_id":a.template_id,"status":a.status,"created_at":str(a.created_at)}
@router.get("/users")
def list_users(db:Session=Depends(get_db),admin=Depends(get_current_admin),page:int=Query(1,ge=1),size:int=Query(10,ge=1,le=100)):
    q=db.query(User)
    total=q.count()
    items=q.offset((page-1)*size).limit(size).all()
    return {"total":total,"page":page,"size":size,"items":[user_dict(u) for u in items]}
@router.get("/automations")
def list_automations(db:Session=Depends(get_db),admin=Depends(get_current_admin),page:int=Query(1,ge=1),size:int=Query(10,ge=1,le=100),status:str|None=None):
    q=db.query(Automation)
    if status: q=q.filter(Automation.status==status)
    total=q.count()
    items=q.order_by(Automation.id.desc()).offset((page-1)*size).limit(size).all()
    return {"total":total,"page":page,"size":size,"items":[automation_dict(a) for a in items]}
@router.post("/users/{user_id}/toggle_admin")
def toggle_admin(user_id:int,db:Session=Depends(get_db),admin=Depends(get_current_admin)):
    u=db.query(User).filter(User.id==user_id).first()
    if not u: raise HTTPException(404,"User not found")
    if u.id==admin.id: raise HTTPException(400,"Cannot change own role")
    u.is_admin=not u.is_admin
    # Sessions issued with the previous role stop working (the is_admin claim is used by the UI).
    invalidate_sessions(u)
    db.commit()
    # Identifiers only: e-mail addresses are personal data and stay out of the logs.
    logger.info("Admin %s toggled admin role for user %s", admin.id, u.id)
    return {"user_id":user_id,"is_admin":u.is_admin}
@router.post("/retention/purge")
def purge_retention(db:Session=Depends(get_db),admin=Depends(get_current_admin)):
    """Apply the retention policy to every account now (also applied at startup and per user)."""
    return {"policy":retention_policy(),"deleted":purge_expired(db)}
