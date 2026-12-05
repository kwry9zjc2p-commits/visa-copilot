from fastapi import APIRouter,Depends,HTTPException
from sqlalchemy.orm import Session
from pydantic import BaseModel
from typing import Optional
from datetime import datetime
from ..database import get_db
from ..models import User,OfficialSource,ChecklistRequirement
from ..auth import get_current_user,get_current_admin
router=APIRouter(prefix="/api/registry",tags=["registry"])
class SourceCreate(BaseModel):
    title:str
    url:str
    country:str
    organization:str
    content_type:str
    consulted_at:datetime
    verification_status:str="unverified"
class RequirementCreate(BaseModel):
    label:str
    source_id:int
    country:str
    visa_type:str
    valid_from:datetime
    valid_until:Optional[datetime]=None
@router.post("/sources")
def create_source(payload:SourceCreate,db:Session=Depends(get_db),admin:User=Depends(get_current_admin)):
    s=OfficialSource(**payload.model_dump())
    db.add(s);db.commit();db.refresh(s)
    return {"id":s.id,"title":s.title,"verification_status":s.verification_status}
@router.post("/requirements")
def create_requirement(payload:RequirementCreate,db:Session=Depends(get_db),admin:User=Depends(get_current_admin)):
    src=db.query(OfficialSource).filter(OfficialSource.id==payload.source_id).first()
    if not src: raise HTTPException(404,"Source non trouvée")
    if src.verification_status!="verified": raise HTTPException(400,"Source non vérifiée — exigence non créable")
    r=ChecklistRequirement(**payload.model_dump(),active=False)
    db.add(r);db.commit();db.refresh(r)
    return {"id":r.id,"label":r.label,"active":r.active}
@router.get("/requirements")
def list_requirements(db:Session=Depends(get_db),user:User=Depends(get_current_user),country:str=None,visa_type:str=None):
    q=db.query(ChecklistRequirement).filter(ChecklistRequirement.active==True)
    if country: q=q.filter(ChecklistRequirement.country==country)
    if visa_type: q=q.filter(ChecklistRequirement.visa_type==visa_type)
    return [{"id":r.id,"label":r.label,"source_id":r.source_id,"country":r.country,"visa_type":r.visa_type} for r in q.all()]
