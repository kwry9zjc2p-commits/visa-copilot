from contextlib import asynccontextmanager
from urllib.parse import urlsplit

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import inspect, text
from .database import Base, SessionLocal, engine
from . import models
from .retention import purge_expired
from .rate_limit import _rate, general_rate_limited  # noqa: F401  (_rate: reset by the tests)
from .routes.auth import LOCAL_ENVIRONMENTS, environment
from .security import csrf_violation, migrate_legacy_mfa_secrets
from .routes import documents, auth, admin, mfa, automations, dossiers
import os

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
        if "token_version" not in columns["users"]:
            connection.execute(text("ALTER TABLE users ADD COLUMN token_version INTEGER NOT NULL DEFAULT 0"))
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
ALLOWED_ORIGINS = [origin.strip().rstrip("/") for origin in os.getenv("ALLOWED_ORIGINS", "http://localhost:3000").split(",") if origin.strip()]
PLACEHOLDER_SECRETS = {"change_me", "change_me_refresh", "secret", "changeme", ""}
# Request bodies: uploads are limited to 10 MB of file content (+ multipart overhead), the rest to 1 MB.
MAX_UPLOAD_BODY_BYTES = 10 * 1024 * 1024 + 64 * 1024
MAX_BODY_BYTES = int(os.getenv("MAX_BODY_BYTES", str(1024 * 1024)))
UPLOAD_PATH = "/api/documents/upload"


def validate_security_configuration():
    """Fail closed outside local/test environments: weak secrets or permissive settings stop startup.

    ``ENV`` defaults to production, so forgetting to set it cannot silently enable development mode.
    """
    if environment() in LOCAL_ENVIRONMENTS:
        return

    for variable in ("JWT_SECRET", "JWT_REFRESH_SECRET"):
        value = os.getenv(variable, "").strip()
        if value.lower() in PLACEHOLDER_SECRETS or len(value) < 32:
            raise RuntimeError(
                f"{variable} must be configured with a unique secret of at least 32 characters outside development."
            )
    if os.getenv("JWT_SECRET", "").strip() == os.getenv("JWT_REFRESH_SECRET", "").strip():
        raise RuntimeError("JWT_SECRET and JWT_REFRESH_SECRET must be different outside development.")
    if os.getenv("JWT_ALG", "HS256") not in {"HS256", "HS384", "HS512"}:
        raise RuntimeError("JWT_ALG must be HS256, HS384 or HS512.")

    origins = [o.strip() for o in os.getenv("ALLOWED_ORIGINS", "").split(",") if o.strip()]
    if not origins:
        raise RuntimeError("ALLOWED_ORIGINS must list the frontend origin(s) outside development.")
    for origin in origins:
        parts = urlsplit(origin)
        if "*" in origin or parts.scheme != "https" or not parts.netloc or parts.path not in {"", "/"}:
            raise RuntimeError(f"ALLOWED_ORIGINS entries must be exact https origins outside development: {origin!r}")

    key = os.getenv("MFA_ENCRYPTION_KEY", "").strip()
    if not key:
        raise RuntimeError("MFA_ENCRYPTION_KEY is required outside development (TOTP secrets are encrypted at rest).")
    try:
        from cryptography.fernet import Fernet

        Fernet(key.encode())
    except Exception as exc:
        raise RuntimeError("MFA_ENCRYPTION_KEY is not a valid Fernet key.") from exc


@asynccontextmanager
async def lifespan(_app: FastAPI):
    validate_security_configuration()
    db = SessionLocal()
    try:
        migrate_legacy_mfa_secrets(db)
        purge_expired(db)
    finally:
        db.close()
    yield


app = FastAPI(title="Copilote PME API", lifespan=lifespan)


def rate_limited(request: Request) -> bool:
    """In-memory, per-process limiter for every route (sensitive routes also have shared DB limits)."""
    if request.method == "OPTIONS" or request.url.path == "/":
        return False
    ip = request.client.host if request.client else "unknown"
    return general_rate_limited(ip, request.url.path)


def _security_headers(response, path: str) -> None:
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "no-referrer"
    response.headers["Content-Security-Policy"] = "default-src 'none'; frame-ancestors 'none'"
    response.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
    response.headers["Cross-Origin-Opener-Policy"] = "same-origin"
    if path.startswith("/api/"):
        # Personal data: never stored by browsers or shared caches.
        response.headers["Cache-Control"] = "no-store"
    if environment() not in LOCAL_ENVIRONMENTS:
        response.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"


@app.middleware("http")
async def security_middleware(request: Request, call_next):
    # An HTTPException raised inside a middleware is not handled by FastAPI and became a 500.
    if rate_limited(request):
        response = JSONResponse(status_code=429, content={"detail": "Too many requests"})
    elif csrf_violation(request.method, request.headers, f"{request.url.scheme}://{request.url.netloc}", ALLOWED_ORIGINS):
        response = JSONResponse(status_code=403, content={"detail": {"code": "csrf_origin_rejected"}})
    else:
        response = await call_next(request)
    _security_headers(response, request.url.path)
    return response


class BodySizeLimitMiddleware:
    """Refuse request bodies above the limit with 413, using Content-Length and the streamed size.

    Without it, a multipart upload is fully spooled to disk (and a JSON body read in memory)
    before the route can check its size.
    """

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        limit = MAX_UPLOAD_BODY_BYTES if scope.get("path") == UPLOAD_PATH else MAX_BODY_BYTES
        headers = dict(scope.get("headers") or [])
        declared = headers.get(b"content-length")
        if declared is not None:
            try:
                too_big = int(declared) > limit or int(declared) < 0
            except ValueError:
                too_big = True
            if too_big:
                return await self._reject(scope, receive, send)
        received = 0
        exceeded = False
        replaced = False

        async def limited_receive():
            nonlocal received, exceeded
            message = await receive()
            if message["type"] == "http.request":
                received += len(message.get("body", b""))
                if received > limit:
                    exceeded = True
                    # Frameworks may turn this error into a 400; the response is replaced below.
                    raise _BodyTooLarge()
            return message

        async def guarded_send(message):
            nonlocal replaced
            if exceeded:
                if not replaced and message["type"] == "http.response.start":
                    replaced = True
                    await self._reject(scope, receive, send)
                return
            await send(message)

        try:
            await self.app(scope, limited_receive, guarded_send)
        except _BodyTooLarge:
            if not replaced:
                await self._reject(scope, receive, send)

    @staticmethod
    async def _reject(scope, receive, send):
        response = JSONResponse(status_code=413, content={"detail": "Requête trop volumineuse"})
        await response(scope, receive, send)


class _BodyTooLarge(Exception):
    pass


app.add_middleware(BodySizeLimitMiddleware)
# Added last so it is the outermost middleware: 403/413/429 answers keep their CORS headers.
app.add_middleware(
    CORSMiddleware,
    allow_origins=ALLOWED_ORIGINS,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PATCH", "DELETE", "OPTIONS"],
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
