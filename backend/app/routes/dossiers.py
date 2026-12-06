"""Order / shipment dossiers API. Every query is scoped to the authenticated owner.

Errors use machine-readable codes in ``detail`` ({"code": ..., "field": ..., "reason": ...}).
"""

from __future__ import annotations

import json
from collections import defaultdict
from datetime import date
from typing import Any

from fastapi import APIRouter, Depends, Query, Response
from pydantic import BaseModel, Field
from sqlalchemy import or_
from sqlalchemy.orm import Session

from .. import dossiers as rules
from ..auth import get_current_user
from ..automation.catalog import EXPORT_DOCUMENTS, LANGS, pick
from ..database import get_db
from ..models import AutomationRun, ChecklistItem, Document, Dossier, DossierDocument, PendingAction, User
from .automations import _actions_out, audit, fail, iso, lang_param, load, now

router = APIRouter(prefix="/api/dossiers", tags=["dossiers"])


# --------------------------------------------------------------------------- payloads
class DossierCreate(BaseModel):
    kind: str = "order"
    status: str = rules.DEFAULT_STATUS
    fields: dict[str, Any] = Field(default_factory=dict)
    items: list[dict[str, Any]] | None = None
    document_sources: dict[str, str] = Field(default_factory=dict)


class DossierUpdate(BaseModel):
    version: int
    kind: str | None = None
    status: str | None = None
    fields: dict[str, Any] = Field(default_factory=dict)
    items: list[dict[str, Any]] | None = None
    # field -> id of a linked document the user read the value from ("source: document")
    document_sources: dict[str, str] = Field(default_factory=dict)


class ConfirmFields(BaseModel):
    version: int
    fields: list[str]


class DocumentLink(BaseModel):
    document_id: str


class ChecklistCreate(BaseModel):
    label: str | None = None
    doc_type: str | None = None
    status: str = "missing"
    note: str | None = None


class ChecklistUpdate(BaseModel):
    label: str | None = None
    status: str | None = None
    note: str | None = None
    document_id: str | None = None
    clear_document: bool = False


class ChecklistPreset(BaseModel):
    doc_types: list[str]


class RunImport(BaseModel):
    run_id: int


class TextImport(BaseModel):
    text: str = Field(min_length=1, max_length=rules.MAX_PASTED_CHARS)
    kind: str = "order"


class DraftQueue(BaseModel):
    kind: str
    language: str = "fr"
    to: str | None = Field(default=None, max_length=200)
    subject: str | None = Field(default=None, max_length=300)
    body: str | None = Field(default=None, max_length=10_000)


# --------------------------------------------------------------------------- helpers
def invalid(error: rules.DossierError):
    return fail(422, "invalid_field", field=error.field, reason=error.reason)


def get_dossier(db: Session, user: User, dossier_id: int) -> Dossier:
    dossier = db.query(Dossier).filter(Dossier.id == dossier_id, Dossier.user_id == user.id).first()
    if not dossier:
        raise fail(404, "not_found")
    return dossier


def editable(db: Session, user: User, dossier_id: int, version: int | None = None) -> Dossier:
    dossier = get_dossier(db, user, dossier_id)
    if dossier.archived_at is not None:
        raise fail(409, "archived")
    if version is not None and version != dossier.version:
        raise fail(409, "stale_version", current_version=dossier.version)
    return dossier


def owned_document(db: Session, user: User, document_id: str) -> Document:
    document = db.query(Document).filter(Document.id == document_id, Document.user_id == user.id).first()
    if not document:
        raise fail(404, "document_not_found")
    return document


def linked_ids(db: Session, dossier: Dossier) -> set[str]:
    return {d for (d,) in db.query(DossierDocument.document_id).filter(DossierDocument.dossier_id == dossier.id).all()}


def checklist_dict(item: ChecklistItem) -> dict[str, Any]:
    return {
        "id": item.id, "label": item.label, "doc_type": item.doc_type, "status": item.status,
        "source": item.source, "note": item.note, "document_id": item.document_id,
        "position": item.position, "updated_at": iso(item.updated_at),
    }


def document_dict(document: Document, added_at=None) -> dict[str, Any]:
    return {
        "id": document.id, "filename": document.filename, "mime_type": document.mime_type,
        "size": document.size, "uploaded_at": iso(document.created_at),
        "analysis_status": document.analysis_status or "not_analyzed", "added_at": iso(added_at),
    }


