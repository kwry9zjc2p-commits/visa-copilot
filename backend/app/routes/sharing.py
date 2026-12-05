from fastapi import APIRouter,Depends,HTTPException
from sqlalchemy.orm import Session
from pydantic import BaseModel
from typing import List,Optional
from datetime import datetime,timedelta
from ..database import get_db
from ..models import User,VisaApplication,ShareGrant,ShareAuditLog
from ..auth import get_current_user
router=APIRouter(prefix="/api/sharing",tags=["sharing"])
class ShareCreate(BaseModel):
    application_id:int
    grantee_email:str
    document_ids:List[int]
    expires_in_days:int=7
class ShareRevoke(BaseModel):
    grant_id:int
@router.post("/grant")
def grant(payload:ShareCreate,db:Session=Depends(get_db),user:User=Depends(get_current_user)):
    app=db.query(VisaApplication).filter(VisaApplication.id==payload.application_id,VisaApplication.user_id==user.id).first()
    if not app: raise HTTPException(404,"Application non trouvée")
    expires=datetime.now()+timedelta(days=payload.expires_in_days)
    g=ShareGrant(owner_id=user.id,grantee_email=payload.grantee_email,application_id=payload.application_id,document_ids=",".join(map(str,payload.document_ids)),expires_at=expires)
    db.add(g);db.commit();db.refresh(g)
    log=ShareAuditLog(grant_id=g.id,actor_email=user.email,action="grant_created")
    db.add(log);db.commit()
    return {"id":g.id,"grantee_email":g.grantee_email,"expires_at":str(g.expires_at),"document_ids":payload.document_ids}
@router.post("/revoke")
def revoke(payload:ShareRevoke,db:Session=Depends(get_db),user:User=Depends(get_current_user)):
    g=db.query(ShareGrant).filter(ShareGrant.id==payload.grant_id,ShareGrant.owner_id==user.id).first()
    if not g: raise HTTPException(404,"Partage non trouvé")
    g.revoked=True
    db.commit()
    log=ShareAuditLog(grant_id=g.id,actor_email=user.email,action="revoked")
    db.add(log);db.commit()
    return {"id":g.id,"revoked":g.revoked}
@router.get("/access/{grant_id}")
def access(grant_id:int,db:Session=Depends(get_db),user:User=Depends(get_current_user)):
    g=db.query(ShareGrant).filter(ShareGrant.id==grant_id,ShareGrant.grantee_email==user.email,ShareGrant.revoked==False,ShareGrant.expires_at>datetime.now()).first()
    if not g: raise HTTPException(403,"Accès non autorisé ou expiré")
    log=ShareAuditLog(grant_id=g.id,actor_email=user.email,action="view")
    db.add(log);db.commit()
    return {"application_id":g.application_id,"document_ids":g.document_ids.split(","),"owner_email":db.query(User).filter(User.id==g.owner_id).first().email}
