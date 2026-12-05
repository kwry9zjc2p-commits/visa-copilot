from fastapi import APIRouter,Depends,Query,HTTPException
from sqlalchemy.orm import Session
from datetime import datetime
from ..database import get_db
from ..models import VisaApplication,ChecklistRequirement,OfficialSource
from ..schemas import VisaApplicationCreate
from ..auth import get_current_user
import logging
logger=logging.getLogger("uvicorn")
router=APIRouter(prefix="/api/visas",tags=["visas"])
@router.post("/")
def create(req:VisaApplicationCreate,db:Session=Depends(get_db),user=Depends(get_current_user)):
    try:
        v=VisaApplication(user_id=user.id,**req.model_dump())
        db.add(v);db.commit();db.refresh(v)
        logger.info(f"Visa application created by {user.email}")
        return v
    except Exception as e:
        logger.error(f"Error creating visa application: {e}")
        raise HTTPException(500,"Internal error")
@router.get("/")
def list_all(db:Session=Depends(get_db),user=Depends(get_current_user),page:int=Query(1,ge=1),size:int=Query(10,ge=1,le=100),status:str|None=None):
    q=db.query(VisaApplication).filter(VisaApplication.user_id==user.id)
    if status: q=q.filter(VisaApplication.status==status)
    total=q.count()
    items=q.offset((page-1)*size).limit(size).all()
    return {"total":total,"page":page,"size":size,"items":items}
@router.get("/checklist")
def checklist(application_id:int=Query(...),db:Session=Depends(get_db),user=Depends(get_current_user)):
    """Retourne la checklist pour une application, basée sur les règles actives et leurs sources officielles.
    Si aucune règle active ne correspond, status=unsupported_combination."""
    app=db.query(VisaApplication).filter(VisaApplication.id==application_id,VisaApplication.user_id==user.id).first()
    if not app: raise HTTPException(404,"Application non trouvée")
    now=datetime.now()
    reqs=db.query(ChecklistRequirement).filter(
        ChecklistRequirement.active==True,
        ChecklistRequirement.country==app.destination,
        ChecklistRequirement.visa_type==app.visa_type
    ).all()
    if not reqs:
        return {"status":"unsupported_combination","requirements":[],"disclaimer":"Combinaison non couverte par les règles disponibles. Consultez une source officielle. Aucun verdict d'admissibilité."}
    result=[]
    for r in reqs:
        src=db.query(OfficialSource).filter(OfficialSource.id==r.source_id).first()
        expired=r.valid_until and r.valid_until<now
        result.append({
            "id":r.id,"label":r.label,
            "status":"a_confirmer" if expired else "ok",
            "source":{"title":src.title,"url":src.url,"consulted_at":str(src.consulted_at),"verification_status":src.verification_status} if src else None
        })
    return {"status":"ok","requirements":result,"disclaimer":"Checklist basée sur les règles disponibles. Le statut 'à jour' ne signifie pas que le dossier est complet."}
