from fastapi import APIRouter,Depends
from sqlalchemy.orm import Session
from pydantic import BaseModel
from typing import Dict,Optional
from ..database import get_db
from ..models import User
from ..auth import get_current_user
from ..draft import DraftGenerator,DraftField
router=APIRouter(prefix="/api/draft",tags=["draft"])
class DraftRequest(BaseModel):
    fields:Dict[str,DraftField]
@router.post("/generate")
def generate(payload:DraftRequest,db:Session=Depends(get_db),user:User=Depends(get_current_user)):
    gen=DraftGenerator(payload.fields)
    return gen.generate()
