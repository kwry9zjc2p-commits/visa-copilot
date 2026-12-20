"""Security hardening regression tests (fictitious data only).

Each test reproduces a problem found during the security audit: brute force, user enumeration
by timing, token confusion, sessions kept after security changes, CORS/CSRF, request size,
unbounded limiter memory, weak production settings, storage quotas, IDOR.
"""
import os

os.environ["JWT_SECRET"] = "test_secret"
os.environ["JWT_REFRESH_SECRET"] = "test_refresh_secret"
os.environ.setdefault("STORAGE_DIR", "./test_storage_security")

import shutil
import time
from datetime import datetime, timedelta, timezone
from io import BytesIO

import jwt
import pyotp
import pytest
from cryptography.fernet import Fernet
from fastapi.testclient import TestClient

from app import auth as auth_module
from app import rate_limit
from app.database import Base, SessionLocal, engine
from app.main import app, validate_security_configuration
from app.models import RateLimitBucket, User
from app.routes import documents as documents_module

PASSWORD = "correct horse battery staple"
PDF = b"%PDF-1.4\n" + b"0" * 100
SAMPLE = "Société Exemple Import demande un devis pour 500 kg de dattes, CIF Marseille, avant le 15/03/2027. Contact : achats@example.com"
FRONT = "http://localhost:3000"


@pytest.fixture(autouse=True)
def setup_db():
    Base.metadata.create_all(bind=engine)
    yield
    Base.metadata.drop_all(bind=engine)
    shutil.rmtree(os.environ["STORAGE_DIR"], ignore_errors=True)


def registered(email="alice@example.com"):
    client = TestClient(app, headers={"Origin": "http://localhost:3000"})
    res = client.post("/api/auth/register", json={"email": email, "password": PASSWORD, "business_sector": "exporter"})
    assert res.status_code == 200, res.text
    return client


def login(client, email="alice@example.com", password=PASSWORD):
    return client.post("/api/auth/login", data={"username": email, "password": password})


def user_row(email="alice@example.com") -> User:
    db = SessionLocal()
    try:
        return db.query(User).filter(User.email == email).first()
    finally:
        db.close()


def enable_mfa(client):
    secret = client.post("/api/mfa/setup").json()["secret"]
    assert client.post("/api/mfa/verify", json={"code": pyotp.TOTP(secret).now()}).status_code == 200
    return secret


def forge(claims: dict, key: str = "test_secret", **overrides) -> str:
    now = datetime.now(timezone.utc)
    payload = {"iss": auth_module.ISSUER, "aud": auth_module.SESSION_AUDIENCE, "iat": now,
               "exp": now + timedelta(minutes=5), "jti": "forged-jti", "type": "access"}
    payload.update(claims)
    payload.update(overrides)
    return jwt.encode({k: v for k, v in payload.items() if v is not None}, key, algorithm="HS256")


# --------------------------------------------------------------------------- login brute force / enumeration
def test_login_is_locked_after_repeated_failures_even_with_the_right_password(monkeypatch):
    monkeypatch.setenv("LOGIN_MAX_FAILURES_PER_ACCOUNT", "3")
    client = registered()
    client.cookies.clear()
    codes = [login(client, password=f"Wrong{i}xx").status_code for i in range(3)]
    assert codes == [401, 401, 401]
    assert login(client).status_code == 429  # correct password refused while locked
    assert "vc_token" not in client.cookies


def test_login_lock_is_stored_in_the_database_not_in_process_memory(monkeypatch):
    monkeypatch.setenv("LOGIN_MAX_FAILURES_PER_ACCOUNT", "2")
    client = registered()
    client.cookies.clear()
    for _ in range(2):
        login(client, password="Wrong123x")
    rate_limit._rate.clear()  # what a restart or another worker would see
    assert login(TestClient(app, headers={"Origin": "http://localhost:3000"})).status_code == 429
    db = SessionLocal()
    try:
        keys = [row.key for row in db.query(RateLimitBucket).all()]
    finally:
        db.close()
    assert keys and all("alice" not in key and "@" not in key for key in keys)  # digests only


