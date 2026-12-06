from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import inspect, text
from .database import Base, SessionLocal, engine
from . import models
from .retention import purge_expired
from .security import csrf_violation
from .routes import documents, auth, admin, mfa, automations, dossiers
import os
import time

Base.metadata.create_all(bind=engine)


PENDING_ACTION_NEW_COLUMNS = {"dossier_id": "INTEGER", "done_at": "TIMESTAMP", "done_by": "INTEGER"}


def _migrate_pending_actions(connection, inspector, existing: set[str]) -> None:
    """Dossier actions have no automation/run: relax NOT NULL and add the new columns, keeping every row."""
    not_null = {c["name"] for c in inspector.get_columns("pending_actions") if not c["nullable"]}
    needs_relax = bool({"automation_id", "run_id"} & not_null)
    if needs_relax and connection.dialect.name == "sqlite":
        # SQLite cannot drop a NOT NULL constraint: rebuild the table and copy all rows.
        for index in inspector.get_indexes("pending_actions"):
            connection.execute(text(f'DROP INDEX IF EXISTS "{index["name"]}"'))
        connection.execute(text("ALTER TABLE pending_actions RENAME TO pending_actions_old"))
        models.PendingAction.__table__.create(connection)
        shared = ", ".join(sorted(existing))
        connection.execute(text(f"INSERT INTO pending_actions ({shared}) SELECT {shared} FROM pending_actions_old"))
        connection.execute(text("DROP TABLE pending_actions_old"))
        return
    if needs_relax:
        connection.execute(text("ALTER TABLE pending_actions ALTER COLUMN automation_id DROP NOT NULL"))
        connection.execute(text("ALTER TABLE pending_actions ALTER COLUMN run_id DROP NOT NULL"))
    for name, sql_type in PENDING_ACTION_NEW_COLUMNS.items():
        if connection.dialect.name == "postgresql" and sql_type == "TIMESTAMP":
            sql_type = "TIMESTAMP WITH TIME ZONE"
        if name not in existing:
            connection.execute(text(f"ALTER TABLE pending_actions ADD COLUMN {name} {sql_type}"))


def run_light_migrations(bind=engine) -> None:
    """Add columns introduced after a database was created (no migration tool in this project)."""
    with bind.begin() as connection:
        inspector = inspect(connection)
        columns = {
            table: {c["name"] for c in inspector.get_columns(table)}
            for table in ("users", "automations", "automation_runs", "documents", "pending_actions")
        }
        if "analysis_status" not in columns["documents"]:
            connection.execute(text("ALTER TABLE documents ADD COLUMN analysis_status VARCHAR NOT NULL DEFAULT 'not_analyzed'"))
        _migrate_pending_actions(connection, inspector, columns["pending_actions"])
        if inspector.has_table("dossiers"):
            # Statuses renamed when dossiers became export order follow-ups (open/in_preparation -> to_complete).
            connection.execute(text("UPDATE dossiers SET status = 'to_complete' WHERE status IN ('open', 'in_preparation')"))
        if "business_sector" not in columns["users"]:
            connection.execute(text("ALTER TABLE users ADD COLUMN business_sector VARCHAR"))
        if "mfa_last_step" not in columns["users"]:
            connection.execute(text("ALTER TABLE users ADD COLUMN mfa_last_step INTEGER"))
        if "input_hash" not in columns["automation_runs"]:
            connection.execute(text("ALTER TABLE automation_runs ADD COLUMN input_hash VARCHAR"))
        if "approved_version" not in columns["automations"]:
            connection.execute(text("ALTER TABLE automations ADD COLUMN approved_version INTEGER"))
            # Keep existing approvals only when they match the configuration that was tested.
            connection.execute(text(
                "UPDATE automations SET approved_version = config_version "
                "WHERE approved_at IS NOT NULL AND tested_version = config_version "
                "AND status IN ('approved', 'active', 'paused')"
            ))


run_light_migrations()
app = FastAPI(title="Copilote PME API")
ALLOWED_ORIGINS = [origin.strip() for origin in os.getenv("ALLOWED_ORIGINS", "http://localhost:3000").split(",") if origin.strip()]
_rate = {}


def validate_security_configuration():
    """Fail closed outside local/test environments when JWT secrets are unsafe."""
    environment = os.getenv("ENV", "dev").strip().lower()
    if environment in {"dev", "development", "test", "local"}:
        return

    placeholders = {"change_me", "change_me_refresh", "secret", "changeme", ""}
    for variable in ("JWT_SECRET", "JWT_REFRESH_SECRET"):
        value = os.getenv(variable, "").strip()
        if value.lower() in placeholders or len(value) < 32:
            raise RuntimeError(
                f"{variable} must be configured with a unique secret of at least 32 characters outside development."
            )
    if os.getenv("JWT_SECRET", "").strip() == os.getenv("JWT_REFRESH_SECRET", "").strip():
        raise RuntimeError("JWT_SECRET and JWT_REFRESH_SECRET must be different outside development.")


@app.on_event("startup")
def enforce_security_configuration():
    validate_security_configuration()


@app.on_event("startup")
def apply_retention_policy():
    db = SessionLocal()
    try:
        purge_expired(db)
    finally:
        db.close()


def rate_limited(request: Request) -> bool:
    """In-memory, per-process limiter (see README: use a shared store for several workers)."""
    if request.method == "OPTIONS" or request.url.path == "/":
        return False
    ip = request.client.host if request.client else "unknown"
    now = time.time()
    window = 60
    limit = int(os.getenv("RATE_LIMIT_PER_MIN", "60"))
    key = f"{ip}:{request.url.path}"
    if key not in _rate:
        _rate[key] = []
    _rate[key] = [timestamp for timestamp in _rate[key] if now - timestamp < window]
    if len(_rate[key]) >= limit:
        return True
    _rate[key].append(now)
    return False


@app.middleware("http")
async def security_middleware(request: Request, call_next):
    # An HTTPException raised inside a middleware is not handled by FastAPI and became a 500.
    if rate_limited(request):
        response = JSONResponse(status_code=429, content={"detail": "Too many requests"})
    elif csrf_violation(request.method, request.headers, f"{request.url.scheme}://{request.url.netloc}", ALLOWED_ORIGINS):
        response = JSONResponse(status_code=403, content={"detail": {"code": "csrf_origin_rejected"}})
    else:
        response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "no-referrer"
    response.headers["Content-Security-Policy"] = "default-src 'self'"
    return response


# Added last so it is the outermost middleware: 403/429 answers keep their CORS headers.
app.add_middleware(
    CORSMiddleware,
    allow_origins=ALLOWED_ORIGINS,
    allow_credentials=True,
    allow_methods=["GET", "POST", "OPTIONS", "DELETE"],
    allow_headers=["Content-Type", "Authorization"],
)

app.include_router(auth.router)
app.include_router(mfa.router)
app.include_router(documents.router)
app.include_router(admin.router)
app.include_router(automations.router)
app.include_router(dossiers.router)


@app.get("/")
def root():
    return {"status": "ok"}
