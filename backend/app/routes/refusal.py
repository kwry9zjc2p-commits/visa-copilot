from fastapi import APIRouter,Depends
from sqlalchemy.orm import Session
from pydantic import BaseModel
from ..database import get_db
from ..models import User
from ..auth import get_current_user
from ..refusal import explain_refusal
router=APIRouter(prefix="/api/refusal",tags=["refusal"])
class RefusalRequest(BaseModel):
    text:str
@router.post("/explain")
def explain(payload:RefusalRequest,db:Session=Depends(get_db),user:User=Depends(get_current_user)):
    explanations=explain_refusal(payload.text)
    return {"explanations":[{"quote":e.quote,"explanation":e.explanation,"disclaimer":e.disclaimer} for e in explanations],"disclaimer":"Interprétation indicative. Ne constitue pas un conseil juridique ni une prédiction d'issue. Aucune recommandation de recours n'est faite automatiquement."}