def test_unknown_and_known_accounts_lock_the_same_way(monkeypatch):
    monkeypatch.setenv("LOGIN_MAX_FAILURES_PER_ACCOUNT", "2")
    registered().post("/api/auth/logout")
    client = TestClient(app, headers={"Origin": "http://localhost:3000"})
    known = [login(client, password="Wrong123x").status_code for _ in range(3)]
    unknown = [login(client, email="nobody@example.com", password="Wrong123x").status_code for _ in range(3)]
    assert known == unknown == [401, 401, 429]
    assert login(client, email="nobody@example.com").json()["detail"] == rate_limit.TOO_MANY


def test_successful_login_resets_the_account_counter(monkeypatch):
    monkeypatch.setenv("LOGIN_MAX_FAILURES_PER_ACCOUNT", "3")
    client = registered()
    client.cookies.clear()
    for _ in range(2):
        login(client, password="Wrong123x")
    assert login(client).status_code == 200
    for _ in range(2):
        assert login(client, password="Wrong123x").status_code == 401


def test_login_per_ip_limit_covers_many_accounts(monkeypatch):
    monkeypatch.setenv("LOGIN_MAX_FAILURES_PER_IP", "4")
    client = TestClient(app, headers={"Origin": "http://localhost:3000"})
    codes = [login(client, email=f"user{i}@example.com", password="Wrong123x").status_code for i in range(5)]
    assert codes[-1] == 429


def test_known_and_unknown_accounts_run_one_comparison_per_supported_scheme(monkeypatch):
    client = registered()
    client.cookies.clear()
    original = auth_module._safe_verify

    def measured_schemes(email):
        calls = []
        def observe(password, encoded_hash):
            calls.append(auth_module.pwd_context.identify(encoded_hash))
            return original(password, encoded_hash)
        with monkeypatch.context() as patch:
            patch.setattr(auth_module, "_safe_verify", observe)
            assert login(client, email=email, password="Wrong123x").status_code == 401
        return sorted(calls)

    assert measured_schemes("alice@example.com") == ["argon2", "bcrypt"]
    assert measured_schemes("nobody@example.com") == ["argon2", "bcrypt"]


def test_login_timing_does_not_reveal_registered_emails():
    client = registered()
    client.cookies.clear()

    def duration(email):
        start = time.perf_counter()
        assert login(client, email=email, password="Wrong123x").status_code == 401
        return time.perf_counter() - start

    known = min(duration("alice@example.com") for _ in range(2))
    unknown = min(duration("nobody@example.com") for _ in range(2))
    assert unknown > known * 0.5  # before the fix: ~3 ms vs ~250 ms


def test_new_registration_accepts_unicode_phrase_and_stores_argon2id():
    client = TestClient(app, headers={"Origin": FRONT})
    password = "كلمة مرور طويلة وبسيطة"
    response = client.post("/api/auth/register", json={"email": "unicode@example.com", "password": password})
    assert response.status_code == 200, response.text
    assert user_row("unicode@example.com").hashed_password.startswith("$argon2id$")


def test_registration_uses_15_to_128_unicode_code_points():
    client = TestClient(app, headers={"Origin": FRONT})
    short = client.post("/api/auth/register", json={"email": "short@example.com", "password": "a" * 14})
    assert short.status_code == 400
    unicode_password = "é" * 15
    accepted = client.post("/api/auth/register", json={"email": "unicode15@example.com", "password": unicode_password})
    assert accepted.status_code == 200, accepted.text
    max_password = "😀" * 128
    accepted_max = client.post("/api/auth/register", json={"email": "unicode128@example.com", "password": max_password})
    assert accepted_max.status_code == 200, accepted_max.text
    too_long = client.post("/api/auth/register", json={"email": "long@example.com", "password": "a" * 129})
    assert too_long.status_code == 400


def test_registration_rejects_invalid_unicode_code_points():
    from fastapi import HTTPException
    from app.routes.auth import validate_password

    with pytest.raises(HTTPException) as error:
        validate_password("a" * 14 + "\ud800")
    assert error.value.status_code == 400


