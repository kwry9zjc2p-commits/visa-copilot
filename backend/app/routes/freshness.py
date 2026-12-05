from fastapi import APIRouter,Depends
from sqlalchemy.orm import Session
from datetime import datetime,timedelta
from ..database import get_db
from ..models import User,OfficialSource,ChecklistRequirement
from ..auth import get_current_admin,get_current_user
from ..retention import RETENTION_DAYS
router=APIRouter(prefix="/api/freshness",tags=["freshness"])
@router.get("/admin")
def admin_freshness(db:Session=Depends(get_db),admin:User=Depends(get_current_admin)):
    now=datetime.now()
    stale_sources=db.query(OfficialSource).filter(
        (OfficialSource.verification_status=="unverified")|
        (OfficialSource.consulted_at<now-timedelta(days=RETENTION_DAYS))
    ).all()
    stale_reqs=db.query(ChecklistRequirement).filter(
        (ChecklistRequirement.valid_until<now)|
        (ChecklistRequirement.valid_until==None)
    ).all()
    return {"stale_sources":[{"id":s.id,"title":s.title,"url":s.url,"status":s.verification_status} for s in stale_sources],
            "stale_requirements":[{"id":r.id,"label":r.label,"valid_until":str(r.valid_until) if r.valid_until else None} for r in stale_reqs],
            "disclaimer":"Éléments à confirmer. Aucune mise à jour automatique sans validation humaine."}
@router.get("/user")
def user_freshness(db:Session=Depends(get_db),user:User=Depends(get_current_user),country:str=None,visa_type:str=None):
    now=datetime.now()
    q=db.query(ChecklistRequirement).filter(ChecklistRequirement.active==True)
    if country: q=q.filter(ChecklistRequirement.country==country)
    if visa_type: q=q.filter(ChecklistRequirement.visa_type==visa_type)
    reqs=q.all()
    result=[]
    for r in reqs:
        status="à_confirmer" if (r.valid_until and r.valid_until<now) else "ok"
        result.append({"id":r.id,"label":r.label,"status":status,"source_id":r.source_id})
    return {"requirements":result,"disclaimer":"Statut 'à confirmer' = information à revérifier. Ne constitue pas une décision d'admissibilité."}
