from fastapi import APIRouter, UploadFile, File, Depends, HTTPException
from sqlalchemy.orm import Session
import os
import uuid
import magic
import re
from pydantic import BaseModel
from typing import Optional
from ..database import get_db
from ..models import User, Document
from ..auth import get_current_user
from ..storage import save_file, delete_file
from ..ocr import extract_text, OCRUnavailableError
from ..quality import check_quality
from ..verification import run_checks

router = APIRouter(prefix="/api/documents", tags=["documents"])
ALLOWED_MIME = {"application/pdf", "image/jpeg", "image/png"}
ALLOWED_EXT = {".pdf", ".jpg", ".jpeg", ".png"}
MAX_SIZE = 10 * 1024 * 1024
READ_CHUNK_SIZE = 64 * 1024
ALLOWED_FIELDS = {"nom", "date_expiration", "devise", "montant"}


class ExtractedField(BaseModel):
    field: str
    value: Optional[str]
    page: Optional[int]
    zone: Optional[str]
    confidence: float
    needs_review: bool


class AnalyzeResponse(BaseModel):
    document_id: str
    text: str
    fields: list[ExtractedField]
    unread_fields: list[str]
    disclaimer: str


def parse_field(field: str, text: str) -> ExtractedField:
    """Extraction simple par regex, avec incertitude. Ne devine jamais — marque pour revue si ambigu."""
    value = None
    page = None
    zone = None
    confidence = 0.0
    needs_review = True
    if field == "nom":
        match = re.search(r"Nom[:\s]+([A-Za-z\s-]+)", text, re.IGNORECASE)
        if match:
            value = match.group(1).strip()
            confidence = 0.7
            needs_review = False
    elif field == "date_expiration":
        match = re.search(r"(\d{2}/\d{2}/\d{4})", text)
        if match:
            value = match.group(1)
            confidence = 0.6
            needs_review = False
    elif field == "devise":
        match = re.search(r"(EUR|USD|TND|GBP)", text)
        if match:
            value = match.group(1)
            confidence = 0.8
            needs_review = False
    elif field == "montant":
        match = re.search(r"(\d+[.,]?\d*)", text)
        if match:
            value = match.group(1)
            confidence = 0.5
            needs_review = True
    return ExtractedField(
        field=field,
        value=value,
        page=page,
        zone=zone,
        confidence=confidence,
        needs_review=needs_review,
    )


async def read_upload_limited(file: UploadFile) -> bytes:
    """Read no more than MAX_SIZE + 1 bytes, so oversized uploads are rejected early."""
    content = bytearray()
    while len(content) <= MAX_SIZE:
        remaining = MAX_SIZE + 1 - len(content)
        chunk = await file.read(min(READ_CHUNK_SIZE, remaining))
        if not chunk:
            break
        content.extend(chunk)
        if len(content) > MAX_SIZE:
            raise HTTPException(413, "Fichier trop volumineux (max 10 Mo)")
    if not content:
        raise HTTPException(400, "Fichier vide")
    return bytes(content)


@router.post("/upload")
async def upload(
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    original_name = (file.filename or "document").replace("\\", "/")
    filename = os.path.basename(original_name)[:255]
    ext = os.path.splitext(filename)[1].lower()
    if ext not in ALLOWED_EXT:
        raise HTTPException(400, "Extension non autorisée")

    content = await read_upload_limited(file)
    mime_type = magic.from_buffer(content, mime=True)
    if mime_type not in ALLOWED_MIME:
        raise HTTPException(400, "Type MIME non autorisé")

    doc_id = uuid.uuid4().hex
    path = save_file(content, doc_id, ext)
    doc = Document(
        id=doc_id,
        user_id=user.id,
        filename=filename,
        mime_type=mime_type,
        size=len(content),
        storage_path=path,
    )
    db.add(doc)
    db.commit()
    db.refresh(doc)
    return {"id": doc.id, "filename": doc.filename, "mime_type": doc.mime_type, "size": doc.size}


@router.post("/quality/{doc_id}")
def quality_check(
    doc_id: str,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    doc = db.query(Document).filter(Document.id == doc_id, Document.user_id == user.id).first()
    if not doc:
        raise HTTPException(404, "Document non trouvé")
    issues = check_quality(doc.storage_path)
    return {
        "issues": [{"issue": i.issue, "severity": i.severity, "advice": i.advice} for i in issues],
        "disclaimer": "Précontrôle technique de qualité visuelle uniquement. Ne vérifie pas l'authenticité juridique du document ; une revue humaine reste nécessaire.",
    }


@router.post("/analyze/{doc_id}")
def analyze(
    doc_id: str,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    doc = db.query(Document).filter(Document.id == doc_id, Document.user_id == user.id).first()
    if not doc:
        raise HTTPException(404, "Document non trouvé")
    try:
        text = extract_text(doc.storage_path)
    except OCRUnavailableError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    if not text.strip():
        raise HTTPException(422, "Aucun texte lisible n’a été extrait. Vérifiez la qualité du fichier.")

    fields = [parse_field(field, text) for field in ALLOWED_FIELDS]
    unread = [field.field for field in fields if field.value is None]
    return AnalyzeResponse(
        document_id=doc.id,
        text=text[:2000],
        fields=fields,
        unread_fields=unread,
        disclaimer="Extraction automatique indicative. Ne constitue pas une décision d'admissibilité ou de visa. Toute valeur ambiguë est marquée pour revue humaine.",
    ).model_dump()


@router.post("/verify")
def verify(
    payload: dict,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """Payload attendu : documents contenant des champs whitelistés, extraits et vérifiés."""
    alerts = run_checks(payload.get("documents", []))
    return {
        "alerts": [alert.__dict__ for alert in alerts],
        "disclaimer": "Vérifications déterministes. Ne constituent pas une décision d'admissibilité ou de visa.",
    }


@router.delete("/{doc_id}")
def delete(
    doc_id: str,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    doc = db.query(Document).filter(Document.id == doc_id, Document.user_id == user.id).first()
    if not doc:
        raise HTTPException(404, "Document non trouvé")
    delete_file(doc.storage_path)
    db.delete(doc)
    db.commit()
    return {"message": "Document supprimé"}


@router.get("/")
def list_docs(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    docs = db.query(Document).filter(Document.user_id == user.id).all()
    return [
        {"id": doc.id, "filename": doc.filename, "mime_type": doc.mime_type, "size": doc.size}
        for doc in docs
    ]
