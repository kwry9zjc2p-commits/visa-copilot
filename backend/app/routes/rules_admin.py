from fastapi import APIRouter,Depends,HTTPException
from sqlalchemy.orm import Session
from pydantic import BaseModel
from typing import Optional
from datetime import datetime
from ..database import get_db
from ..models import User,ChecklistRequirement,OfficialSource,AuditLog
from ..auth import get_current_admin
router=APIRouter(prefix="/api/rules-admin",tags=["rules-admin"])
class RequirementUpdate(BaseModel):
    label:str
    source_id:int
    reason:str
def log_action(db:Session,user_id:int,action:str,entity_type:str,entity_id:str,details:str=None):
    log=AuditLog(user_id=user_id,action=action,entity_type=entity_type,entity_id=entity_id,details=details)
    db.add(log);db.commit()
@router.post("/requirements/{req_id}/update")
def update_requirement(req_id:int,payload:RequirementUpdate,db:Session=Depends(get_db),admin:User=Depends(get_current_admin)):
    r=db.query(ChecklistRequirement).filter(ChecklistRequirement.id==req_id).first()
    if not r: raise HTTPException(404,"Exigence non trouvée")
    src=db.query(OfficialSource).filter(OfficialSource.id==payload.source_id).first()
    if not src or src.verification_status!="verified": raise HTTPException(400,"Source non vérifiée")
    # Sauvegarde de la version précédente
    prev=ChecklistRequirement(label=r.label,source_id=r.source_id,country=r.country,visa_type=r.visa_type,valid_from=r.valid_from,valid_until=r.valid_until,version=r.version,active=False)
    db.add(prev)
    # Mise à jour
    r.label=payload.label;r.source_id=payload.source_id;r.version+=1;r.active=False  # inactive jusqu'à validation
    db.commit()
    log_action(db,admin.id,"requirement_updated","checklist_requirement",str(r.id),f"reason={payload.reason};prev_version={r.version-1}")
    return {"id":r.id,"version":r.version,"active":r.active}
@router.post("/requirements/{req_id}/validate")
def validate_requirement(req_id:int,db:Session=Depends(get_db),admin:User=Depends(get_current_admin)):
    r=db.query(ChecklistRequirement).filter(ChecklistRequirement.id==req_id).first()
    if not r: raise HTTPException(404,"Exigence non trouvée")
    r.active=True
    db.commit()
    log_action(db,admin.id,"requirement_validated","checklist_requirement",str(r.id))
    return {"id":r.id,"active":r.active}
@router.post("/requirements/{req_id}/deactivate")
def deactivate_requirement(req_id:int,db:Session=Depends(get_db),admin:User=Depends(get_current_admin)):
    r=db.query(ChecklistRequirement).filter(ChecklistRequirement.id==req_id).first()
    if not r: raise HTTPException(404,"Exigence non trouvée")
    r.active=False
    db.commit()
    log_action(db,admin.id,"requirement_deactivated","checklist_requirement",str(r.id))
    return {"id":r.id,"active":r.active}
