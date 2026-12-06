from fastapi import FastAPI, Request, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import inspect, text
from .database import Base, engine
from . import models
from .routes import documents, auth, admin, mfa, automations
import os
import time

Base.metadata.create_all(bind=engine)
with engine.begin() as connection:
    # Lightweight migration for databases created before business sectors existed.
    user_columns = {column["name"] for column in inspect(connection).get_columns("users")}
    if "business_sector" not in user_columns:
        connection.execute(text("ALTER TABLE users ADD COLUMN business_sector VARCHAR"))
app = FastAPI(title="Copilote PME API")
ALLOWED_ORIGINS = [origin.strip() for origin in os.getenv("ALLOWED_ORIGINS", "http://localhost:3000").split(",") if origin.strip()]
app.add_middleware(
    CORSMiddleware,
    allow_origins=ALLOWED_ORIGINS,
    allow_credentials=True,
    allow_methods=["GET", "POST", "OPTIONS", "DELETE"],
    allow_headers=["Content-Type", "Authorization"],
)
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


def rate_limit(request: Request):
    if request.method == "OPTIONS" or request.url.path == "/":
        return
    ip = request.client.host if request.client else "unknown"
    now = time.time()
    window = 60
    limit = int(os.getenv("RATE_LIMIT_PER_MIN", "60"))
    key = f"{ip}:{request.url.path}"
    if key not in _rate:
        _rate[key] = []
    _rate[key] = [timestamp for timestamp in _rate[key] if now - timestamp < window]
    if len(_rate[key]) >= limit:
        raise HTTPException(status_code=429, detail="Too many requests")
    _rate[key].append(now)


@app.middleware("http")
async def security_middleware(request: Request, call_next):
    rate_limit(request)
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "no-referrer"
    response.headers["Content-Security-Policy"] = "default-src 'self'"
    return response


app.include_router(auth.router)
app.include_router(mfa.router)
app.include_router(documents.router)
app.include_router(admin.router)
app.include_router(automations.router)


@app.get("/")
def root():
    return {"status": "ok"}