def test_successful_legacy_bcrypt_login_migrates_hash_to_argon2id():
    client = registered()
    db = SessionLocal()
    user = db.query(User).filter(User.email == "alice@example.com").first()
    legacy_password = "Pass1234"  # Existing accounts keep authenticating without the new registration policy.
    user.hashed_password = auth_module.pwd_context.hash(legacy_password, scheme="bcrypt")
    db.commit()
    db.close()
    client.cookies.clear()

    response = login(client, password=legacy_password)
    assert response.status_code == 200, response.text
    migrated = user_row().hashed_password
    assert migrated.startswith("$argon2id$")
    assert auth_module.pwd_context.verify(legacy_password, migrated)


def test_legacy_bcrypt_hash_migration_is_persisted_before_mfa_challenge():
    client = registered()
    enable_mfa(client)
    client.post("/api/auth/logout")
    db = SessionLocal()
    user = db.query(User).filter(User.email == "alice@example.com").first()
    user.hashed_password = auth_module.pwd_context.hash("Pass1234", scheme="bcrypt")
    db.commit()
    db.close()
    client.cookies.clear()

    response = login(client, password="Pass1234")
    assert response.status_code == 200
    assert response.json().get("mfa_required") is True
    assert user_row().hashed_password.startswith("$argon2id$")


def test_legacy_bcrypt_rejects_passwords_at_or_over_72_bytes_instead_of_truncating():
    client = registered()
    db = SessionLocal()
    user = db.query(User).filter(User.email == "alice@example.com").first()
    user.hashed_password = auth_module.pwd_context.hash("x" * 72 + "A", scheme="bcrypt")
    db.commit()
    db.close()
    client.cookies.clear()

    # Both the 72-byte prefix and a longer input would otherwise authenticate as the same bcrypt value.
    assert login(client, password="x" * 72).status_code == 401
    assert login(client, password="x" * 72 + "B").status_code == 401
    assert login(client, password="é" * 36).status_code == 401  # 36 code points, exactly 72 UTF-8 bytes.


def test_legacy_bcrypt_migration_uses_utf8_byte_length_below_the_boundary():
    client = registered()
    db = SessionLocal()
    user = db.query(User).filter(User.email == "alice@example.com").first()
    password_71_bytes = "é" * 35 + "a"
    assert len(password_71_bytes) < 72 and len(password_71_bytes.encode("utf-8")) == 71
    user.hashed_password = auth_module.pwd_context.hash(password_71_bytes, scheme="bcrypt")
    db.commit()
    db.close()
    client.cookies.clear()

    assert login(client, password=password_71_bytes).status_code == 200
    assert user_row().hashed_password.startswith("$argon2id$")


def test_register_is_limited_per_ip(monkeypatch):
    monkeypatch.setenv("REGISTER_MAX_PER_IP_PER_HOUR", "2")
    client = TestClient(app, headers={"Origin": "http://localhost:3000"})
    codes = [client.post("/api/auth/register", json={"email": f"new{i}@example.com", "password": PASSWORD}).status_code for i in range(3)]
    assert codes == [200, 200, 429]


def test_emails_are_case_insensitive():
    registered("Mixed.Case@Example.com")
    other = TestClient(app, headers={"Origin": "http://localhost:3000"})
    assert other.post("/api/auth/register", json={"email": "mixed.case@example.com", "password": PASSWORD}).status_code == 400
    assert login(other, email="MIXED.CASE@example.COM").status_code == 200


# --------------------------------------------------------------------------- MFA brute force
def test_mfa_codes_are_limited_per_account_across_new_challenges(monkeypatch):
    monkeypatch.setenv("MFA_MAX_FAILURES_PER_ACCOUNT", "6")
    client = registered()
    secret = enable_mfa(client)
    client.post("/api/auth/logout")
    attacker = TestClient(app, headers={"Origin": "http://localhost:3000"})
    failures = 0
    for _ in range(2):  # a new challenge used to give 5 fresh attempts each time
        assert login(attacker).json().get("mfa_required") is True
        for _ in range(3):
            res = attacker.post("/api/auth/mfa/verify", json={"code": "000000"})
            failures += res.status_code == 401
    assert failures == 6
    assert login(attacker).json().get("mfa_required") is True
    good = pyotp.TOTP(secret).at(time.time() + 30)
    assert attacker.post("/api/auth/mfa/verify", json={"code": good}).status_code == 429
    assert "vc_token" not in attacker.cookies


