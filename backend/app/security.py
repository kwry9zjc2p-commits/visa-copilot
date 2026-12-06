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


# ----------------------------------------------------------------------------- CSRF
UNSAFE_METHODS = {"POST", "PUT", "PATCH", "DELETE"}


def _origin_of(url: str | None) -> str | None:
    if not url:
        return None
    parts = urlsplit(url)
    if not parts.scheme or not parts.netloc:
        return None
    return f"{parts.scheme}://{parts.netloc}".lower()


def csrf_violation(method: str, headers, own_origin: str, allowed_origins: list[str]) -> bool:
    """True when a state-changing request visibly comes from a foreign site.

    Browsers always send ``Origin`` on cross-origin POST/DELETE requests, so a foreign or
    ``null`` origin is refused. Requests without Origin and Referer (curl, server-to-server,
    tests) cannot carry a victim's cookies from another site and are accepted.
    """
    if method.upper() not in UNSAFE_METHODS:
        return False
    allowed = {o.lower().rstrip("/") for o in allowed_origins} | {own_origin.lower()}
    origin = headers.get("origin")
    if origin is not None:
        return origin.strip().lower().rstrip("/") not in allowed
    referer = _origin_of(headers.get("referer"))
    if referer is not None:
        return referer not in allowed
    return headers.get("sec-fetch-site", "").lower() == "cross-site"