def serialize(db: Session, dossiers: list[Dossier], lang: str) -> list[dict[str, Any]]:
    """Batch-load checklist and documents (no N+1 queries for lists and exports)."""
    ids = [d.id for d in dossiers]
    checklists: dict[int, list[dict[str, Any]]] = defaultdict(list)
    documents: dict[int, list[dict[str, Any]]] = defaultdict(list)
    follow_ups: dict[int, dict[str, Any]] = defaultdict(lambda: {"pending": 0, "to_send": 0, "done": 0, "last_done_at": None})
    if ids:
        for item in db.query(ChecklistItem).filter(ChecklistItem.dossier_id.in_(ids)).order_by(ChecklistItem.position, ChecklistItem.id):
            checklists[item.dossier_id].append(checklist_dict(item))
        rows = (
            db.query(DossierDocument, Document)
            .join(Document, Document.id == DossierDocument.document_id)
            .filter(DossierDocument.dossier_id.in_(ids))
            .order_by(DossierDocument.added_at)
        )
        for link, document in rows:
            documents[link.dossier_id].append(document_dict(document, link.added_at))
        # Follow-ups: drafts linked to the dossier. "done" only when the user said they sent it.
        for action in db.query(PendingAction).filter(PendingAction.dossier_id.in_(ids), PendingAction.action_type == "send_email"):
            entry = follow_ups[action.dossier_id]
            if action.execution == "done_manually" and action.done_at:
                entry["done"] += 1
                done_at = iso(action.done_at)
                if not entry["last_done_at"] or done_at > entry["last_done_at"]:
                    entry["last_done_at"] = done_at
            elif action.status == "pending":
                entry["pending"] += 1
            elif action.status == "approved":
                entry["to_send"] += 1
    result = []
    for dossier in dossiers:
        meta = load(dossier.field_meta, {})
        items = load(dossier.items, [])
        fields = {key: getattr(dossier, key) for key in rules.FIELDS}
        to_review = [key for key, m in meta.items() if m.get("needs_review") or m.get("candidates")]
        if any(item.get("needs_review") for item in items):
            to_review.append("items")
        empty = [key for key in rules.TRACKED_EMPTY if not fields.get(key) and key not in to_review]
        status = rules.LEGACY_STATUSES.get(dossier.status, dossier.status)
        result.append({
            "id": dossier.id,
            "kind": dossier.kind,
            "status": status,
            "suggested_status": rules.suggest_status(status, checklists[dossier.id], to_review, empty),
            "follow_ups": dict(follow_ups[dossier.id]),
            "fields": fields,
            "field_meta": meta,
            "items": items,
            "checklist": checklists[dossier.id],
            "documents": documents[dossier.id],
            "fields_to_review": to_review,
            "empty_fields": empty,
            "checklist_open": sum(1 for item in checklists[dossier.id] if item["status"] != "present"),
            "version": dossier.version,
            "source_run_id": dossier.source_run_id,
            "archived_at": iso(dossier.archived_at),
            "created_at": iso(dossier.created_at),
            "updated_at": iso(dossier.updated_at),
        })
    return result


def dossier_owner(db: Session, dossier: Dossier) -> User:
    return db.get(User, dossier.user_id)


def one(db: Session, dossier: Dossier, lang: str) -> dict[str, Any]:
    data = serialize(db, [dossier], lang)[0]
    actions = db.query(PendingAction).filter(PendingAction.dossier_id == dossier.id).order_by(PendingAction.id.desc()).limit(50).all()
    data["actions"] = _actions_out(db, dossier_owner(db, dossier), actions)
    return data