def test_mfa_disable_codes_are_limited(monkeypatch):
    monkeypatch.setenv("MFA_MAX_FAILURES_PER_ACCOUNT", "3")
    client = registered()
    enable_mfa(client)
    codes = [client.post("/api/mfa/disable", json={"code": "000000"}).status_code for _ in range(4)]
    assert codes == [401, 401, 401, 429]
    assert user_row().mfa_enabled is True


# --------------------------------------------------------------------------- token purpose, audience, expiry
def test_token_confusion_and_expired_tokens_are_refused():
    client = registered()
    user = user_row()
    base = {"sub": user.email, "uid": user.id, "ver": 0}
    cases = {
        "expired": forge(base, exp=datetime.now(timezone.utc) - timedelta(seconds=5)),
        "wrong_audience": forge(base, aud="another-app"),
        "wrong_issuer": forge(base, iss="someone-else"),
        "refresh_type": forge(base, type="refresh"),
        "mfa_challenge": forge(base, type="mfa_challenge", aud=auth_module.MFA_AUDIENCE),
        "no_jti": forge(base, jti=None),
        "no_audience": forge(base, aud=None),
        "wrong_key": forge(base, key="another_secret_value"),
        "stale_version": forge(base, ver=5),
        "other_uid": forge({**base, "uid": user.id + 1000}),
        "alg_none": jwt.encode({**base, "type": "access"}, None, algorithm="none"),
    }
    for name, token in cases.items():
        probe = TestClient(app, headers={"Origin": "http://localhost:3000"})
        probe.cookies.set("vc_token", token)
        assert probe.get("/api/dossiers").status_code == 401, name
    valid = TestClient(app, headers={"Origin": "http://localhost:3000"})
    valid.cookies.set("vc_token", forge(base))
    assert valid.get("/api/dossiers").status_code == 200


def test_access_token_cannot_be_used_as_refresh_token():
    client = registered()
    access = client.cookies.get("vc_token")
    probe = TestClient(app, headers={"Origin": "http://localhost:3000"})
    probe.cookies.set("vc_refresh", access, path="/api/auth")
    assert probe.post("/api/auth/refresh").status_code == 401


def test_mfa_challenge_token_needs_mfa_audience():
    client = registered()
    secret = enable_mfa(client)
    client.post("/api/auth/logout")
    user = user_row()
    session_style = forge({"sub": str(user.id)}, type="mfa_challenge")  # session audience
    probe = TestClient(app, headers={"Origin": "http://localhost:3000"})
    probe.cookies.set("vc_mfa", session_style, path="/api/auth")
    res = probe.post("/api/auth/mfa/verify", json={"code": pyotp.TOTP(secret).at(time.time() + 30)})
    assert res.status_code == 401
    assert "vc_token" not in probe.cookies


# --------------------------------------------------------------------------- sessions after security changes
def test_enabling_mfa_invalidates_previously_issued_sessions():
    client = registered()
    stolen_refresh = client.cookies.get("vc_refresh")
    stolen_access = client.cookies.get("vc_token")
    enable_mfa(client)
    assert client.get("/api/dossiers").status_code == 200  # current session renewed
    thief = TestClient(app, headers={"Origin": "http://localhost:3000"})
    thief.cookies.set("vc_token", stolen_access)
    assert thief.get("/api/dossiers").status_code == 401
    thief.cookies.set("vc_refresh", stolen_refresh, path="/api/auth")
    assert thief.post("/api/auth/refresh").status_code == 401


def test_logout_everywhere_invalidates_all_devices():
    laptop = registered()
    phone = TestClient(app, headers={"Origin": "http://localhost:3000"})
    assert login(phone).status_code == 200
    assert laptop.post("/api/auth/logout-all").status_code == 200
    assert phone.get("/api/dossiers").status_code == 401
    assert phone.post("/api/auth/refresh").status_code == 401
    assert laptop.get("/api/dossiers").status_code == 401
    assert login(TestClient(app, headers={"Origin": "http://localhost:3000"})).status_code == 200  # the account itself still works


