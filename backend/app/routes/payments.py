from fastapi import APIRouter,Depends,HTTPException
from sqlalchemy.orm import Session
from pydantic import BaseModel
from ..database import get_db
from ..models import User,VisaApplication,PaymentIntent
from ..auth import get_current_user
from ..payments import get_provider
router=APIRouter(prefix="/api/payments",tags=["payments"])
class PaymentCreate(BaseModel):
    application_id:int
    amount:int
    currency:str="EUR"
@router.post("/intent")
def create_intent(payload:PaymentCreate,db:Session=Depends(get_db),user:User=Depends(get_current_user)):
    app=db.query(VisaApplication).filter(VisaApplication.id==payload.application_id,VisaApplication.user_id==user.id).first()
    if not app: raise HTTPException(404,"Application non trouvée")
    provider=get_provider()
    intent=provider.create_intent(payload.amount,payload.currency,{"application_id":payload.application_id})
    pi=PaymentIntent(application_id=payload.application_id,user_id=user.id,provider=intent["provider"],amount=payload.amount,currency=payload.currency,status=intent["status"])
    db.add(pi);db.commit();db.refresh(pi)
    return {"intent_id":intent["intent_id"],"status":intent["status"],"provider":intent["provider"],"disclaimer":"Mode démo — aucun paiement réel."}
@router.post("/intent/{intent_id}/confirm")
def confirm_intent(intent_id:str,db:Session=Depends(get_db),user:User=Depends(get_current_user)):
    provider=get_provider()
    result=provider.confirm(intent_id)
    pi=db.query(PaymentIntent).filter(PaymentIntent.id==int(intent_id.split("_")[1]),PaymentIntent.user_id==user.id).first()
    if not pi: raise HTTPException(404,"Intent non trouvé")
    pi.status=result["status"]
    db.commit()
    return {"intent_id":intent_id,"status":pi.status,"disclaimer":"Mode démo — aucun paiement réel."}
