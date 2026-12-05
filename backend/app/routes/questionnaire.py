from fastapi import APIRouter,Depends
from sqlalchemy.orm import Session
from pydantic import BaseModel
from typing import Optional
from ..database import get_db
from ..models import User,ChecklistRequirement,OfficialSource
from ..auth import get_current_user
router=APIRouter(prefix="/api/questionnaire",tags=["questionnaire"])
class Answer(BaseModel):
    destination:str
    visa_type:str
    nationality:str
    residence_country:str
    situation:str
@router.post("/submit")
def submit(payload:Answer,db:Session=Depends(get_db),user:User=Depends(get_current_user)):
    # Sépare collecte d'infos et règles d'admissibilité — ne déduit rien
    reqs=db.query(ChecklistRequirement).filter(
        ChecklistRequirement.active==True,
        ChecklistRequirement.country==payload.destination,
        ChecklistRequirement.visa_type==payload.visa_type
    ).all()
    # Questions pertinentes selon les réponses
    questions=[]
    if payload.visa_type=="short_stay":
        questions.append("Quelle est la durée prévue du séjour ?")
    if payload.nationality!=payload.residence_country:
        questions.append("Justificatif de résidence dans le pays déclaré ?")
    if not reqs:
        return {"status":"information_non_verifiee","requirements":[],"source_suggestion":None,"questions":questions,"disclaimer":"Combinaison non couverte. Consultez une source officielle. Aucune déduction d'admissibilité."}
    return {"status":"ok","requirements":[{"id":r.id,"label":r.label,"source_id":r.source_id} for r in reqs],"questions":questions,"disclaimer":"Les questions portent sur la collecte d'informations. Aucune règle d'admissibilité n'est appliquée automatiquement."}