def test_role_change_invalidates_target_sessions():
    target = registered("bob@example.com")
    admin = registered("admin@example.com")
    db = SessionLocal()
    db.query(User).filter(User.email == "admin@example.com").update({User.is_admin: True})
    db.commit(); db.close()
    bob = user_row("bob@example.com")
    assert admin.post(f"/api/admin/users/{bob.id}/toggle_admin").status_code == 200
    assert target.get("/api/dossiers").status_code == 401
    relogged = TestClient(app, headers={"Origin": "http://localhost:3000"})
    assert login(relogged, email="bob@example.com").status_code == 200
    claims = jwt.decode(relogged.cookies.get("vc_token"), options={"verify_signature": False})
    assert claims["is_admin"] is True


def test_logout_revocation_survives_a_restart():
    client = registered()
    access = client.cookies.get("vc_token")
    client.post("/api/auth/logout")
    rate_limit._rate.clear()
    fresh = TestClient(app, headers={"Origin": "http://localhost:3000"})  # revocation list lives in the database
    fresh.cookies.set("vc_token", access)
    assert fresh.get("/api/dossiers").status_code == 401


# --------------------------------------------------------------------------- CORS / CSRF / headers
def test_cors_preflight_allows_patch_for_the_frontend_only():
    client = TestClient(app, headers={"Origin": "http://localhost:3000"})
    ok = client.options("/api/dossiers/1", headers={"Origin": FRONT, "Access-Control-Request-Method": "PATCH"})
    assert ok.status_code == 200 and "PATCH" in ok.headers["access-control-allow-methods"]
    evil = client.options("/api/dossiers/1", headers={"Origin": "https://evil.example", "Access-Control-Request-Method": "PATCH"})
    assert evil.status_code == 400
    assert "access-control-allow-origin" not in evil.headers


def test_cross_site_patch_and_delete_are_refused():
    client = registered()
    did = client.post("/api/dossiers", json={"kind": "order", "fields": {}}).json()["id"]
    evil = {"Origin": "https://evil.example"}
    assert client.patch(f"/api/dossiers/{did}", json={"version": 1, "fields": {}}, headers=evil).status_code == 403
    assert client.delete(f"/api/dossiers/{did}", headers=evil).status_code == 403
    assert client.post("/api/auth/logout-all", headers={"Origin": "null"}).status_code == 403
    assert client.get(f"/api/dossiers/{did}").status_code == 200


def test_api_responses_are_not_cached_and_framing_is_denied():
    client = registered()
    res = client.get("/api/dossiers")
    assert res.headers["cache-control"] == "no-store"
    assert "frame-ancestors 'none'" in res.headers["content-security-policy"]
    assert res.headers["x-frame-options"] == "DENY"
    assert "strict-transport-security" not in res.headers  # local mode


def test_hsts_in_production(monkeypatch):
    monkeypatch.setenv("ENV", "production")
    assert "max-age=" in TestClient(app, headers={"Origin": "http://localhost:3000"}).get("/").headers["strict-transport-security"]


# --------------------------------------------------------------------------- request size
def test_oversized_json_body_is_refused_before_parsing():
    client = registered()
    res = client.post("/api/dossiers/from-text", json={"text": "a" * (2 * 1024 * 1024)})
    assert res.status_code == 413


def test_oversized_upload_is_refused_from_content_length():
    client = registered()
    big = b"%PDF-1.4\n" + b"0" * (11 * 1024 * 1024)
    res = client.post("/api/documents/upload", files={"file": ("gros.pdf", BytesIO(big), "application/pdf")})
    assert res.status_code == 413


def test_streamed_body_without_length_is_counted():
    client = registered()

    def chunks():
        for _ in range(3):
            yield b"x" * (512 * 1024)

    res = client.post("/api/dossiers/from-text", content=chunks(), headers={"Content-Type": "application/json"})
    assert res.status_code == 413


# --------------------------------------------------------------------------- general limiter memory
def test_general_limiter_groups_ids_and_stays_bounded(monkeypatch):
    rate_limit._rate.clear()
    for i in range(300):
        rate_limit.general_rate_limited("10.0.0.1", f"/api/dossiers/{i}")
    assert list(rate_limit._rate) == ["10.0.0.1:/api/dossiers/:id"]
    monkeypatch.setattr(rate_limit, "MAX_TRACKED_KEYS", 50)
    for i in range(500):
        rate_limit.general_rate_limited(f"10.1.{i // 250}.{i % 250}", "/api/dossiers")
    assert len(rate_limit._rate) <= 50


