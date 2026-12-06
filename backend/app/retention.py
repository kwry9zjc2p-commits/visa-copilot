"""Retention policy for automation history.

``RETENTION_DAYS`` (default 365, minimum 1) defines how long test and live runs (masked input
excerpt + output: extracted values and drafts) and *decided* pending actions are kept.

What the purge does:
- deletes runs older than the retention period, except runs that still have an undecided
  (``pending``) action, so nothing waiting for the user's decision disappears silently;
- deletes *closed* actions decided before the cutoff: rejected ones and approved ones the user
  marked as done manually. Approved actions still waiting to be done by the user are kept;
- deletes expired revoked-token entries, expired MFA login challenges and expired rate-limit counters.

What it does not touch: user accounts, automations and their configuration, uploaded documents
(deleted only by the user), order/shipment dossiers with their checklist and document links
(business records, deleted only by the user) and the audit log (which never contains processed text).

The purge runs at application start, before each new run of a user (scoped to that user), when
a user lists runs, via ``POST /api/admin/retention/purge`` and via ``python -m app.retention``.
No background scheduler is involved.
"""

from __future__ import annotations

import os
from datetime import datetime, timedelta, timezone

from sqlalchemy import or_
from sqlalchemy.orm import Session

DEFAULT_RETENTION_DAYS = 365


def retention_days() -> int:
    try:
        value = int(os.getenv("RETENTION_DAYS", str(DEFAULT_RETENTION_DAYS)))
    except ValueError:
        return DEFAULT_RETENTION_DAYS
    return max(1, value)


# Backward-compatible module constant.
RETENTION_DAYS = retention_days()


def _utc(value: datetime) -> datetime:
    return value if value.tzinfo else value.replace(tzinfo=timezone.utc)


def cutoff(now: datetime | None = None) -> datetime:
    return (now or datetime.now(timezone.utc)) - timedelta(days=retention_days())


def should_delete(created_at: datetime, now: datetime) -> bool:
    return _utc(created_at) < cutoff(_utc(now))


def policy() -> dict:
    return {
        "retention_days": retention_days(),
        "applies_to": ["automation_runs", "closed_actions"],
        "kept": ["runs_with_open_actions", "approved_actions_to_do", "automations", "documents", "dossiers", "audit_log"],
        "stored_per_run": ["masked_input_excerpt", "output"],
    }


def purge_expired(db: Session, now: datetime | None = None, user_id: int | None = None) -> dict[str, int]:
    from .models import AuditLog, AuthChallenge, AutomationRun, PendingAction
    from .token_store import purge_expired as purge_tokens

    now = now or datetime.now(timezone.utc)
    limit = cutoff(now)

    closed = or_(PendingAction.status == "rejected", PendingAction.execution == "done_manually")
    actions = db.query(PendingAction).filter(closed, PendingAction.decided_at < limit)
    if user_id is not None:
        actions = actions.filter(PendingAction.user_id == user_id)
    deleted_actions = actions.delete(synchronize_session=False)

    # NOT IN with a NULL in the subquery matches nothing: dossier actions have no run.
    still_referenced = db.query(PendingAction.run_id).filter(PendingAction.run_id.is_not(None))
    runs = db.query(AutomationRun).filter(AutomationRun.created_at < limit, ~AutomationRun.id.in_(still_referenced))
    if user_id is not None:
        runs = runs.filter(AutomationRun.user_id == user_id)
    deleted_runs = runs.delete(synchronize_session=False)

    if user_id is not None and (deleted_runs or deleted_actions):
        db.add(AuditLog(user_id=user_id, action="retention.purged", entity_type="user", entity_id=str(user_id),
                        details=f"runs:{deleted_runs},actions:{deleted_actions},days:{retention_days()}"))
    db.commit()

    deleted_challenges = 0
    if user_id is None:
        deleted_challenges = db.query(AuthChallenge).filter(AuthChallenge.expires_at < now).delete(synchronize_session=False)
        db.commit()
        purge_tokens(db, now)
        from .rate_limit import purge_expired as purge_rate_limits
        purge_rate_limits(db, now)
    return {"runs": deleted_runs, "actions": deleted_actions, "challenges": deleted_challenges}


if __name__ == "__main__":  # pragma: no cover - manual maintenance entry point
    from .database import Base, SessionLocal, engine
    from . import models  # noqa: F401

    Base.metadata.create_all(bind=engine)
    session = SessionLocal()
    try:
        print(purge_expired(session))
    finally:
        session.close()
