"""Guided automations: catalog, profile, builder, test runs, approvals, history and kill switch.

Error responses use machine-readable codes in ``detail`` (``{"code": ...}``) so the frontend can
show a translated message; raw technical errors are never returned.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import re
from datetime import datetime, timedelta, timezone
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from ..auth import SECRET_KEY, get_current_user
from ..database import get_db
from ..models import AuditLog, Automation, AutomationRun, Document, Dossier, PendingAction, User
from ..automation import catalog
from ..retention import policy as retention_policy, purge_expired
from ..automation.engine import (
    MAX_DESCRIPTION_CHARS,
    MAX_INPUT_CHARS,
    AnswerError,
    build_proposal,
    default_answers,
    match_request,
    missing_integrations,
    run_template,
    validate_answers,
    validate_trigger,
)

router = APIRouter(prefix="/api", tags=["automations"])

ACTIVE_STATUSES = {"active"}
MAX_AUTOMATIONS_PER_USER = 50
DUPLICATE_RUN_WINDOW_SECONDS = 30
EXCERPT_CHARS = 120
_EMAIL_MASK = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
_NUMBER_MASK = re.compile(r"\+?\d[\d .-]{5,}\d")


def masked_excerpt(text: str) -> str:
    """Short excerpt for the history: e-mail addresses and long numbers are hidden."""
    excerpt = _EMAIL_MASK.sub("[e-mail]", text.strip()[: EXCERPT_CHARS * 2])
    excerpt = _NUMBER_MASK.sub("[…]", excerpt)
    return excerpt[:EXCERPT_CHARS]


def input_fingerprint(automation: Automation, text: str) -> str:
    message = f"{automation.id}:{automation.config_version}:{' '.join(text.split())}".encode()
    return hmac.new(SECRET_KEY.encode(), message, hashlib.sha256).hexdigest()


def invalidate_validation(automation: Automation) -> None:
    """Any behavioural change requires a new test and a new approval before activation."""
    automation.config_version += 1
    automation.approved_at = None
    automation.approved_version = None
    automation.status = "configured" if automation.answers else "draft"


def test_is_current(automation: Automation) -> bool:
    return automation.tested_version is not None and automation.tested_version == automation.config_version


def approval_is_current(automation: Automation) -> bool:
    return automation.approved_version is not None and automation.approved_version == automation.config_version


def fail(status: int, code: str, **extra: Any) -> HTTPException:
    return HTTPException(status_code=status, detail={"code": code, **extra})


def lang_param(lang: str = Query("fr")) -> str:
    return lang if lang in catalog.LANGS else "fr"


def now() -> datetime:
    return datetime.now(timezone.utc)


def audit(db: Session, user: User, action: str, entity_type: str, entity_id: Any, details: str | None = None) -> None:
    db.add(AuditLog(user_id=user.id, action=action, entity_type=entity_type, entity_id=str(entity_id), details=details))


def iso(value: datetime | None) -> str | None:
    if value is None:
        return None
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return value.isoformat()


def load(raw: str | None, fallback: Any) -> Any:
    if not raw:
        return fallback
    try:
        return json.loads(raw)
    except ValueError:
        return fallback


def get_owned(db: Session, user: User, automation_id: int) -> Automation:
    automation = db.query(Automation).filter(Automation.id == automation_id, Automation.user_id == user.id).first()
    if not automation:
        raise fail(404, "not_found")
    return automation


def user_document_ids(db: Session, user: User) -> set[str]:
    return {doc_id for (doc_id,) in db.query(Document.id).filter(Document.user_id == user.id).all()}


def run_dict(run: AutomationRun, duplicate: bool = False) -> dict[str, Any]:
    return {
        "duplicate": duplicate,
        "id": run.id,
        "kind": run.kind,
        "status": run.status,
        "config_version": run.config_version,
        "input_excerpt": run.input_excerpt,
        "output": load(run.output, {}),
        "created_at": iso(run.created_at),
    }


ACTION_STATES = {
    # (status, execution) -> state shown to the user. No connector executes an action yet, so
    # "executed_automatically" is never produced.
    ("pending", "not_executed"): "to_validate",
    ("approved", "manual_required"): "approved_todo",
    ("approved", "done_manually"): "done_manually",
    ("rejected", "not_executed"): "rejected",
}


def action_state(action: PendingAction) -> str:
    if action.status == "pending":
        return "to_validate"
    if action.status == "rejected":
        return "rejected"
    return ACTION_STATES.get((action.status, action.execution), "approved_todo")


def action_dict(
    action: PendingAction,
    automation_name: str | None = None,
    dossier_version: int | None = None,
    dossier_reference: str | None = None,
    done_by: str | None = None,
) -> dict[str, Any]:
    payload = load(action.payload, {})
    built_on = payload.get("dossier_version")
    return {
        "id": action.id,
        "automation_id": action.automation_id,
        "automation_name": automation_name,
        "run_id": action.run_id,
        "dossier_id": action.dossier_id,
        "dossier_reference": dossier_reference,
        # The dossier was edited after the draft was prepared: the user should re-check it.
        "dossier_outdated": bool(action.dossier_id and dossier_version and built_on and built_on != dossier_version),
        "type": action.action_type,
        "payload": payload,
        "status": action.status,
        "execution": action.execution,
        "state": action_state(action),
        "decided_at": iso(action.decided_at),
        "done_at": iso(action.done_at),
        "done_by": done_by,
        "created_at": iso(action.created_at),
    }


def activation_blockers(automation: Automation) -> list[str]:
    blockers: list[str] = []
    trigger = load(automation.trigger, None)
    # A missing integration is reported first: no new test or approval can lift it.
    if trigger and missing_integrations(trigger["mode"], trigger.get("event")):
        blockers.append("integration_required")
    if automation.answers is None:
        blockers.append("not_configured")
    if not test_is_current(automation):
        blockers.append("not_tested")
    if not approval_is_current(automation):
        blockers.append("not_approved")
    if not trigger:
        blockers.append("no_trigger")
    return blockers


def automation_dict(db: Session, automation: Automation, lang: str, detailed: bool = False) -> dict[str, Any]:
    answers = load(automation.answers, None)
    trigger = load(automation.trigger, None)
    pending = db.query(PendingAction).filter(PendingAction.automation_id == automation.id, PendingAction.status == "pending").count()
    data: dict[str, Any] = {
        "id": automation.id,
        "name": automation.name,
        "description": automation.description,
        "template": catalog.localized_template_summary(automation.template_id, lang),
        "status": automation.status,
        "trigger": trigger,
        "pending_actions": pending,
        "created_at": iso(automation.created_at),
        "updated_at": iso(automation.updated_at),
        "approved_at": iso(automation.approved_at),
    }
    if detailed:
        last_test = (
            db.query(AutomationRun)
            .filter(AutomationRun.automation_id == automation.id, AutomationRun.kind == "test")
            .order_by(AutomationRun.id.desc())
            .first()
        )
        data.update({
            "questions": catalog.localized_questions(automation.template_id, lang),
            "answers": answers if answers is not None else default_answers(automation.template_id),
            "answers_saved": answers is not None,
            "proposal": build_proposal(automation.template_id, answers, lang) if answers is not None else None,
            "missing_integrations": [
                {"id": cid, "label": catalog.pick(catalog.CONNECTIONS[cid]["label"], lang)}
                for cid in (missing_integrations(trigger["mode"], trigger.get("event")) if trigger else [])
            ],
            "activation_blockers": activation_blockers(automation),
            "last_test": run_dict(last_test) if last_test else None,
            "test_is_current": test_is_current(automation),
            "approval_is_current": approval_is_current(automation),
            "config_version": automation.config_version,
        })
    return data


# --------------------------------------------------------------------------- catalog & profile
@router.get("/catalog")
def get_catalog(lang: str = Depends(lang_param)):
    return {
        "sectors": [catalog.localized_sector(key, lang) for key in catalog.SECTORS],
        "trigger_modes": list(catalog.TRIGGER_MODES),
        "event_sources": [{"id": key, "connection": conn, "label": catalog.pick(catalog.CONNECTIONS[conn]["label"], lang)} for key, conn in catalog.EVENT_SOURCES.items()],
        "limits": {"description": MAX_DESCRIPTION_CHARS, "input": MAX_INPUT_CHARS},
    }


class SectorUpdate(BaseModel):
    business_sector: str


@router.get("/profile")
def get_profile(user: User = Depends(get_current_user)):
    return {"email": user.email, "is_admin": bool(user.is_admin), "mfa_enabled": bool(user.mfa_enabled), "business_sector": user.business_sector}


@router.post("/profile/sector")
def set_sector(payload: SectorUpdate, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    if payload.business_sector not in catalog.SECTORS:
        raise fail(400, "unknown_sector")
    user.business_sector = payload.business_sector
    audit(db, user, "profile.sector_changed", "user", user.id, payload.business_sector)
    db.commit()
    return {"business_sector": user.business_sector}


# --------------------------------------------------------------------------- builder
class MatchRequest(BaseModel):
    description: str = Field(max_length=MAX_DESCRIPTION_CHARS)


@router.post("/automations/match")
def match(payload: MatchRequest, user: User = Depends(get_current_user), lang: str = Depends(lang_param)):
    result = match_request(payload.description, user.business_sector)
    if result["status"] == "matched":
        result["template"] = catalog.localized_template_summary(result["template_id"], lang)
        result["alternatives"] = [catalog.localized_template_summary(tid, lang) for tid in result["alternatives"]]
    return result


class AutomationCreate(BaseModel):
    template_id: str
    description: str = Field(min_length=1, max_length=MAX_DESCRIPTION_CHARS)
    name: str | None = Field(default=None, max_length=120)


@router.post("/automations")
def create_automation(payload: AutomationCreate, db: Session = Depends(get_db), user: User = Depends(get_current_user), lang: str = Depends(lang_param)):
    template = catalog.TEMPLATES.get(payload.template_id)
    if not template:
        raise fail(400, "unknown_template")
    if not user.business_sector:
        raise fail(400, "sector_required")
    if template["sector"] != user.business_sector:
        raise fail(400, "template_not_for_sector")
    if catalog.SECTORS[user.business_sector]["status"] == "coming_soon":
        raise fail(400, "sector_unavailable")
    if db.query(Automation).filter(Automation.user_id == user.id).count() >= MAX_AUTOMATIONS_PER_USER:
        raise fail(409, "limit_reached")
    name = (payload.name or "").strip() or catalog.pick(template["title"], lang)
    automation = Automation(
        user_id=user.id,
        template_id=payload.template_id,
        name=name,
        description=payload.description.strip(),
        status="draft",
        trigger=json.dumps({"mode": "on_demand"}),
    )
    db.add(automation)
    db.flush()
    audit(db, user, "automation.created", "automation", automation.id, payload.template_id)
    db.commit()
    db.refresh(automation)
    return automation_dict(db, automation, lang, detailed=True)


@router.get("/automations/")
@router.get("/automations")
def list_automations(db: Session = Depends(get_db), user: User = Depends(get_current_user), lang: str = Depends(lang_param)):
    items = db.query(Automation).filter(Automation.user_id == user.id).order_by(Automation.id.desc()).all()
    return [automation_dict(db, item, lang) for item in items]


@router.get("/automations/{automation_id}")
def get_automation(automation_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user), lang: str = Depends(lang_param)):
    return automation_dict(db, get_owned(db, user, automation_id), lang, detailed=True)


class AnswersUpdate(BaseModel):
    answers: dict[str, Any]


@router.post("/automations/{automation_id}/answers")
def save_answers(automation_id: int, payload: AnswersUpdate, db: Session = Depends(get_db), user: User = Depends(get_current_user), lang: str = Depends(lang_param)):
    automation = get_owned(db, user, automation_id)
    if automation.status in ACTIVE_STATUSES:
        raise fail(409, "pause_first")
    try:
        cleaned = validate_answers(automation.template_id, payload.answers, user_document_ids(db, user))
    except AnswerError as error:
        raise fail(422, "invalid_answer", field=error.question_id, reason=error.code)
    if load(automation.answers, None) != cleaned:
        automation.answers = json.dumps(cleaned)
        invalidate_validation(automation)
        audit(db, user, "automation.configured", "automation", automation.id)
    db.commit()
    db.refresh(automation)
    return automation_dict(db, automation, lang, detailed=True)


class RunRequest(BaseModel):
    input_text: str = Field(min_length=1, max_length=MAX_INPUT_CHARS)


def _execute(db: Session, user: User, automation: Automation, text: str, kind: str, lang: str) -> AutomationRun:
    answers = load(automation.answers, None)
    if answers is None:
        raise fail(409, "not_configured")
    if not text.strip():
        raise fail(422, "empty_input")
    reference_name = None
    reference_id = answers.get("reference_document")
    if reference_id:
        doc = db.query(Document).filter(Document.id == reference_id, Document.user_id == user.id).first()
        if not doc:
            raise fail(409, "reference_missing")
        reference_name = doc.filename
    output = run_template(automation.template_id, answers, text, lang, reference_name)
    review_warnings = {"uncertain_values", "documents_to_verify"}
    status = "needs_review" if output["missing"] or review_warnings & set(output["warnings"]) else "completed"
    run = AutomationRun(
        automation_id=automation.id,
        user_id=user.id,
        kind=kind,
        status=status,
        config_version=automation.config_version,
        input_excerpt=masked_excerpt(text),
        input_hash=input_fingerprint(automation, text) if kind == "live" else None,
        output=json.dumps(output, ensure_ascii=False),
    )
    db.add(run)
    db.flush()
    return run


@router.post("/automations/{automation_id}/test")
def test_automation(automation_id: int, payload: RunRequest, db: Session = Depends(get_db), user: User = Depends(get_current_user), lang: str = Depends(lang_param)):
    """Dry run: shows what would be prepared. Proposed actions are previews and never queued."""
    automation = get_owned(db, user, automation_id)
    purge_expired(db, user_id=user.id)
    run = _execute(db, user, automation, payload.input_text, "test", lang)
    automation.tested_version = automation.config_version
    if automation.status in ("draft", "configured"):
        automation.status = "tested"
    audit(db, user, "automation.tested", "automation", automation.id, f"run:{run.id}")
    db.commit()
    db.refresh(run)
    return run_dict(run)


@router.post("/automations/{automation_id}/approve")
def approve_automation(automation_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user), lang: str = Depends(lang_param)):
    automation = get_owned(db, user, automation_id)
    if not test_is_current(automation):
        raise fail(409, "not_tested")
    if approval_is_current(automation):  # repeated click: nothing new to approve
        return automation_dict(db, automation, lang, detailed=True)
    if automation.status in ("draft", "configured", "tested"):
        automation.status = "approved"
    automation.approved_at = now()
    automation.approved_version = automation.config_version
    audit(db, user, "automation.approved", "automation", automation.id)
    db.commit()
    db.refresh(automation)
    return automation_dict(db, automation, lang, detailed=True)


class TriggerUpdate(BaseModel):
    mode: str
    schedule: dict[str, Any] | None = None
    event: str | None = None


@router.post("/automations/{automation_id}/trigger")
def set_trigger(automation_id: int, payload: TriggerUpdate, db: Session = Depends(get_db), user: User = Depends(get_current_user), lang: str = Depends(lang_param)):
    automation = get_owned(db, user, automation_id)
    if automation.status in ACTIVE_STATUSES:
        raise fail(409, "pause_first")
    try:
        config = validate_trigger(payload.mode, payload.schedule, payload.event)
    except AnswerError as error:
        raise fail(422, "invalid_trigger", field=error.question_id)
    if load(automation.trigger, None) != config:
        # Changing the trigger, the schedule or the event changes behaviour: re-test and re-approve.
        automation.trigger = json.dumps(config)
        invalidate_validation(automation)
        audit(db, user, "automation.trigger_set", "automation", automation.id, config["mode"])
    db.commit()
    db.refresh(automation)
    return automation_dict(db, automation, lang, detailed=True)


@router.post("/automations/{automation_id}/activate")
def activate(automation_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user), lang: str = Depends(lang_param)):
    automation = get_owned(db, user, automation_id)
    if automation.status == "active":
        return automation_dict(db, automation, lang, detailed=True)
    blockers = activation_blockers(automation)
    if blockers:
        raise fail(409, blockers[0], blockers=blockers)
    automation.status = "active"
    automation.activated_at = now()
    audit(db, user, "automation.activated", "automation", automation.id)
    db.commit()
    db.refresh(automation)
    return automation_dict(db, automation, lang, detailed=True)


@router.post("/automations/{automation_id}/pause")
def pause(automation_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user), lang: str = Depends(lang_param)):
    automation = get_owned(db, user, automation_id)
    if automation.status != "active":
        raise fail(409, "not_active")
    automation.status = "paused"
    audit(db, user, "automation.paused", "automation", automation.id)
    db.commit()
    db.refresh(automation)
    return automation_dict(db, automation, lang, detailed=True)


@router.post("/automations/pause-all")
def pause_all(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    """Kill switch: suspends every active automation of the user in one call."""
    items = db.query(Automation).filter(Automation.user_id == user.id, Automation.status == "active").all()
    for automation in items:
        automation.status = "paused"
        audit(db, user, "automation.paused", "automation", automation.id, "pause_all")
    db.commit()
    return {"paused": len(items)}


@router.post("/automations/{automation_id}/runs")
def run_now(automation_id: int, payload: RunRequest, db: Session = Depends(get_db), user: User = Depends(get_current_user), lang: str = Depends(lang_param)):
    """On-demand live run. Consequential actions are queued for human approval, never executed."""
    automation = get_owned(db, user, automation_id)
    if automation.status != "active":
        raise fail(409, "not_active")
    trigger = load(automation.trigger, {"mode": "on_demand"})
    if trigger.get("mode") != "on_demand":
        raise fail(409, "integration_required")
    if not (test_is_current(automation) and approval_is_current(automation)):
        raise fail(409, "not_approved")
    purge_expired(db, user_id=user.id)
    # Double click or replayed request: return the run already created instead of queuing twice.
    fingerprint = input_fingerprint(automation, payload.input_text)
    recent = (
        db.query(AutomationRun)
        .filter(
            AutomationRun.automation_id == automation.id,
            AutomationRun.kind == "live",
            AutomationRun.input_hash == fingerprint,
            AutomationRun.created_at >= now() - timedelta(seconds=DUPLICATE_RUN_WINDOW_SECONDS),
        )
        .order_by(AutomationRun.id.desc())
        .first()
    )
    if recent:
        return run_dict(recent, duplicate=True)
    run = _execute(db, user, automation, payload.input_text, "live", lang)
    output = load(run.output, {})
    for proposed in output.get("proposed_actions", []):
        db.add(PendingAction(
            automation_id=automation.id,
            run_id=run.id,
            user_id=user.id,
            action_type=proposed["type"],
            payload=json.dumps({"label": proposed.get("label"), **proposed.get("payload", {})}, ensure_ascii=False),
        ))
    audit(db, user, "automation.run", "automation", automation.id, f"run:{run.id}")
    db.commit()
    db.refresh(run)
    return run_dict(run)


@router.get("/automations/{automation_id}/runs")
def list_runs(automation_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    automation = get_owned(db, user, automation_id)
    purge_expired(db, user_id=user.id)
    runs = db.query(AutomationRun).filter(AutomationRun.automation_id == automation.id).order_by(AutomationRun.id.desc()).limit(20).all()
    return [run_dict(run) for run in runs]


@router.delete("/automations/{automation_id}")
def delete_automation(automation_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    automation = get_owned(db, user, automation_id)
    db.query(PendingAction).filter(PendingAction.automation_id == automation.id).delete()
    db.query(AutomationRun).filter(AutomationRun.automation_id == automation.id).delete()
    audit(db, user, "automation.deleted", "automation", automation.id, automation.template_id)
    db.delete(automation)
    db.commit()
    return {"message": "deleted"}


# --------------------------------------------------------------------------- approvals
ACTION_FILTERS = {
    "pending": (PendingAction.status == "pending",),
    "todo": (PendingAction.status == "approved", PendingAction.execution == "manual_required"),
    "done": (PendingAction.status == "approved", PendingAction.execution == "done_manually"),
    "approved": (PendingAction.status == "approved",),
    "rejected": (PendingAction.status == "rejected",),
}


def _actions_out(db: Session, user: User, actions: list[PendingAction]) -> list[dict[str, Any]]:
    names = {a.id: a.name for a in db.query(Automation.id, Automation.name).filter(Automation.user_id == user.id)}
    dossier_ids = {a.dossier_id for a in actions if a.dossier_id}
    dossiers = {}
    if dossier_ids:
        dossiers = {d.id: d for d in db.query(Dossier.id, Dossier.reference, Dossier.version).filter(Dossier.user_id == user.id, Dossier.id.in_(dossier_ids))}
    # done_by is always the owner today (no team accounts); never expose another account's address.
    out = []
    for action in actions:
        dossier = dossiers.get(action.dossier_id)
        out.append(action_dict(
            action,
            names.get(action.automation_id),
            dossier_version=dossier.version if dossier else None,
            dossier_reference=dossier.reference if dossier else None,
            done_by=user.email if action.done_by == user.id else None,
        ))
    return out


def _owned_action(db: Session, user: User, action_id: int) -> PendingAction:
    action = db.query(PendingAction).filter(PendingAction.id == action_id, PendingAction.user_id == user.id).first()
    if not action:
        raise fail(404, "not_found")
    return action


@router.get("/actions")
def list_actions(
    status: str = Query("pending"), dossier_id: int | None = None,
    db: Session = Depends(get_db), user: User = Depends(get_current_user),
):
    query = db.query(PendingAction).filter(PendingAction.user_id == user.id)
    if status != "all":
        if status not in ACTION_FILTERS:
            raise fail(400, "invalid_status")
        query = query.filter(*ACTION_FILTERS[status])
    if dossier_id is not None:
        query = query.filter(PendingAction.dossier_id == dossier_id)
    actions = query.order_by(PendingAction.id.desc()).limit(100).all()
    return _actions_out(db, user, actions)


class ActionEdit(BaseModel):
    to: str | None = Field(default=None, max_length=200)
    subject: str | None = Field(default=None, max_length=300)
    body: str | None = Field(default=None, max_length=10_000)


_ACTION_EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[A-Za-z]{2,}$")


@router.patch("/actions/{action_id}")
def edit_action(action_id: int, payload: ActionEdit, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    """Correct a draft before deciding. Decided actions are frozen (they are the record of the decision)."""
    action = _owned_action(db, user, action_id)
    if action.status != "pending":
        raise fail(409, "already_decided")
    content = load(action.payload, {})
    if payload.to is not None:
        to = payload.to.strip()
        if to and not _ACTION_EMAIL.match(to):
            raise fail(422, "invalid_field", field="to", reason="invalid_email")
        content["to"] = to or None
    for key in ("subject", "body"):
        value = getattr(payload, key)
        if value is not None:
            if not value.strip():
                raise fail(422, "invalid_field", field=key, reason="required")
            content[key] = value.strip()
    content["edited"] = True
    action.payload = json.dumps(content, ensure_ascii=False)
    audit(db, user, "action.edited", "action", action.id, action.action_type)
    db.commit()
    db.refresh(action)
    return _actions_out(db, user, [action])[0]


def _decide(db: Session, user: User, action_id: int, decision: str) -> dict[str, Any]:
    action = _owned_action(db, user, action_id)
    if action.status != "pending":
        raise fail(409, "already_decided")
    # Conditional update: two concurrent clicks cannot both decide the same action.
    # No integration can execute the action yet: approving it hands it back to the user.
    updated = (
        db.query(PendingAction)
        .filter(PendingAction.id == action.id, PendingAction.status == "pending")
        .update(
            {
                PendingAction.status: decision,
                PendingAction.decided_at: now(),
                PendingAction.execution: "manual_required" if decision == "approved" else "not_executed",
            },
            synchronize_session=False,
        )
    )
    if updated != 1:
        db.rollback()
        raise fail(409, "already_decided")
    audit(db, user, f"action.{decision}", "action", action.id, action.action_type)
    db.commit()
    db.refresh(action)
    return _actions_out(db, user, [action])[0]


@router.post("/actions/{action_id}/approve")
def approve_action(action_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    return _decide(db, user, action_id, "approved")


@router.post("/actions/{action_id}/reject")
def reject_action(action_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    return _decide(db, user, action_id, "rejected")


@router.post("/actions/{action_id}/complete")
def complete_action(action_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    """The user states they did the approved action themselves (e.g. sent the e-mail from their mailbox)."""
    action = _owned_action(db, user, action_id)
    if action.status != "approved":
        raise fail(409, "not_approved_action")
    if action.execution != "manual_required":
        raise fail(409, "already_done")
    updated = (
        db.query(PendingAction)
        .filter(PendingAction.id == action.id, PendingAction.status == "approved", PendingAction.execution == "manual_required")
        .update({PendingAction.execution: "done_manually", PendingAction.done_at: now(), PendingAction.done_by: user.id}, synchronize_session=False)
    )
    if updated != 1:
        db.rollback()
        raise fail(409, "already_done")
    audit(db, user, "action.done_manually", "action", action.id, action.action_type)
    db.commit()
    db.refresh(action)
    return _actions_out(db, user, [action])[0]


# --------------------------------------------------------------------------- history
@router.get("/retention")
def get_retention(user: User = Depends(get_current_user)):
    """Explicit retention policy, so users know how long runs and drafts are kept."""
    return retention_policy()


@router.get("/activity")
def activity(limit: int = Query(50, ge=1, le=200), db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    entries = db.query(AuditLog).filter(AuditLog.user_id == user.id).order_by(AuditLog.id.desc()).limit(limit).all()
    return [
        {"id": e.id, "action": e.action, "entity_type": e.entity_type, "entity_id": e.entity_id, "created_at": iso(e.created_at)}
        for e in entries
    ]