# --------------------------------------------------------------------------- production configuration
def production_env(monkeypatch, **overrides):
    values = {
        "ENV": "production", "JWT_SECRET": "s" * 40, "JWT_REFRESH_SECRET": "r" * 40, "JWT_ALG": "HS256",
        "ALLOWED_ORIGINS": "https://app.example.com", "MFA_ENCRYPTION_KEY": Fernet.generate_key().decode(),
    }
    values.update(overrides)
    for key, value in values.items():
        if value is None:
            monkeypatch.delenv(key, raising=False)
        else:
            monkeypatch.setenv(key, value)


def test_valid_production_configuration_starts(monkeypatch):
    production_env(monkeypatch)
    validate_security_configuration()


@pytest.mark.parametrize("overrides, message", [
    ({"ENV": None, "JWT_SECRET": "change_me"}, "JWT_SECRET"),  # ENV forgotten: production rules
    ({"ALLOWED_ORIGINS": "*"}, "ALLOWED_ORIGINS"),
    ({"ALLOWED_ORIGINS": "http://app.example.com"}, "ALLOWED_ORIGINS"),
    ({"ALLOWED_ORIGINS": ""}, "ALLOWED_ORIGINS"),
    ({"MFA_ENCRYPTION_KEY": ""}, "MFA_ENCRYPTION_KEY"),
    ({"MFA_ENCRYPTION_KEY": "not-a-key"}, "MFA_ENCRYPTION_KEY"),
    ({"JWT_ALG": "none"}, "JWT_ALG"),
])
def test_unsafe_production_configuration_is_refused(monkeypatch, overrides, message):
    production_env(monkeypatch, **overrides)
    with pytest.raises(RuntimeError, match=message):
        validate_security_configuration()


def test_cookies_are_secure_when_env_is_missing(monkeypatch):
    from fastapi import Response
    from app.routes.auth import set_cookies

    monkeypatch.delenv("ENV", raising=False)
    response = Response()
    set_cookies(response, "access-test", "refresh-test")
    cookies = [v.decode() for k, v in response.raw_headers if k.lower() == b"set-cookie"]
    assert cookies and all("; Secure" in c and "HttpOnly" in c and "samesite=lax" in c.lower() for c in cookies)


def test_server_errors_do_not_leak_internals(monkeypatch):
    client = registered()
    did = client.post("/api/dossiers", json={"kind": "order", "fields": {}}).json()["id"]
    from app.routes import dossiers as dossiers_module

    def boom(*args, **kwargs):
        raise RuntimeError("/srv/secret/path JWT_SECRET=leak")

    monkeypatch.setattr(dossiers_module, "one", boom)
    quiet = TestClient(app, raise_server_exceptions=False)
    quiet.cookies.update(client.cookies)
    res = quiet.get(f"/api/dossiers/{did}")
    assert res.status_code == 500
    assert "secret" not in res.text and "Traceback" not in res.text


# --------------------------------------------------------------------------- uploads
def test_document_quota_per_account(monkeypatch):
    monkeypatch.setattr(documents_module, "MAX_DOCUMENTS_PER_USER", 1)
    client = registered()
    files = lambda: {"file": ("facture.pdf", BytesIO(PDF), "application/pdf")}
    assert client.post("/api/documents/upload", files=files()).status_code == 200
    assert client.post("/api/documents/upload", files=files()).status_code == 409


def test_storage_quota_per_account(monkeypatch):
    monkeypatch.setattr(documents_module, "MAX_STORAGE_BYTES_PER_USER", len(PDF) + 10)
    client = registered()
    files = lambda: {"file": ("facture.pdf", BytesIO(PDF), "application/pdf")}
    assert client.post("/api/documents/upload", files=files()).status_code == 200
    assert client.post("/api/documents/upload", files=files()).status_code == 409


def test_upload_rate_limit_per_account(monkeypatch):
    monkeypatch.setenv("UPLOAD_MAX_PER_USER_PER_HOUR", "2")
    client = registered()
    files = lambda: {"file": ("facture.pdf", BytesIO(PDF), "application/pdf")}
    codes = [client.post("/api/documents/upload", files=files()).status_code for _ in range(3)]
    assert codes == [200, 200, 429]


