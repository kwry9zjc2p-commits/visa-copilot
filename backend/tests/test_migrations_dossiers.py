"""Upgrading a database created by the previous version (commit 50aa521) keeps every row."""

import os
from pathlib import Path

os.environ.setdefault("JWT_SECRET", "test_secret")
os.environ.setdefault("JWT_REFRESH_SECRET", "test_refresh_secret")

from sqlalchemy import create_engine, inspect, text

from app.database import Base
from app.main import run_light_migrations

OLD_SCHEMA = (Path(__file__).parent / "fixtures" / "schema_50aa521.sql").read_text()


def old_database(tmp_path):
    engine = create_engine(f"sqlite:///{tmp_path / 'old.db'}")
    with engine.begin() as connection:
        for statement in OLD_SCHEMA.split(";"):
            if statement.strip():
                connection.execute(text(statement))
        connection.execute(text("INSERT INTO users (id, email, hashed_password) VALUES (1, 'legacy@example.com', 'x')"))
        connection.execute(text("INSERT INTO automations (id, user_id, template_id, name, description, status, config_version) VALUES (1, 1, 'quote_reply', 'Devis', 'd', 'active', 1)"))
        connection.execute(text("INSERT INTO automation_runs (id, automation_id, user_id, kind, status, config_version, input_excerpt, output) VALUES (1, 1, 1, 'live', 'completed', 1, 'x', '{}')"))
        connection.execute(text("INSERT INTO pending_actions (id, automation_id, run_id, user_id, action_type, payload, status, execution) VALUES (1, 1, 1, 1, 'send_email', '{}', 'approved', 'manual_required')"))
        connection.execute(text("INSERT INTO documents (id, user_id, filename, mime_type, size, storage_path) VALUES ('d1', 1, 'facture.pdf', 'application/pdf', 10, '/tmp/x')"))
    return engine


def test_upgrade_from_previous_schema_keeps_rows_and_is_idempotent(tmp_path):
    engine = old_database(tmp_path)
    Base.metadata.create_all(bind=engine)  # what the app does at start: new tables only
    run_light_migrations(engine)
    run_light_migrations(engine)  # second start: nothing to do, no error
    inspector = inspect(engine)
    assert {"dossiers", "dossier_documents", "checklist_items"} <= set(inspector.get_table_names())
    columns = {c["name"]: c for c in inspector.get_columns("pending_actions")}
    assert {"dossier_id", "done_at", "done_by"} <= set(columns)
    assert columns["automation_id"]["nullable"] and columns["run_id"]["nullable"]
    assert "analysis_status" in {c["name"] for c in inspector.get_columns("documents")}
    with engine.begin() as connection:
        assert connection.execute(text("SELECT id, status, execution, run_id FROM pending_actions")).fetchall() == [(1, "approved", "manual_required", 1)]
        assert connection.execute(text("SELECT analysis_status FROM documents")).scalar() == "not_analyzed"
        # A dossier action (no automation, no run) can now be stored.
        connection.execute(text("INSERT INTO pending_actions (user_id, action_type, payload, status, execution) VALUES (1, 'send_email', '{}', 'pending', 'not_executed')"))
    assert "pending_actions_old" not in inspect(engine).get_table_names()


def test_fresh_database_needs_no_migration(tmp_path):
    engine = create_engine(f"sqlite:///{tmp_path / 'new.db'}")
    Base.metadata.create_all(bind=engine)
    run_light_migrations(engine)
    assert {"dossiers", "pending_actions"} <= set(inspect(engine).get_table_names())