def apply_fields(db: Session, dossier: Dossier, values: dict[str, Any], document_sources: dict[str, str]) -> list[str]:
    """Set the given fields; each change becomes a manual (or user-read document) entry."""
    meta = load(dossier.field_meta, {})
    linked = linked_ids(db, dossier)
    changed = []
    for field, raw in values.items():
        try:
            value = rules.clean_field(field, raw)
        except rules.DossierError as error:
            raise invalid(error)
        document_id = document_sources.get(field)
        if document_id and document_id not in linked:
            raise fail(422, "invalid_field", field=field, reason="document_not_linked")
        if value != getattr(dossier, field) or meta.get(field, {}).get("source") != "manual" or document_id:
            setattr(dossier, field, value)
            if value is None:
                meta.pop(field, None)
            else:
                meta[field] = rules.manual_meta(document_id)
            changed.append(field)
    for field in document_sources:
        if field not in values:
            raise fail(422, "invalid_field", field=field, reason="value_required")
    dossier.field_meta = json.dumps(meta, ensure_ascii=False)
    return changed


def set_kind_status(dossier: Dossier, kind: str | None, status: str | None) -> None:
    if kind is not None:
        if kind not in rules.KINDS:
            raise fail(422, "invalid_field", field="kind", reason="invalid")
        dossier.kind = kind
    if status is not None:
        if status not in rules.STATUSES:
            raise fail(422, "invalid_field", field="status", reason="invalid")
        dossier.status = status


def touch(dossier: Dossier) -> None:
    dossier.version += 1
    dossier.updated_at = now()


def filtered(db: Session, user: User, q: str | None, status: str | None, kind: str | None, archived: str, review: bool):
    query = db.query(Dossier).filter(Dossier.user_id == user.id)
    if archived == "false":
        query = query.filter(Dossier.archived_at.is_(None))
    elif archived == "true":
        query = query.filter(Dossier.archived_at.is_not(None))
    elif archived != "all":
        raise fail(422, "invalid_filter", field="archived")
    if status:
        if status not in rules.STATUSES:
            raise fail(422, "invalid_filter", field="status")
        query = query.filter(Dossier.status == status)
    if kind:
        if kind not in rules.KINDS:
            raise fail(422, "invalid_filter", field="kind")
        query = query.filter(Dossier.kind == kind)
    if q:
        term = q.strip()[:100].replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
        like = f"%{term}%"
        query = query.filter(or_(
            Dossier.reference.ilike(like, escape="\\"), Dossier.client_name.ilike(like, escape="\\"),
            Dossier.destination.ilike(like, escape="\\"), Dossier.notes.ilike(like, escape="\\"),
        ))
    if review:
        query = query.filter(or_(Dossier.field_meta.like('%"needs_review": true%'), Dossier.items.like('%"needs_review": true%')))
    return query.order_by(Dossier.updated_at.desc(), Dossier.id.desc())


def check_limit(db: Session, user: User) -> None:
    if db.query(Dossier).filter(Dossier.user_id == user.id).count() >= rules.MAX_DOSSIERS_PER_USER:
        raise fail(409, "limit_reached")


# --------------------------------------------------------------------------- export (declared before /{id})
@router.get("/export/preview")
def export_preview(
    columns: str | None = None, q: str | None = None, status: str | None = None, kind: str | None = None,
    archived: str = "false", review: bool = False, lang: str = Depends(lang_param),
    db: Session = Depends(get_db), user: User = Depends(get_current_user),
):
    try:
        cols = rules.parse_columns(columns)
    except rules.DossierError as error:
        raise invalid(error)
    query = filtered(db, user, q, status, kind, archived, review)
    total = query.count()
    rows = rules.export_rows(serialize(db, query.limit(5).all(), lang), cols, lang)
    return {
        "columns": [{"key": c, "label": pick(rules.EXPORT_LABELS[c], lang)} for c in cols],
        "available": [{"key": c, "label": pick(rules.EXPORT_LABELS[c], lang)} for c in rules.EXPORT_COLUMNS],
        "rows": rows, "total": total, "max_rows": rules.MAX_EXPORT_ROWS,
    }


@router.get("/export.csv")
def export_csv(
    columns: str | None = None, q: str | None = None, status: str | None = None, kind: str | None = None,
    archived: str = "false", review: bool = False, separator: str = Query(";"), lang: str = Depends(lang_param),
    db: Session = Depends(get_db), user: User = Depends(get_current_user),
):
    if separator not in (";", ","):
        raise fail(422, "invalid_filter", field="separator")
    try:
        cols = rules.parse_columns(columns)
    except rules.DossierError as error:
        raise invalid(error)
    query = filtered(db, user, q, status, kind, archived, review)
    if query.count() > rules.MAX_EXPORT_ROWS:
        raise fail(409, "export_too_large", max_rows=rules.MAX_EXPORT_ROWS)
    content = rules.to_csv(serialize(db, query.all(), lang), cols, lang, separator)
    audit(db, user, "dossier.exported", "dossier", "csv", f"columns:{len(cols)}")
    db.commit()
    filename = f"dossiers-{date.today().isoformat()}.csv"
    return Response(content=content, media_type="text/csv; charset=utf-8", headers={"Content-Disposition": f'attachment; filename="{filename}"'})