def test_display_name_strips_paths_and_invisible_characters():
    client = registered()
    name = "../../etc/fac\u202etxt.pdf"
    res = client.post("/api/documents/upload", files={"file": (name, BytesIO(PDF), "application/pdf")})
    assert res.status_code == 200
    body = res.json()
    assert body["filename"] == "factxt.pdf"
    db = SessionLocal()
    try:
        from app.models import Document
        stored = db.get(Document, body["id"]).storage_path
    finally:
        db.close()
    assert os.path.basename(stored) == body["id"] + ".pdf"


def test_upload_errors_do_not_reveal_storage_paths():
    client = registered()
    res = client.post("/api/documents/upload", files={"file": ("x.png", BytesIO(PDF), "image/png")})
    assert res.status_code == 400
    assert os.environ["STORAGE_DIR"] not in res.text and "/" not in res.json()["detail"]


# --------------------------------------------------------------------------- IDOR sweep
def test_other_users_resources_answer_like_missing_ones():
    alice = registered("alice@example.com")
    doc = alice.post("/api/documents/upload", files={"file": ("facture.pdf", BytesIO(PDF), "application/pdf")}).json()
    did = alice.post("/api/dossiers", json={"kind": "order", "fields": {}}).json()["id"]
    assert alice.post(f"/api/dossiers/{did}/checklist", json={"label": "Facture commerciale", "status": "missing"}).status_code == 200
    action = alice.post(f"/api/dossiers/{did}/actions", json={"kind": "missing_documents"}).json()
    automation = alice.post("/api/automations", json={"template_id": "quote_reply", "description": "Répondre aux devis"}).json()
    aid = automation["id"]
    alice.post(f"/api/automations/{aid}/answers", json={"answers": automation["answers"]})
    assert alice.post(f"/api/automations/{aid}/test", json={"input_text": SAMPLE}).status_code == 200
    run_id = alice.get(f"/api/automations/{aid}/runs").json()[0]["id"]

    bob = registered("bob@example.com")
    requests = [
        ("get", f"/api/dossiers/{did}", None), ("patch", f"/api/dossiers/{did}", {"version": 1, "fields": {}}),
        ("delete", f"/api/dossiers/{did}", None), ("post", f"/api/dossiers/{did}/import-text", {"text": SAMPLE}),
        ("post", f"/api/dossiers/{did}/documents", {"document_id": doc["id"]}),
        ("get", f"/api/automations/{aid}", None), ("get", f"/api/automations/{aid}/runs", None),
        ("delete", f"/api/automations/{aid}", None),
        ("patch", f"/api/actions/{action['id']}", {"body": "x"}), ("post", f"/api/actions/{action['id']}/approve", None),
        ("post", f"/api/documents/analyze/{doc['id']}", None), ("post", f"/api/documents/quality/{doc['id']}", None),
        ("delete", f"/api/documents/{doc['id']}", None),
    ]
    for method, path, body in requests:
        res = getattr(bob, method)(path, **({"json": body} if body is not None else {}))
        assert res.status_code == 404, (method, path, res.status_code)
    # Same answer as a resource that does not exist at all (no existence oracle).
    assert bob.get("/api/dossiers/999999").json() == bob.get(f"/api/dossiers/{did}").json()
    assert bob.post("/api/documents/analyze/" + "0" * 32).json() == bob.post(f"/api/documents/analyze/{doc['id']}").json()
    own_res = bob.post("/api/documents/upload", files={"file": ("bob.pdf", BytesIO(PDF), "application/pdf")})
    assert own_res.status_code == 200, own_res.text
    own_doc = own_res.json()
    own_dossier = bob.post("/api/dossiers", json={"kind": "order", "fields": {}}).json()["id"]
    assert bob.post(f"/api/dossiers/{own_dossier}/documents", json={"document_id": doc["id"]}).status_code == 404
    assert bob.post(f"/api/dossiers/{own_dossier}/import-run", json={"run_id": run_id}).status_code == 404
    assert own_doc["id"] != doc["id"]
    assert [d["id"] for d in bob.get("/api/documents/").json()] == [own_doc["id"]]
    assert alice.get(f"/api/dossiers/{did}").status_code == 200
