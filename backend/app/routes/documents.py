from fastapi import APIRouter, UploadFile, File, Depends, HTTPException
from sqlalchemy.orm import Session
import os
import uuid
import magic
import re
from datetime import timezone
from pydantic import BaseModel
from typing import Optional
import unicodedata
from sqlalchemy import func, text
from ..database import get_db
from ..models import User, Document, DossierDocument, ChecklistItem
from ..auth import get_current_user
from ..storage import save_file, delete_file
from ..ocr import extract_text, OCRUnavailableError
from ..quality import check_quality, QualityUnavailableError
from .. import rate_limit

router = APIRouter(prefix="/api/documents", tags=["documents"])
ALLOWED_MIME = {"application/pdf", "image/jpeg", "image/png"}
ALLOWED_EXT = {".pdf", ".jpg", ".jpeg", ".png"}
# The detected content type must match the extension (a PNG renamed ".pdf" is refused).
EXT_MIME = {".pdf": "application/pdf", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".png": "image/png"}
MAX_SIZE = 10 * 1024 * 1024
READ_CHUNK_SIZE = 64 * 1024
# Per-account storage quotas, so one account cannot fill the disk.
MAX_DOCUMENTS_PER_USER = int(os.getenv("MAX_DOCUMENTS_PER_USER", "500"))
MAX_STORAGE_BYTES_PER_USER = int(os.getenv("MAX_STORAGE_MB_PER_USER", "500")) * 1024 * 1024
ALLOWED_FIELDS = ("nom", "date_expiration", "devise", "montant")  # ordered: stable API output
CURRENCY_RE = r"EUR|USD|TND|GBP|MAD|DZD|CHF|CAD|€|£"
NUMBER_RE = r"\d{1,3}(?:[ \u00a0.,]\d{3})+(?:[.,]\d{1,2})?|\d+(?:[.,]\d{1,2})?"
DISCLAIMER = (
    "Extraction automatique indicative à partir du texte lu. Toute valeur ambiguë est marquée pour revue humaine. "
    "L’outil ne vérifie ni l’authenticité, ni la validité, ni la conformité réglementaire du document."
)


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
    """Label-anchored extraction. Never guesses: anything uncertain is marked for review."""
    value, confidence, needs_review = None, 0.0, True
    if field == "nom":
        # Letters (accents included), spaces, apostrophes and hyphens, on the same line only.
        match = re.search(r"\bNom\s*[:\-]?[ \t]+([^\W\d_][^\W\d_ '\-]*(?:[ \t'\-][^\W\d_]+)*)", text, re.IGNORECASE)
        if match:
            value, confidence, needs_review = match.group(1).strip()[:120], 0.7, False
    elif field == "date_expiration":
        labelled = re.search(r"(?:expir\w*|valable jusqu|valid until|date limite)[^\n\d]{0,30}(\d{2}/\d{2}/\d{4})", text, re.IGNORECASE)
        if labelled:
            value, confidence, needs_review = labelled.group(1), 0.6, False
        else:
            match = re.search(r"(\d{2}/\d{2}/\d{4})", text)
            if match:  # a date without an expiry label may be any date: review required
                value, confidence = match.group(1), 0.3
    elif field == "devise":
        found = list(dict.fromkeys(m.upper() for m in re.findall(rf"\b(?:EUR|USD|TND|GBP|MAD|DZD|CHF|CAD)\b", text)))
        if found:
            value, confidence = found[0], 0.8 if len(found) == 1 else 0.4
            needs_review = len(found) != 1
    elif field == "montant":
        # Only a number written next to a currency is taken as an amount, never the first number found.
        match = re.search(rf"(?:(?:{CURRENCY_RE})[ \u00a0]?({NUMBER_RE}))|(?:({NUMBER_RE})[ \u00a0]?(?:{CURRENCY_RE}))", text)
        if match:
            value, confidence = (match.group(1) or match.group(2)).strip(), 0.5
    return ExtractedField(field=field, value=value, page=None, zone=None, confidence=confidence, needs_review=needs_review)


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


def display_filename(raw: str | None) -> str:
    """Name shown to the user only (files are stored under a random id). Strips directories,
    control and bidirectional-override characters that could disguise the real extension."""
    name = os.path.basename((raw or "").replace("\\", "/"))
    name = "".join(ch for ch in name if unicodedata.category(ch) not in {"Cc", "Cf"}).strip()
    return name[:255] or "document"


def doc_dict(doc: Document, dossier_ids: list[int]) -> dict:
    created = doc.created_at
    if created is not None and created.tzinfo is None:
        created = created.replace(tzinfo=timezone.utc)
    return {
        "id": doc.id, "filename": doc.filename, "mime_type": doc.mime_type, "size": doc.size,
        "uploaded_at": created.isoformat() if created else None,
        "analysis_status": doc.analysis_status or "not_analyzed",
        "dossier_ids": sorted(dossier_ids),
    }


