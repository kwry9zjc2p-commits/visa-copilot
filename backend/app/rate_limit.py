"""Rate limiting for sensitive endpoints, plus a bounded per-process limiter for the whole API.

Sensitive operation attempts (login, MFA, registration, uploads) are admitted and counted
atomically in the application database (``rate_limit_buckets``): every worker process using the
same database shares them and they survive a restart, without requiring Redis. Login and MFA
attempts are reserved before credential/code verification. Keys are stored as SHA-256 digests, so
e-mail addresses and IP addresses are not kept in clear in this table. Buckets are fixed windows;
expired rows are removed by the retention purge.

The general limiter (``RATE_LIMIT_PER_MIN``) stays in memory and is per process: it only smooths
bursts. Its memory use is bounded (identifiers in paths are grouped, stale keys are pruned).
"""

from __future__ import annotations

import hashlib
import os
import re
import time
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

from fastapi import HTTPException
from sqlalchemy import case
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from .models import RateLimitBucket


@dataclass(frozen=True)
class Limit:
    name: str
    max_hits: int
    window_seconds: int


def _env_int(name: str, default: int) -> int:
    try:
        return max(1, int(os.getenv(name, str(default))))
    except ValueError:
        return default


# Failed password attempts for one account (any IP) and from one IP (any account).
def login_account_limit() -> Limit:
    return Limit("login_account", _env_int("LOGIN_MAX_FAILURES_PER_ACCOUNT", 10), 15 * 60)


def login_ip_limit() -> Limit:
    return Limit("login_ip", _env_int("LOGIN_MAX_FAILURES_PER_IP", 50), 15 * 60)


# Wrong TOTP codes for one account, across every challenge and the MFA settings endpoints.
def mfa_account_limit() -> Limit:
    return Limit("mfa_account", _env_int("MFA_MAX_FAILURES_PER_ACCOUNT", 10), 15 * 60)


def register_ip_limit() -> Limit:
    return Limit("register_ip", _env_int("REGISTER_MAX_PER_IP_PER_HOUR", 20), 60 * 60)


def upload_user_limit() -> Limit:
    return Limit("upload_user", _env_int("UPLOAD_MAX_PER_USER_PER_HOUR", 120), 60 * 60)


TOO_MANY = "Trop de tentatives. Réessayez plus tard."


def _digest(limit: Limit, subject: str) -> str:
    return hashlib.sha256(f"{limit.name}:{subject.strip().lower()}".encode()).hexdigest()


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _utc(value: datetime) -> datetime:
    return value if value.tzinfo else value.replace(tzinfo=timezone.utc)


def _current(db: Session, key: str, now: datetime) -> RateLimitBucket | None:
    bucket = db.get(RateLimitBucket, key)
    if bucket is not None and _utc(bucket.expires_at) <= now:
        db.delete(bucket)
        db.commit()
        return None
    return bucket


def is_blocked(db: Session, limit: Limit, subject: str) -> bool:
    bucket = _current(db, _digest(limit, subject), _now())
    return bucket is not None and bucket.hits >= limit.max_hits


def consume(db: Session, limit: Limit, subject: str, now: datetime | None = None) -> bool:
    """Atomically admit and count one attempt, enforcing the threshold across workers."""
    key = _digest(limit, subject)
    now = now or _now()
    expires = now + timedelta(seconds=limit.window_seconds)
    dialect = db.get_bind().dialect.name
    if dialect == "sqlite":
        from sqlalchemy.dialects.sqlite import insert
    elif dialect == "postgresql":
        from sqlalchemy.dialects.postgresql import insert
    else:
        raise RuntimeError(f"Atomic rate limiting is unsupported for database dialect {dialect!r}")

    inserted = db.execute(
        insert(RateLimitBucket)
        .values(key=key, hits=1, expires_at=expires)
        .on_conflict_do_nothing(index_elements=[RateLimitBucket.key])
    ).rowcount == 1
    if inserted:
        db.commit()
        return True

    expired = RateLimitBucket.expires_at <= now
    updated = (
        db.query(RateLimitBucket)
        .filter(
            RateLimitBucket.key == key,
            (expired) | (RateLimitBucket.hits < limit.max_hits),
        )
        .update(
            {
                RateLimitBucket.hits: case((expired, 1), else_=RateLimitBucket.hits + 1),
                RateLimitBucket.expires_at: case((expired, expires), else_=RateLimitBucket.expires_at),
            },
            synchronize_session=False,
        )
    )
    db.commit()
    return updated == 1


def record(db: Session, limit: Limit, subject: str) -> int:
    """Count one hit in the current window and return the new total."""
    key, now = _digest(limit, subject), _now()
    bucket = _current(db, key, now)
    if bucket is None:
        db.add(RateLimitBucket(key=key, hits=1, expires_at=now + timedelta(seconds=limit.window_seconds)))
        try:
            db.commit()
            return 1
        except IntegrityError:  # created concurrently by another request
            db.rollback()
    # Atomic increment, safe with several workers.
    db.query(RateLimitBucket).filter(RateLimitBucket.key == key).update(
        {RateLimitBucket.hits: RateLimitBucket.hits + 1}, synchronize_session=False
    )
    db.commit()
    bucket = db.get(RateLimitBucket, key)
    db.refresh(bucket)
    return bucket.hits


def reset(db: Session, limit: Limit, subject: str, *, commit: bool = True) -> None:
    db.query(RateLimitBucket).filter(RateLimitBucket.key == _digest(limit, subject)).delete(synchronize_session=False)
    if commit:
        db.commit()


def enforce(db: Session, limit: Limit, subject: str) -> None:
    """Count every attempted operation atomically; refuse it when the window is full."""
    if not consume(db, limit, subject):
        raise HTTPException(429, TOO_MANY)


def purge_expired(db: Session, now: datetime | None = None) -> int:
    count = db.query(RateLimitBucket).filter(RateLimitBucket.expires_at < (now or _now())).delete(synchronize_session=False)
    db.commit()
    return count


# ----------------------------------------------------------------------------- general limiter
_rate: dict[str, list[float]] = {}
MAX_TRACKED_KEYS = 10_000
_ID_SEGMENT = re.compile(r"/(?:\d+|[0-9a-f]{16,}|[0-9a-f-]{32,36})(?=/|$)", re.IGNORECASE)


def route_key(path: str) -> str:
    """Group /api/dossiers/1, /api/dossiers/2... under one key so ids cannot grow the table."""
    return _ID_SEGMENT.sub("/:id", path)


def _prune(now: float, window: int) -> None:
    for key in [k for k, hits in _rate.items() if not hits or now - hits[-1] >= window]:
        del _rate[key]
    if len(_rate) >= MAX_TRACKED_KEYS:  # still full: drop the least recently used keys
        for key in sorted(_rate, key=lambda k: _rate[k][-1])[: len(_rate) - MAX_TRACKED_KEYS // 2]:
            del _rate[key]


def general_rate_limited(ip: str, path: str, now: float | None = None) -> bool:
    now = time.time() if now is None else now
    window = 60
    limit = _env_int("RATE_LIMIT_PER_MIN", 60)
    key = f"{ip}:{route_key(path)}"
    if key not in _rate and len(_rate) >= MAX_TRACKED_KEYS:
        _prune(now, window)
    hits = [t for t in _rate.get(key, []) if now - t < window]
    if len(hits) >= limit:
        _rate[key] = hits
        return True
    hits.append(now)
    _rate[key] = hits
    return False