# --------------------------------------------------------------------------- CRUD
@router.get("")
def list_dossiers(
    q: str | None = None, status: str | None = None, kind: str | None = None, archived: str = "false",
    review: bool = False, page: int = Query(1, ge=1, le=10_000), page_size: int = Query(20, ge=1, le=100),
    lang: str = Depends(lang_param), db: Session = Depends(get_db), user: User = Depends(get_current_user),
):
    query = filtered(db, user, q, status, kind, archived, review)
    total = query.count()
    items = serialize(db, query.offset((page - 1) * page_size).limit(page_size).all(), lang)
    return {"items": items, "total": total, "page": page, "page_size": page_size}


@router.post("")
def create_dossier(payload: DossierCreate, lang: str = Depends(lang_param), db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    check_limit(db, user)
    if payload.document_sources:
        raise fail(422, "invalid_field", field="document_sources", reason="document_not_linked")
    dossier = Dossier(user_id=user.id, version=1)
    set_kind_status(dossier, payload.kind, payload.status)
    db.add(dossier)
    db.flush()
    apply_fields(db, dossier, payload.fields, {})
    try:
        dossier.items = json.dumps(rules.merge_items([], rules.clean_items(payload.items)), ensure_ascii=False)
    except rules.DossierError as error:
        raise invalid(error)
    audit(db, user, "dossier.created", "dossier", dossier.id, "manual")
    db.commit()
    db.refresh(dossier)
    return one(db, dossier, lang)


@router.get("/{dossier_id}")
def read_dossier(dossier_id: int, lang: str = Depends(lang_param), db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    return one(db, get_dossier(db, user, dossier_id), lang)


@router.patch("/{dossier_id}")
def update_dossier(dossier_id: int, payload: DossierUpdate, lang: str = Depends(lang_param), db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    dossier = editable(db, user, dossier_id, payload.version)
    set_kind_status(dossier, payload.kind, payload.status)
    changed = apply_fields(db, dossier, payload.fields, payload.document_sources)
    if payload.items is not None:
        try:
            dossier.items = json.dumps(rules.merge_items(load(dossier.items, []), rules.clean_items(payload.items)), ensure_ascii=False)
        except rules.DossierError as error:
            raise invalid(error)
        changed.append("items")
    touch(dossier)
    audit(db, user, "dossier.updated", "dossier", dossier.id, ",".join(changed)[:200] or None)
    db.commit()
    db.refresh(dossier)
    return one(db, dossier, lang)


@router.post("/{dossier_id}/confirm")
def confirm_fields(dossier_id: int, payload: ConfirmFields, lang: str = Depends(lang_param), db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    """The user checked a value taken from text and confirms it as is."""
    dossier = editable(db, user, dossier_id, payload.version)
    meta = load(dossier.field_meta, {})
    items = load(dossier.items, [])
    for field in payload.fields:
        if field == "items":
            if not items:
                raise fail(422, "invalid_field", field="items", reason="value_required")
            items = [{**item, "needs_review": False} for item in items]
            continue
        if field not in rules.FIELDS or getattr(dossier, field) in (None, ""):
            raise fail(422, "invalid_field", field=field, reason="value_required")
        entry = meta.get(field, rules.manual_meta())
        entry.update({"needs_review": False, "confirmed": True, "reason": None, "updated_at": rules.now().isoformat()})
        entry.pop("candidates", None)
        meta[field] = entry
    dossier.field_meta = json.dumps(meta, ensure_ascii=False)
    dossier.items = json.dumps(items, ensure_ascii=False)
    touch(dossier)
    audit(db, user, "dossier.confirmed", "dossier", dossier.id, ",".join(payload.fields)[:200])
    db.commit()
    db.refresh(dossier)
    return one(db, dossier, lang)


@router.post("/{dossier_id}/archive")
def archive(dossier_id: int, lang: str = Depends(lang_param), db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    dossier = get_dossier(db, user, dossier_id)
    if dossier.archived_at is None:
        dossier.archived_at = now()
        touch(dossier)
        audit(db, user, "dossier.archived", "dossier", dossier.id)
        db.commit()
        db.refresh(dossier)
    return one(db, dossier, lang)


@router.post("/{dossier_id}/unarchive")
def unarchive(dossier_id: int, lang: str = Depends(lang_param), db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    dossier = get_dossier(db, user, dossier_id)
    if dossier.archived_at is not None:
        dossier.archived_at = None
        touch(dossier)
        audit(db, user, "dossier.unarchived", "dossier", dossier.id)
        db.commit()
        db.refresh(dossier)
    return one(db, dossier, lang)


@router.delete("/{dossier_id}")
def delete_dossier(dossier_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    """Permanent deletion, only for an archived dossier. Uploaded documents themselves are kept."""
    dossier = get_dossier(db, user, dossier_id)
    if dossier.archived_at is None:
        raise fail(409, "archive_first")
    db.query(ChecklistItem).filter(ChecklistItem.dossier_id == dossier.id).delete(synchronize_session=False)
    db.query(DossierDocument).filter(DossierDocument.dossier_id == dossier.id).delete(synchronize_session=False)
    db.query(PendingAction).filter(PendingAction.dossier_id == dossier.id, PendingAction.status == "pending").delete(synchronize_session=False)
    db.query(PendingAction).filter(PendingAction.dossier_id == dossier.id).update({PendingAction.dossier_id: None}, synchronize_session=False)
    audit(db, user, "dossier.deleted", "dossier", dossier.id)
    db.delete(dossier)
    db.commit()
    return {"message": "deleted"}


# --------------------------------------------------------------------------- import from an analysed text
@router.post("/from-run")
def create_from_run(payload: RunImport, lang: str = Depends(lang_param), db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    run = db.query(AutomationRun).filter(AutomationRun.id == payload.run_id, AutomationRun.user_id == user.id).first()
    if not run:
        raise fail(404, "run_not_found")
    check_limit(db, user)
    output = load(run.output, {})
    values, meta, items = rules.from_run_output(output, run.id)
    checklist = rules.checklist_from_run_output(output)
    if not values and not meta and not items and not checklist:
        raise fail(422, "nothing_to_import")
    dossier = Dossier(user_id=user.id, kind="shipment" if checklist and not values else "order", status=rules.DEFAULT_STATUS,
                      version=1, source_run_id=run.id, field_meta=json.dumps(meta, ensure_ascii=False),
                      items=json.dumps(items, ensure_ascii=False))
    for key, value in values.items():
        setattr(dossier, key, value)
    db.add(dossier)
    db.flush()
    for position, (doc_type, status) in enumerate(checklist):
        db.add(ChecklistItem(dossier_id=dossier.id, label=pick(EXPORT_DOCUMENTS[doc_type]["label"], lang), doc_type=doc_type,
                             status=status, source="text", position=position))
    audit(db, user, "dossier.created", "dossier", dossier.id, f"from_run:{run.id}")
    db.commit()
    db.refresh(dossier)
    return one(db, dossier, lang)


def merge_output(db: Session, dossier: Dossier, output: dict[str, Any], run_id: int | None, lang: str) -> tuple[list[str], list[dict[str, Any]]]:
    """Fill only empty fields from an analysis result; manual entries are never overwritten."""
    values, new_meta, new_items = rules.from_run_output(output, run_id)
    meta = load(dossier.field_meta, {})
    filled, conflicts = [], []
    for key, entry in new_meta.items():
        current = getattr(dossier, key)
        if current in (None, "") and meta.get(key, {}).get("source") != "manual":
            if key in values:
                setattr(dossier, key, values[key])
            meta[key] = entry
            filled.append(key)
        elif key in values and values[key] != current:
            conflicts.append({"field": key, "current": current, "found": values[key]})
    items = load(dossier.items, [])
    if new_items and not items:
        items = new_items
        filled.append("items")
    existing = {item.doc_type: item for item in db.query(ChecklistItem).filter(ChecklistItem.dossier_id == dossier.id)}
    position = len(existing)
    for doc_type, status in rules.checklist_from_run_output(output):
        item = existing.get(doc_type)
        if item is None:
            if len(existing) >= rules.MAX_CHECKLIST:
                break
            item = ChecklistItem(dossier_id=dossier.id, label=pick(EXPORT_DOCUMENTS[doc_type]["label"], lang), doc_type=doc_type,
                                 status=status, source="text", position=position)
            db.add(item)
            existing[doc_type] = item
            position += 1
            filled.append(f"checklist:{doc_type}")
        elif item.source == "text" and item.status != status:
            item.status = status  # a manual status is never replaced by a text match
            filled.append(f"checklist:{doc_type}")
    dossier.field_meta = json.dumps(meta, ensure_ascii=False)
    dossier.items = json.dumps(items, ensure_ascii=False)
    return filled, conflicts


@router.post("/from-text")
def create_from_text(payload: TextImport, lang: str = Depends(lang_param), db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    """New order file from pasted order text (e-mail, PO…). The text itself is not stored."""
    check_limit(db, user)
    dossier = Dossier(user_id=user.id, version=1)
    set_kind_status(dossier, payload.kind, rules.DEFAULT_STATUS)
    db.add(dossier)
    db.flush()
    filled, _ = merge_output(db, dossier, rules.analyse_pasted_text(payload.text, lang), None, lang)
    if not filled:
        db.rollback()
        raise fail(422, "nothing_to_import")
    audit(db, user, "dossier.created", "dossier", dossier.id, "from_text")
    db.commit()
    db.refresh(dossier)
    return {"dossier": one(db, dossier, lang), "filled": filled, "conflicts": []}


@router.post("/{dossier_id}/import-text")
def import_text(dossier_id: int, payload: TextImport, lang: str = Depends(lang_param), db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    """Complete an existing file from pasted text: empty fields only, differences listed as conflicts."""
    dossier = editable(db, user, dossier_id)
    filled, conflicts = merge_output(db, dossier, rules.analyse_pasted_text(payload.text, lang), None, lang)
    touch(dossier)
    audit(db, user, "dossier.imported", "dossier", dossier.id, "text")
    db.commit()
    db.refresh(dossier)
    return {"dossier": one(db, dossier, lang), "filled": filled, "conflicts": conflicts}


@router.post("/{dossier_id}/import-run")
def import_run(dossier_id: int, payload: RunImport, lang: str = Depends(lang_param), db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    """Complete an existing dossier: only empty fields are filled, manual entries are never overwritten."""
    dossier = editable(db, user, dossier_id)
    run = db.query(AutomationRun).filter(AutomationRun.id == payload.run_id, AutomationRun.user_id == user.id).first()
    if not run:
        raise fail(404, "run_not_found")
    output = load(run.output, {})
    filled, conflicts = merge_output(db, dossier, output, run.id, lang)
    touch(dossier)
    audit(db, user, "dossier.imported", "dossier", dossier.id, f"run:{run.id}")
    db.commit()
    db.refresh(dossier)
    return {"dossier": one(db, dossier, lang), "filled": filled, "conflicts": conflicts}


# --------------------------------------------------------------------------- documents
@router.post("/{dossier_id}/documents")
def attach_document(dossier_id: int, payload: DocumentLink, lang: str = Depends(lang_param), db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    dossier = editable(db, user, dossier_id)
    document = owned_document(db, user, payload.document_id)
    linked = linked_ids(db, dossier)
    if document.id not in linked:
        if len(linked) >= rules.MAX_DOCUMENTS:
            raise fail(409, "limit_reached")
        db.add(DossierDocument(dossier_id=dossier.id, document_id=document.id))
        touch(dossier)
        audit(db, user, "dossier.document_attached", "dossier", dossier.id, document.id)
        db.commit()
        db.refresh(dossier)
    return one(db, dossier, lang)


@router.delete("/{dossier_id}/documents/{document_id}")
def detach_document(dossier_id: int, document_id: str, lang: str = Depends(lang_param), db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    """Detach only: the file stays in the document library."""
    dossier = editable(db, user, dossier_id)
    deleted = db.query(DossierDocument).filter(DossierDocument.dossier_id == dossier.id, DossierDocument.document_id == document_id).delete(synchronize_session=False)
    if not deleted:
        raise fail(404, "document_not_found")
    db.query(ChecklistItem).filter(ChecklistItem.dossier_id == dossier.id, ChecklistItem.document_id == document_id).update({ChecklistItem.document_id: None}, synchronize_session=False)
    meta = load(dossier.field_meta, {})
    for entry in meta.values():
        if entry.get("document_id") == document_id:
            entry["document_id"] = None
            entry["source"] = "manual"
    dossier.field_meta = json.dumps(meta, ensure_ascii=False)
    touch(dossier)
    audit(db, user, "dossier.document_detached", "dossier", dossier.id, document_id)
    db.commit()
    db.refresh(dossier)
    return one(db, dossier, lang)


# --------------------------------------------------------------------------- checklist
def _checklist_item(db: Session, dossier: Dossier, item_id: int) -> ChecklistItem:
    item = db.query(ChecklistItem).filter(ChecklistItem.id == item_id, ChecklistItem.dossier_id == dossier.id).first()
    if not item:
        raise fail(404, "not_found")
    return item


def _clean_label(raw: str | None) -> str:
    label = " ".join((raw or "").split())
    if not label:
        raise fail(422, "invalid_field", field="label", reason="required")
    if len(label) > 200:
        raise fail(422, "invalid_field", field="label", reason="too_long")
    return label


def _clean_note(raw: str | None) -> str | None:
    note = " ".join((raw or "").split()) or None
    if note and len(note) > 500:
        raise fail(422, "invalid_field", field="note", reason="too_long")
    return note


@router.post("/{dossier_id}/checklist")
def add_checklist_item(dossier_id: int, payload: ChecklistCreate, lang: str = Depends(lang_param), db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    dossier = editable(db, user, dossier_id)
    count = db.query(ChecklistItem).filter(ChecklistItem.dossier_id == dossier.id).count()
    if count >= rules.MAX_CHECKLIST:
        raise fail(409, "limit_reached")
    if payload.status not in rules.CHECK_STATUSES:
        raise fail(422, "invalid_field", field="status", reason="invalid")
    if payload.doc_type is not None and payload.doc_type not in EXPORT_DOCUMENTS:
        raise fail(422, "invalid_field", field="doc_type", reason="invalid")
    label = _clean_label(payload.label or (pick(EXPORT_DOCUMENTS[payload.doc_type]["label"], lang) if payload.doc_type else None))
    db.add(ChecklistItem(dossier_id=dossier.id, label=label, doc_type=payload.doc_type, status=payload.status,
                         source="manual", note=_clean_note(payload.note), position=count))
    touch(dossier)
    audit(db, user, "dossier.checklist_added", "dossier", dossier.id)
    db.commit()
    db.refresh(dossier)
    return one(db, dossier, lang)


@router.post("/{dossier_id}/checklist/preset")
def add_checklist_preset(dossier_id: int, payload: ChecklistPreset, lang: str = Depends(lang_param), db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    """Add standard export documents (skipping those already listed), all marked missing."""
    dossier = editable(db, user, dossier_id)
    if not payload.doc_types or any(d not in EXPORT_DOCUMENTS for d in payload.doc_types):
        raise fail(422, "invalid_field", field="doc_types", reason="invalid")
    existing = {d for (d,) in db.query(ChecklistItem.doc_type).filter(ChecklistItem.dossier_id == dossier.id)}
    count = db.query(ChecklistItem).filter(ChecklistItem.dossier_id == dossier.id).count()
    for doc_type in dict.fromkeys(payload.doc_types):
        if doc_type in existing:
            continue
        if count >= rules.MAX_CHECKLIST:
            raise fail(409, "limit_reached")
        db.add(ChecklistItem(dossier_id=dossier.id, label=pick(EXPORT_DOCUMENTS[doc_type]["label"], lang), doc_type=doc_type,
                             status="missing", source="manual", position=count))
        count += 1
    touch(dossier)
    audit(db, user, "dossier.checklist_added", "dossier", dossier.id, "preset")
    db.commit()
    db.refresh(dossier)
    return one(db, dossier, lang)


@router.patch("/{dossier_id}/checklist/{item_id}")
def update_checklist_item(dossier_id: int, item_id: int, payload: ChecklistUpdate, lang: str = Depends(lang_param), db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    dossier = editable(db, user, dossier_id)
    item = _checklist_item(db, dossier, item_id)
    if payload.label is not None:
        item.label = _clean_label(payload.label)
    if payload.status is not None:
        if payload.status not in rules.CHECK_STATUSES:
            raise fail(422, "invalid_field", field="status", reason="invalid")
        item.status = payload.status
    if payload.note is not None:
        item.note = _clean_note(payload.note)
    if payload.clear_document:
        item.document_id = None
    elif payload.document_id is not None:
        if payload.document_id not in linked_ids(db, dossier):
            raise fail(422, "invalid_field", field="document_id", reason="document_not_linked")
        item.document_id = payload.document_id
    item.source = "manual"  # the user decided: no longer an indicative text match
    item.updated_at = now()
    touch(dossier)
    audit(db, user, "dossier.checklist_updated", "dossier", dossier.id, str(item.id))
    db.commit()
    db.refresh(dossier)
    return one(db, dossier, lang)


@router.delete("/{dossier_id}/checklist/{item_id}")
def delete_checklist_item(dossier_id: int, item_id: int, lang: str = Depends(lang_param), db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    dossier = editable(db, user, dossier_id)
    db.delete(_checklist_item(db, dossier, item_id))
    touch(dossier)
    audit(db, user, "dossier.checklist_removed", "dossier", dossier.id, str(item_id))
    db.commit()
    db.refresh(dossier)
    return one(db, dossier, lang)


# --------------------------------------------------------------------------- drafts and actions
def _draft_lang(raw: str) -> str:
    return raw if raw in LANGS else "fr"


@router.get("/{dossier_id}/drafts/{kind}")
def preview_draft(dossier_id: int, kind: str, language: str = "fr", lang: str = Depends(lang_param), db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    dossier = get_dossier(db, user, dossier_id)
    if kind not in rules.DRAFT_KINDS:
        raise fail(404, "not_found")
    data = serialize(db, [dossier], lang)[0]
    draft = rules.build_draft(kind, data, data["checklist"], _draft_lang(language))
    if draft is None:
        raise fail(409, "nothing_to_draft")
    return {**draft, "dossier_version": dossier.version}


@router.post("/{dossier_id}/actions")
def queue_draft(dossier_id: int, payload: DraftQueue, lang: str = Depends(lang_param), db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    """Queue a draft for approval. Approving it never sends anything: it must be done manually."""
    dossier = editable(db, user, dossier_id)
    if payload.kind not in rules.DRAFT_KINDS:
        raise fail(422, "invalid_field", field="kind", reason="invalid")
    data = serialize(db, [dossier], lang)[0]
    draft = rules.build_draft(payload.kind, data, data["checklist"], _draft_lang(payload.language))
    if draft is None:
        raise fail(409, "nothing_to_draft")
    to = (payload.to if payload.to is not None else draft["to"]) or None
    if to and not rules.EMAIL_RE.match(to.strip()):
        raise fail(422, "invalid_field", field="to", reason="invalid_email")
    subject = (payload.subject if payload.subject is not None else draft["subject"]).strip()
    body = (payload.body if payload.body is not None else draft["body"]).strip()
    if not subject or not body:
        raise fail(422, "invalid_field", field="body" if subject else "subject", reason="required")
    label = {"missing_documents": "send_email_missing", "clarification": "send_email_clarification"}[payload.kind]
    content = {"label": label, "kind": payload.kind, "to": to.strip() if to else None, "subject": subject, "body": body,
               "language": draft["language"], "dossier_version": dossier.version}
    for existing in db.query(PendingAction).filter(PendingAction.dossier_id == dossier.id, PendingAction.status == "pending"):
        if load(existing.payload, {}).get("body") == body:  # double click / repeated request
            return {**_actions_out(db, user, [existing])[0], "duplicate": True}
    action = PendingAction(user_id=user.id, dossier_id=dossier.id, action_type="send_email", payload=json.dumps(content, ensure_ascii=False))
    db.add(action)
    db.flush()
    audit(db, user, "dossier.action_prepared", "dossier", dossier.id, f"action:{action.id}")
    db.commit()
    db.refresh(action)
    return {**_actions_out(db, user, [action])[0], "duplicate": False}
