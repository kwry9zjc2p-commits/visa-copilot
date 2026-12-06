"""Persistent token revocation list.

Revocations are stored in the application database (``revoked_tokens``) by JWT identifier
(``jti``), so they are shared by every worker process and survive a restart. Entries are
removed once the token would have expired anyway (see ``purge_expired``).
"""

from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from .models import RevokedToken


def _utc(value: datetime) -> datetime:
    return value if value.tzinfo else value.replace(tzinfo=timezone.utc)


def revoke(db: Session, jti: str | None, expires_at: datetime) -> None:
    if not jti:
        return
    if db.get(RevokedToken, jti) is not None:
        return
    db.add(RevokedToken(jti=jti, expires_at=_utc(expires_at)))
    try:
        db.commit()
    except IntegrityError:  # revoked concurrently by another request
        db.rollback()


def is_revoked(db: Session, jti: str | None) -> bool:
    if not jti:
        return True  # tokens without identifier cannot be revoked, so they are refused
    return db.get(RevokedToken, jti) is not None


def purge_expired(db: Session, now: datetime | None = None) -> int:
    now = now or datetime.now(timezone.utc)
    count = db.query(RevokedToken).filter(RevokedToken.expires_at < now).delete(synchronize_session=False)
    db.commit()
    return count
