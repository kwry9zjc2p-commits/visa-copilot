from fastapi import APIRouter,Depends,HTTPException
from sqlalchemy.orm import Session
from pydantic import BaseModel
from typing import Optional
from datetime import datetime
from ..database import get_db
from ..models import User,VisaApplication,Appointment,NotificationConsent
from ..auth import get_current_user
router=APIRouter(prefix="/api/appointments",tags=["appointments"])
class AppointmentCreate(BaseModel):
    application_id:int
    appointment_date:datetime
    reminder_date:Optional[datetime]=None
    timezone:str="UTC"
class ConsentCreate(BaseModel):
    channel:str
    granted:bool
@router.post("/")
def create(payload:AppointmentCreate,db:Session=Depends(get_db),user:User=Depends(get_current_user)):
    app=db.query(VisaApplication).filter(VisaApplication.id==payload.application_id,VisaApplication.user_id==user.id).first()
    if not app: raise HTTPException(404,"Application non trouvée")
    a=Appointment(user_id=user.id,application_id=payload.application_id,appointment_date=payload.appointment_date,reminder_date=payload.reminder_date,timezone=payload.timezone)
    db.add(a);db.commit();db.refresh(a)
    return {"id":a.id,"appointment_date":str(a.appointment_date),"timezone":a.timezone,"disclaimer":"Visa Copilot ne réserve pas de créneau et ne connaît pas les disponibilités des consulats ou centres de visas."}
@router.post("/{appointment_id}/cancel")
def cancel(appointment_id:int,db:Session=Depends(get_db),user:User=Depends(get_current_user)):
    a=db.query(Appointment).filter(Appointment.id==appointment_id,Appointment.user_id==user.id).first()
    if not a: raise HTTPException(404,"Rendez-vous non trouvé")
    a.cancelled=True
    db.commit()
    return {"id":a.id,"cancelled":a.cancelled}
@router.post("/consent")
def consent(payload:ConsentCreate,db:Session=Depends(get_db),user:User=Depends(get_current_user)):
    c=NotificationConsent(user_id=user.id,channel=payload.channel,granted=payload.granted,granted_at=datetime.now() if payload.granted else None)
    db.add(c);db.commit()
    return {"message":"Consentement enregistré"}
@router.post("/consent/revoke")
def revoke(payload:ConsentCreate,db:Session=Depends(get_db),user:User=Depends(get_current_user)):
    c=db.query(NotificationConsent).filter(NotificationConsent.user_id==user.id,NotificationConsent.channel==payload.channel).first()
    if not c: raise HTTPException(404,"Consentement non trouvé")
    c.granted=False;c.granted_at=None
    db.commit()
    return {"message":"Consentement révoqué"}
