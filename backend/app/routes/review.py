from fastapi import APIRouter,Depends,HTTPException
from sqlalchemy.orm import Session
from pydantic import BaseModel
from typing import Optional
from ..database import get_db
from ..models import User,VisaApplication,ReviewRequest,AuditLog,Consent
from ..auth import get_current_user,get_current_admin
router=APIRouter(prefix="/api/review",tags=["review"])
class ReviewRequestCreate(BaseModel):
    application_id:int
    notes:Optional[str]=None
class ReviewRequestUpdate(BaseModel):
    status:str
    notes:Optional[str]=None
class ConsentCreate(BaseModel):
    application_id:int
    scope:str
    granted:bool
def log_action(db:Session,user_id:int,action:str,entity_type:str,entity_id:str,details:str=None):
    log=AuditLog(user_id=user_id,action=action,entity_type=entity_type,entity_id=entity_id,details=details)
    db.add(log);db.commit()
@router.post("/request")
def request_review(payload:ReviewRequestCreate,db:Session=Depends(get_db),user:User=Depends(get_current_user)):
    app=db.query(VisaApplication).filter(VisaApplication.id==payload.application_id,VisaApplication.user_id==user.id).first()
    if not app: raise HTTPException(404,"Application non trouvée")
    consent=db.query(Consent).filter(Consent.user_id==user.id,Consent.application_id==payload.application_id,Consent.scope=="document_sharing",Consent.granted==True).first()
    if not consent: raise HTTPException(403,"Consentement de partage requis")
    rr=ReviewRequest(application_id=payload.application_id,requested_by=user.id,notes=payload.notes)
    db.add(rr);db.commit();db.refresh(rr)
    log_action(db,user.id,"review_requested","review_request",str(rr.id))
    return {"id":rr.id,"status":rr.status,"disclaimer":"La revue humaine est un contrôle de cohérence. Elle ne constitue pas un conseil juridique et ne garantit aucun résultat."}
@router.post("/consent")
def grant_consent(payload:ConsentCreate,db:Session=Depends(get_db),user:User=Depends(get_current_user)):
    app=db.query(VisaApplication).filter(VisaApplication.id==payload.application_id,VisaApplication.user_id==user.id).first()
    if not app: raise HTTPException(404,"Application non trouvée")
    c=Consent(user_id=user.id,application_id=payload.application_id,scope=payload.scope,granted=payload.granted,granted_at=datetime.utcnow() if payload.granted else None)
    db.add(c);db.commit()
    log_action(db,user.id,"consent_granted" if payload.granted else "consent_revoked","consent",str(payload.application_id),payload.scope)
    return {"message":"Consentement enregistré"}
@router.post("/{review_id}/assign")
def assign_review(review_id:int,db:Session=Depends(get_db),admin:User=Depends(get_current_admin)):
    rr=db.query(ReviewRequest).filter(ReviewRequest.id==review_id).first()
    if not rr: raise HTTPException(404,"Review non trouvée")
    rr.assigned_to=admin.id;rr.status="in_progress"
    db.commit()
    log_action(db,admin.id,"review_assigned","review_request",str(rr.id))
    return {"id":rr.id,"status":rr.status}
@router.post("/{review_id}/complete")
def complete_review(review_id:int,payload:ReviewRequestUpdate,db:Session=Depends(get_db),admin:User=Depends(get_current_admin)):
    rr=db.query(ReviewRequest).filter(ReviewRequest.id==review_id).first()
    if not rr: raise HTTPException(404,"Review non trouvée")
    rr.status=payload.status;rr.notes=payload.notes
    db.commit()
    log_action(db,admin.id,"review_completed","review_request",str(rr.id),payload.notes)
    return {"id":rr.id,"status":rr.status,"disclaimer":"La revue ne constitue pas un conseil juridique et ne garantit aucun résultat."}
