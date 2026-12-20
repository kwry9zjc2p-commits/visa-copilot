"""Security helpers: TOTP verification with replay protection, optional encryption of TOTP
secrets at rest, and origin checks against cross-site request forgery (CSRF)."""

from __future__ import annotations

import os
import time
from urllib.parse import urlsplit

import pyotp

# ----------------------------------------------------------------------------- TOTP
TOTP_WINDOW = 1  # accept the previous, current and next 30-second step (clock drift)


def verify_totp(secret: str, code: str, last_step: int | None, now: float | None = None) -> int | None:
    """Return the matched time step, or None. A step already used (<= last_step) is refused."""
    code = (code or "").strip()
    if not (code.isdigit() and len(code) == 6):
        return None
    totp = pyotp.TOTP(secret)
    now = time.time() if now is None else now
    current = int(now // totp.interval)
    for offset in range(-TOTP_WINDOW, TOTP_WINDOW + 1):
        step = current + offset
        if pyotp.utils.strings_equal(totp.generate_otp(step), code):
            if last_step is not None and step <= last_step:
                return None
            return step
    return None


def advance_totp_step(db, user_id: int, step: int) -> bool:
    """Persist a TOTP step only if it is newer than the stored step, in one SQL statement."""
    from .models import User

    changed = (
        db.query(User)
        .filter(
            User.id == user_id,
            (User.mfa_last_step.is_(None)) | (User.mfa_last_step < step),
        )
        .update({User.mfa_last_step: step}, synchronize_session=False)
    )
    return changed == 1


# ----------------------------------------------------------------------------- secret at rest
_PREFIX = "fernet:"


def _fernet():
    key = os.getenv("MFA_ENCRYPTION_KEY", "").strip()
    if not key:
        return None
    from cryptography.fernet import Fernet

    return Fernet(key.encode())


def encrypt_secret(secret: str) -> str:
    """Encrypt a TOTP secret when MFA_ENCRYPTION_KEY is configured; otherwise store it as is."""
    fernet = _fernet()
    if fernet is None:
        return secret
    return _PREFIX + fernet.encrypt(secret.encode()).decode()


def decrypt_secret(stored: str | None) -> str | None:
    if not stored or not stored.startswith(_PREFIX):
        return stored  # legacy plaintext value
    fernet = _fernet()
    if fernet is None:
        raise RuntimeError("MFA_ENCRYPTION_KEY is required to read encrypted MFA secrets")
    return fernet.decrypt(stored[len(_PREFIX):].encode()).decode()


def migrate_legacy_mfa_secrets(db, batch_size: int = 500) -> int:
    """Encrypt historical plaintext MFA secrets in-place; safe to rerun at startup."""
    fernet = _fernet()
    if fernet is None:
        return 0  # local development may intentionally run without at-rest encryption

    from .models import User

    migrated = 0
    while True:
        rows = (
            db.query(User.id, User.mfa_secret)
            .filter(User.mfa_secret.is_not(None), ~User.mfa_secret.startswith(_PREFIX))
            .order_by(User.id)
            .limit(batch_size)
            .all()
        )
        if not rows:
            break
        for user_id, secret in rows:
            encrypted = _PREFIX + fernet.encrypt(secret.encode()).decode()
            migrated += (
                db.query(User)
                .filter(User.id == user_id, User.mfa_secret == secret)
                .update({User.mfa_secret: encrypted}, synchronize_session=False)
            )
        db.commit()
        db.expire_all()
    return migrated


# ----------------------------------------------------------------------------- CSRF
UNSAFE_METHODS = {"POST", "PUT", "PATCH", "DELETE"}


def _origin_of(url: str | None) -> str | None:
    if not url:
        return None
    try:
        parts = urlsplit(url)
    except ValueError:
        return None
    if parts.scheme not in {"http", "https"} or not parts.hostname or parts.username or parts.password:
        return None
    return f"{parts.scheme}://{parts.netloc}".lower()


def csrf_violation(method: str, headers, own_origin: str, allowed_origins: list[str]) -> bool:
    """Fail closed when a state-changing request has no verifiable allowed origin."""
    if method.upper() not in UNSAFE_METHODS:
        return False
    allowed = {o.lower().rstrip("/") for o in allowed_origins} | {own_origin.lower()}
    origin = headers.get("origin")
    if origin is not None:
        return origin.strip().lower().rstrip("/") not in allowed
    referer = _origin_of(headers.get("referer"))
    return referer not in allowed
