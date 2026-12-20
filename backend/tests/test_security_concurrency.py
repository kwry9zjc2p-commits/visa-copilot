"""SQLite file-backed concurrency regressions for security-critical atomic updates."""
import os

os.environ.setdefault("JWT_SECRET", "test_secret")
os.environ.setdefault("JWT_REFRESH_SECRET", "test_refresh_secret")

from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from threading import Barrier

from cryptography.fernet import Fernet
from sqlalchemy import create_engine, func
from sqlalchemy.orm import Session, sessionmaker

from app.models import Document, RateLimitBucket, RevokedToken, User
from app.rate_limit import Limit, consume as consume_rate_limit
from app.routes.documents import _lock_user_quota
from app.security import advance_totp_step, decrypt_secret, migrate_legacy_mfa_secrets
from app.token_store import consume as consume_refresh_token


def _sqlite_sessions(tmp_path, tables):
    engine = create_engine(
        f"sqlite:///{tmp_path / 'concurrent.db'}",
        connect_args={"check_same_thread": False, "timeout": 30},
    )
    for table in tables:
        table.create(bind=engine)
    return engine, sessionmaker(bind=engine, expire_on_commit=False)


def _race(session_factory, operation, workers=12):
    barrier = Barrier(workers)

    def call():
        with session_factory() as db:
            barrier.wait(timeout=10)
            return operation(db)

    with ThreadPoolExecutor(max_workers=workers) as pool:
        return list(pool.map(lambda _: call(), range(workers)))


def test_refresh_jti_can_be_consumed_only_once_concurrently(tmp_path):
    engine, sessions = _sqlite_sessions(tmp_path, [RevokedToken.__table__])
    expires = datetime.now(timezone.utc) + timedelta(minutes=5)
    results = _race(sessions, lambda db: consume_refresh_token(db, "shared-jti", expires))
    with sessions() as db:
        assert sum(results) == 1
        assert db.query(RevokedToken).filter_by(jti="shared-jti").count() == 1
    engine.dispose()


def test_rate_limit_admission_and_increment_are_atomic(tmp_path):
    engine, sessions = _sqlite_sessions(tmp_path, [RateLimitBucket.__table__])
    limit = Limit("parallel-test", max_hits=4, window_seconds=60)
    results = _race(sessions, lambda db: consume_rate_limit(db, limit, "account@example.test"))
    with sessions() as db:
        bucket = db.query(RateLimitBucket).one()
        assert sum(results) == 4
        assert bucket.hits == 4
    engine.dispose()


def test_totp_step_compare_and_set_accepts_only_one_parallel_writer(tmp_path):
    engine, sessions = _sqlite_sessions(tmp_path, [User.__table__])
    with sessions() as db:
        user = User(email="totp@example.test", hashed_password="unused", mfa_last_step=None)
        db.add(user)
        db.commit()
        user_id = user.id

    def advance(db):
        accepted = advance_totp_step(db, user_id, 123456)
        db.commit() if accepted else db.rollback()
        return accepted

    results = _race(sessions, advance)
    with sessions() as db:
        assert sum(results) == 1
        assert db.get(User, user_id).mfa_last_step == 123456
    engine.dispose()


def test_concurrent_uploads_cannot_both_pass_a_one_document_quota(tmp_path, monkeypatch):
    engine, sessions = _sqlite_sessions(tmp_path, [User.__table__, Document.__table__])
    with sessions() as db:
        user = User(email="upload@example.test", hashed_password="unused")
        db.add(user)
        db.commit()
        user_id = user.id

    def attempt(db):
        _lock_user_quota(db, user_id)
        count = db.query(func.count(Document.id)).filter(Document.user_id == user_id).scalar()
        if count >= 1:
            db.rollback()
            return False
        db.add(Document(
            id=f"doc-{datetime.now(timezone.utc).timestamp()}-{id(db)}",
            user_id=user_id,
            filename="test.pdf",
            mime_type="application/pdf",
            size=100,
            storage_path="unused",
        ))
        db.commit()
        return True

    results = _race(sessions, attempt, workers=2)
    with sessions() as db:
        assert sum(results) == 1
        assert db.query(Document).filter(Document.user_id == user_id).count() == 1
    engine.dispose()


def test_legacy_mfa_secrets_are_encrypted_idempotently(tmp_path, monkeypatch):
    engine, sessions = _sqlite_sessions(tmp_path, [User.__table__])
    key = Fernet.generate_key().decode()
    monkeypatch.setenv("MFA_ENCRYPTION_KEY", key)
    with sessions() as db:
        user = User(email="legacy-mfa@example.test", hashed_password="unused", mfa_secret="JBSWY3DPEHPK3PXP")
        db.add(user)
        db.commit()
        user_id = user.id
        assert migrate_legacy_mfa_secrets(db) == 1
        stored = db.get(User, user_id).mfa_secret
        assert stored.startswith("fernet:")
        assert decrypt_secret(stored) == "JBSWY3DPEHPK3PXP"
        assert migrate_legacy_mfa_secrets(db) == 0
        assert db.get(User, user_id).mfa_secret == stored
    engine.dispose()
