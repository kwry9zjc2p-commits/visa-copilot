from fastapi import APIRouter,Depends,HTTPException
from sqlalchemy.orm import Session
from pydantic import BaseModel
from typing import Optional
from datetime import datetime
from ..database import get_db
from ..models import User,VisaApplication,ChecklistItem
from ..auth import get_current_user
router=APIRouter(prefix="/api/dashboard",tags=["dashboard"])
class ChecklistItemCreate(BaseModel):
    application_id:int
    label:str
    status:str="pending"
    confirmed_by_user:bool=False
    due_date:Optional[datetime]=None
class ChecklistItemUpdate(BaseModel):
    status:str
    confirmed_by_user:bool
def item_dict(i:ChecklistItem): return {"id":i.id,"application_id":i.application_id,"label":i.label,"status":i.status,"confirmed_by_user":i.confirmed_by_user,"due_date":str(i.due_date) if i.due_date else None}
@router.post("/items")
def create_item(payload:ChecklistItemCreate,db:Session=Depends(get_db),user:User=Depends(get_current_user)):
    app=db.query(VisaApplication).filter(VisaApplication.id==payload.application_id,VisaApplication.user_id==user.id).first()
    if not app: raise HTTPException(404,"Application non trouvée")
    item=ChecklistItem(application_id=payload.application_id,label=payload.label,status=payload.status,confirmed_by_user=payload.confirmed_by_user,due_date=payload.due_date)
    db.add(item);db.commit();db.refresh(item)
    return item_dict(item)
@router.patch("/items/{item_id}")
def update_item(item_id:int,payload:ChecklistItemUpdate,db:Session=Depends(get_db),user:User=Depends(get_current_user)):
    item=db.query(ChecklistItem).join(VisaApplication).filter(ChecklistItem.id==item_id,VisaApplication.user_id==user.id).first()
    if not item: raise HTTPException(404,"Item non trouvé")
    item.status=payload.status
    item.confirmed_by_user=payload.confirmed_by_user
    db.commit()
    return item_dict(item)
@router.get("/{application_id}")
def get_dashboard(application_id:int,db:Session=Depends(get_db),user:User=Depends(get_current_user)):
    app=db.query(VisaApplication).filter(VisaApplication.id==application_id,VisaApplication.user_id==user.id).first()
    if not app: raise HTTPException(404,"Application non trouvée")
    items=db.query(ChecklistItem).filter(ChecklistItem.application_id==application_id).order_by(ChecklistItem.created_at).all()
    timeline=[{"label":i.label,"status":i.status,"due_date":str(i.due_date) if i.due_date else None,"confirmed_by_user":i.confirmed_by_user} for i in items]
    remaining=[i.label for i in items if i.status!="ready"]
    important_dates=[{"label":i.label,"date":str(i.due_date)} for i in items if i.due_date]
    return {"application_id":application_id,"timeline":timeline,"remaining_tasks":remaining,"important_dates":important_dates,"disclaimer":"Statuts saisis ou confirmés par l'utilisateur. Aucun statut consulataire n'est affiché sans intégration officielle et autorisée."}