def _lock_user_quota(db: Session, user_id: int) -> None:
    """Serialize quota checks per account; SQLite needs a write lock, not FOR UPDATE."""
    dialect = db.get_bind().dialect.name
    if dialect == "sqlite":
        # End the read transaction opened while authenticating, then acquire a writer lock
        # before reading the quota so concurrent uploads cannot both pass a stale snapshot.
        db.commit()
        db.execute(text("BEGIN IMMEDIATE"))
        exists = db.query(User.id).filter(User.id == user_id).first()
    elif dialect == "postgresql":
        exists = db.query(User.id).filter(User.id == user_id).with_for_update().first()
    else:
        raise RuntimeError(f"Upload quota locking is unsupported for database dialect {dialect!r}")
    if exists is None:
        db.rollback()
        raise HTTPException(401, "Utilisateur invalide")


@router.post("/upload")
async def upload(
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    rate_limit.enforce(db, rate_limit.upload_user_limit(), str(user.id))
    filename = display_filename(file.filename)
    ext = os.path.splitext(filename)[1].lower()
    if ext not in ALLOWED_EXT:
        raise HTTPException(400, "Extension non autorisée")

    content = await read_upload_limited(file)
    mime_type = magic.from_buffer(content, mime=True)
    if mime_type not in ALLOWED_MIME:
        raise HTTPException(400, "Type MIME non autorisé")
    if EXT_MIME[ext] != mime_type:
        raise HTTPException(400, "Le contenu du fichier ne correspond pas à son extension")

    _lock_user_quota(db, user.id)
    count, used = db.query(func.count(Document.id), func.coalesce(func.sum(Document.size), 0)).filter(Document.user_id == user.id).one()
    if count >= MAX_DOCUMENTS_PER_USER:
        raise HTTPException(409, "Nombre maximal de documents atteint : supprimez des documents inutiles.")
    if used + len(content) > MAX_STORAGE_BYTES_PER_USER:
        raise HTTPException(409, "Espace de stockage du compte plein : supprimez des documents inutiles.")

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
    try:
        db.commit()
    except Exception:
        db.rollback()
        try:
            delete_file(path)
        except OSError:
            pass
        raise
    db.refresh(doc)
    return doc_dict(doc, [])


@router.post("/quality/{doc_id}")
def quality_check(
    doc_id: str,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    doc = db.query(Document).filter(Document.id == doc_id, Document.user_id == user.id).first()
    if not doc:
        raise HTTPException(404, "Document non trouvé")
    try:
        issues = check_quality(doc.storage_path)
    except QualityUnavailableError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    return {
        "issues": [{"issue": i.issue, "severity": i.severity, "advice": i.advice} for i in issues],
        "disclaimer": "Précontrôle technique de qualité visuelle uniquement. Ne vérifie ni l'authenticité, ni la validité, ni la conformité du document ; une revue humaine reste nécessaire.",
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
        # Recorded so the document shows "Analyse indisponible" instead of a silent failure.
        doc.analysis_status = "unavailable"
        db.commit()
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    if not text.strip():
        doc.analysis_status = "no_text"
        db.commit()
        raise HTTPException(422, "Aucun texte lisible n’a été extrait. Vérifiez la qualité du fichier.")
    # Text-based extraction is always indicative: the result must be checked manually.
    doc.analysis_status = "needs_review"
    db.commit()

    fields = [parse_field(field, text) for field in ALLOWED_FIELDS]
    unread = [field.field for field in fields if field.value is None]
    return AnalyzeResponse(
        document_id=doc.id,
        text=text[:2000],
        fields=fields,
        unread_fields=unread,
        disclaimer=DISCLAIMER,
    ).model_dump()


@router.delete("/{doc_id}")
def delete(
    doc_id: str,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    doc = db.query(Document).filter(Document.id == doc_id, Document.user_id == user.id).first()
    if not doc:
        raise HTTPException(404, "Document non trouvé")
    db.query(ChecklistItem).filter(ChecklistItem.document_id == doc.id).update({ChecklistItem.document_id: None}, synchronize_session=False)
    db.query(DossierDocument).filter(DossierDocument.document_id == doc.id).delete(synchronize_session=False)
    delete_file(doc.storage_path)
    db.delete(doc)
    db.commit()
    return {"message": "Document supprimé"}


@router.get("/")
def list_docs(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    docs = db.query(Document).filter(Document.user_id == user.id).order_by(Document.created_at.desc()).all()
    links: dict[str, list[int]] = {}
    if docs:
        rows = db.query(DossierDocument.document_id, DossierDocument.dossier_id).filter(DossierDocument.document_id.in_([d.id for d in docs]))
        for document_id, dossier_id in rows:
            links.setdefault(document_id, []).append(dossier_id)
    return [doc_dict(doc, links.get(doc.id, [])) for doc in docs]
