"""Regression tests for the backend audit (fictitious data only)."""
import os

os.environ["JWT_SECRET"] = "test_secret"
os.environ["JWT_REFRESH_SECRET"] = "test_refresh_secret"
os.environ.setdefault("STORAGE_DIR", "./test_storage")

import time
from datetime import datetime, timedelta, timezone
from io import BytesIO

import pyotp
import pytest
from fastapi.testclient import TestClient

from app import retention
from app.automation.engine import assess_date, classify_mention, extract_field, run_template
from app.database import Base, SessionLocal, engine
from app.main import app
from app.models import AuditLog, AuthChallenge, AutomationRun, PendingAction, RevokedToken, User
from app.routes.automations import masked_excerpt
from app.security import csrf_violation, decrypt_secret, encrypt_secret, verify_totp

SAMPLE = "Société Exemple Import demande un devis pour 500 kg de dattes, CIF Marseille, avant le 15/03/2027. Contact : achats@example.com"
PASSWORD = "correct horse battery staple"


@pytest.fixture(autouse=True)
def setup_db():
    Base.metadata.create_all(bind=engine)
    yield
    Base.metadata.drop_all(bind=engine)


def registered(email="mfa@example.com", sector="exporter"):
    client = TestClient(app, headers={"Origin": "http://localhost:3000"})
    body = {"email": email, "password": PASSWORD, "business_sector": sector}
    assert client.post("/api/auth/register", json=body).status_code == 200
    return client


def enable_mfa(client):
    secret = client.post("/api/mfa/setup").json()["secret"]
    assert client.post("/api/mfa/verify", json={"code": pyotp.TOTP(secret).now()}).status_code == 200
    return secret


def next_code(secret, offset=30):
    # The enabling code is now "used": the next login needs the code of a later time step.
    return pyotp.TOTP(secret).at(time.time() + offset)


def mfa_user():
    client = registered()
    secret = enable_mfa(client)
    client.post("/api/auth/logout")
    return secret


def login(client, email="mfa@example.com"):
    return client.post("/api/auth/login", data={"username": email, "password": PASSWORD})


# --------------------------------------------------------------------------- MFA
def test_direct_mfa_verify_without_password_step_gives_no_session():
    secret = mfa_user()
    attacker = TestClient(app, headers={"Origin": "http://localhost:3000"})
    res = attacker.post("/api/auth/mfa/verify", json={"email": "mfa@example.com", "code": next_code(secret)})
    assert res.status_code == 401
    assert "vc_token" not in res.cookies
    assert attacker.get("/api/automations").status_code == 401


def test_login_with_mfa_returns_challenge_not_session_then_verify_succeeds():
    secret = mfa_user()
    client = TestClient(app, headers={"Origin": "http://localhost:3000"})
    res = login(client)
    assert res.status_code == 200 and res.json()["mfa_required"] is True
    assert "vc_token" not in res.cookies and "vc_mfa" in res.cookies
    assert client.get("/api/automations").status_code == 401
    ok = client.post("/api/auth/mfa/verify", json={"email": "mfa@example.com", "code": next_code(secret)})
    assert ok.status_code == 200 and "vc_token" in ok.cookies
    assert client.get("/api/automations").status_code == 200


def test_challenge_is_single_use_and_code_cannot_be_replayed():
    secret = mfa_user()
    client = TestClient(app, headers={"Origin": "http://localhost:3000"})
    login(client)
    challenge = client.cookies.get("vc_mfa")
    code = next_code(secret)
    assert client.post("/api/auth/mfa/verify", json={"code": code}).status_code == 200
    replay = TestClient(app, headers={"Origin": "http://localhost:3000"})
    replay.cookies.set("vc_mfa", challenge, path="/api/auth")
    assert replay.post("/api/auth/mfa/verify", json={"code": code}).status_code == 401
    # New challenge, same (already used) code: refused too.
    other = TestClient(app, headers={"Origin": "http://localhost:3000"})
    login(other)
    assert other.post("/api/auth/mfa/verify", json={"code": code}).status_code == 401


def test_challenge_bound_to_user_email_and_attempt_limit():
    secret = mfa_user()
    client = TestClient(app, headers={"Origin": "http://localhost:3000"})
    login(client)
    assert client.post("/api/auth/mfa/verify", json={"email": "other@example.com", "code": next_code(secret)}).status_code == 401
    for _ in range(5):
        assert client.post("/api/auth/mfa/verify", json={"code": "000000"}).status_code == 401
    # Locked after 5 failures, even with the right code.
    assert client.post("/api/auth/mfa/verify", json={"code": next_code(secret)}).status_code == 401


def test_expired_challenge_is_refused():
    secret = mfa_user()
    client = TestClient(app, headers={"Origin": "http://localhost:3000"})
    login(client)
    db = SessionLocal()
    db.query(AuthChallenge).update({AuthChallenge.expires_at: datetime.now(timezone.utc) - timedelta(minutes=1)})
    db.commit(); db.close()
    assert client.post("/api/auth/mfa/verify", json={"code": next_code(secret)}).status_code == 401


def test_mfa_setup_cannot_silently_disable_mfa():
    client = registered()
    secret = enable_mfa(client)
    assert client.post("/api/mfa/setup").status_code == 409
    db = SessionLocal()
    user = db.query(User).filter(User.email == "mfa@example.com").one()
    assert user.mfa_enabled is True
    assert decrypt_secret(user.mfa_secret) == secret
    db.close()
    assert client.post("/api/mfa/disable", json={"code": "000000"}).status_code == 401
    assert client.post("/api/mfa/disable", json={"code": next_code(secret)}).status_code == 200


def test_verify_totp_rejects_replay_and_bad_format():
    secret = pyotp.random_base32()
    now = time.time()
    step = verify_totp(secret, pyotp.TOTP(secret).at(now), None, now)
    assert step is not None
    assert verify_totp(secret, pyotp.TOTP(secret).at(now), step, now) is None
    assert verify_totp(secret, "12a456", None, now) is None
    assert verify_totp(secret, "", None, now) is None


def test_totp_secret_encryption_when_key_configured(monkeypatch):
    from cryptography.fernet import Fernet
    monkeypatch.setenv("MFA_ENCRYPTION_KEY", Fernet.generate_key().decode())
    stored = encrypt_secret("JBSWY3DPEHPK3PXP")
    assert stored.startswith("fernet:") and "JBSWY3DPEHPK3PXP" not in stored
    assert decrypt_secret(stored) == "JBSWY3DPEHPK3PXP"
    assert decrypt_secret("JBSWY3DPEHPK3PXP") == "JBSWY3DPEHPK3PXP"  # legacy plaintext still readable


# --------------------------------------------------------------------------- tokens
def test_logout_revocation_is_persisted_and_shared():
    client = registered("tok@example.com")
    access = client.cookies.get("vc_token")
    refresh = client.cookies.get("vc_refresh")
    assert client.post("/api/auth/logout").status_code == 200
    db = SessionLocal()
    assert db.query(RevokedToken).count() == 2  # stored in the database, not in process memory
    db.close()
    # A fresh client stands for another worker or a restarted process.
    other = TestClient(app, headers={"Origin": "http://localhost:3000"})
    other.cookies.set("vc_token", access)
    assert other.get("/api/automations").status_code == 401
    other.cookies.set("vc_refresh", refresh, path="/api/auth")
    assert other.post("/api/auth/refresh").status_code == 401


def test_refresh_token_rotation_rejects_reuse():
    client = registered("rot@example.com")
    old = client.cookies.get("vc_refresh")
    assert client.post("/api/auth/refresh").status_code == 200
    thief = TestClient(app, headers={"Origin": "http://localhost:3000"})
    thief.cookies.set("vc_refresh", old, path="/api/auth")
    assert thief.post("/api/auth/refresh").status_code == 401


def test_access_token_cannot_be_used_as_refresh():
    client = registered("type@example.com")
    access = client.cookies.get("vc_token")
    other = TestClient(app, headers={"Origin": "http://localhost:3000"})
    other.cookies.set("vc_refresh", access, path="/api/auth")
    assert other.post("/api/auth/refresh").status_code == 401


# --------------------------------------------------------------------------- CSRF / rate limit
def test_csrf_foreign_origin_rejected_allowed_origin_and_no_origin_refused():
    client = registered("csrf@example.com")
    bad = client.post("/api/automations/pause-all", headers={"Origin": "https://evil.example"})
    assert bad.status_code == 403 and bad.json()["detail"]["code"] == "csrf_origin_rejected"
    assert client.post("/api/automations/pause-all", headers={"Origin": "http://localhost:3000"}).status_code == 200
    no_origin = TestClient(app)
    no_origin.headers.pop("origin", None)
    no_origin.cookies.update(client.cookies)
    assert no_origin.post("/api/automations/pause-all", headers={"Referer": "https://evil.example/page"}).status_code == 403
    rejected = no_origin.post("/api/automations/pause-all", headers={"Sec-Fetch-Site": "same-origin"})
    assert rejected.status_code == 403 and rejected.json()["detail"]["code"] == "csrf_origin_rejected"
    assert client.get("/api/automations", headers={"Origin": "https://evil.example"}).status_code == 200


def test_csrf_helper_sec_fetch_site():
    assert csrf_violation("POST", {"sec-fetch-site": "cross-site"}, "http://api", []) is True
    assert csrf_violation("POST", {"sec-fetch-site": "same-origin"}, "http://api", []) is True
    assert csrf_violation("POST", {"referer": "not-a-url"}, "http://api", []) is True
    assert csrf_violation("GET", {"origin": "https://evil.example"}, "http://api", []) is False


def test_rate_limit_answers_429_not_500(monkeypatch):
    monkeypatch.setenv("RATE_LIMIT_PER_MIN", "2")
    client = TestClient(app, headers={"Origin": "http://localhost:3000"})
    codes = [client.post("/api/auth/login", data={"username": "x@example.com", "password": "bad"}).status_code for _ in range(3)]
    assert codes == [401, 401, 429]


# --------------------------------------------------------------------------- automation lifecycle
def create_ready(client):
    automation = client.post("/api/automations", json={"template_id": "quote_reply", "description": "Répondre aux demandes de devis"}).json()
    aid = automation["id"]
    assert client.post(f"/api/automations/{aid}/answers", json={"answers": automation["answers"]}).status_code == 200
    assert client.post(f"/api/automations/{aid}/test", json={"input_text": SAMPLE}).status_code == 200
    assert client.post(f"/api/automations/{aid}/approve").status_code == 200
    return aid


def test_trigger_change_invalidates_test_and_approval():
    client = registered("life@example.com")
    aid = create_ready(client)
    before = client.get(f"/api/automations/{aid}").json()
    assert before["approval_is_current"] is True
    client.post(f"/api/automations/{aid}/trigger", json={"mode": "scheduled", "schedule": {"frequency": "weekdays", "time": "08:00"}})
    after = client.post(f"/api/automations/{aid}/trigger", json={"mode": "on_demand"}).json()
    assert after["config_version"] > before["config_version"]
    assert after["approval_is_current"] is False and after["status"] != "approved"
    res = client.post(f"/api/automations/{aid}/activate")
    assert res.status_code == 409 and res.json()["detail"]["code"] == "not_tested"
    assert client.post(f"/api/automations/{aid}/approve").status_code == 409  # test first
    client.post(f"/api/automations/{aid}/test", json={"input_text": SAMPLE})
    client.post(f"/api/automations/{aid}/approve")
    assert client.post(f"/api/automations/{aid}/activate").status_code == 200


def test_same_trigger_resubmitted_keeps_validation():
    client = registered("same@example.com")
    aid = create_ready(client)
    version = client.get(f"/api/automations/{aid}").json()["config_version"]
    res = client.post(f"/api/automations/{aid}/trigger", json={"mode": "on_demand"}).json()
    assert res["config_version"] == version and res["approval_is_current"] is True


def test_paused_automation_cannot_skip_new_test_after_change():
    client = registered("pause@example.com")
    aid = create_ready(client)
    assert client.post(f"/api/automations/{aid}/activate").status_code == 200
    client.post(f"/api/automations/{aid}/pause")
    answers = client.get(f"/api/automations/{aid}").json()["answers"]
    answers["signature"] = "Service export, Société Fictive"
    assert client.post(f"/api/automations/{aid}/answers", json={"answers": answers}).status_code == 200
    res = client.post(f"/api/automations/{aid}/activate")
    assert res.status_code == 409 and "not_tested" in res.json()["detail"]["blockers"]


def test_scheduled_and_event_modes_stay_blocked_even_after_retest():
    client = registered("sched@example.com")
    aid = create_ready(client)
    client.post(f"/api/automations/{aid}/trigger", json={"mode": "event", "event": "new_email"})
    client.post(f"/api/automations/{aid}/test", json={"input_text": SAMPLE})
    client.post(f"/api/automations/{aid}/approve")
    res = client.post(f"/api/automations/{aid}/activate")
    assert res.status_code == 409 and res.json()["detail"]["code"] == "integration_required"


def test_approve_twice_is_idempotent():
    client = registered("idem@example.com")
    aid = create_ready(client)
    version = client.get(f"/api/automations/{aid}").json()["config_version"]
    assert client.post(f"/api/automations/{aid}/approve").status_code == 200
    assert client.get(f"/api/automations/{aid}").json()["config_version"] == version


def active_with_actions(email):
    client = registered(email)
    aid = create_ready(client)
    assert client.post(f"/api/automations/{aid}/activate").status_code == 200
    return client, aid


def test_double_click_run_does_not_duplicate_pending_actions():
    client, aid = active_with_actions("double@example.com")
    first = client.post(f"/api/automations/{aid}/runs", json={"input_text": SAMPLE}).json()
    pending = len(client.get("/api/actions").json())
    assert pending >= 1
    second = client.post(f"/api/automations/{aid}/runs", json={"input_text": SAMPLE}).json()
    assert second["duplicate"] is True and second["id"] == first["id"]
    assert len(client.get("/api/actions").json()) == pending
    # Different input: a new run is created.
    third = client.post(f"/api/automations/{aid}/runs", json={"input_text": SAMPLE + " Merci."}).json()
    assert third["id"] != first["id"] and third["duplicate"] is False


def test_action_approved_stays_manual_required_and_cannot_be_decided_twice():
    client, aid = active_with_actions("decide@example.com")
    client.post(f"/api/automations/{aid}/runs", json={"input_text": SAMPLE})
    action = client.get("/api/actions").json()[0]
    approved = client.post(f"/api/actions/{action['id']}/approve").json()
    assert approved["status"] == "approved" and approved["execution"] == "manual_required"
    again = client.post(f"/api/actions/{action['id']}/approve")
    assert again.status_code == 409 and again.json()["detail"]["code"] == "already_decided"
    assert client.post(f"/api/actions/{action['id']}/reject").status_code == 409
    assert "executed" not in {a["execution"] for a in client.get("/api/actions?status=all").json()}


# --------------------------------------------------------------------------- retention / history
def test_history_excerpt_is_masked_and_short():
    excerpt = masked_excerpt("Contact achats@example.com tel +216 71 000 000 " + "x" * 400)
    assert "achats@example.com" not in excerpt and "71 000 000" not in excerpt
    assert len(excerpt) <= 120


def test_run_history_does_not_store_raw_email():
    client, aid = active_with_actions("mask@example.com")
    client.post(f"/api/automations/{aid}/runs", json={"input_text": SAMPLE})
    db = SessionLocal()
    run = db.query(AutomationRun).filter(AutomationRun.kind == "live").first()
    assert "achats@example.com" not in run.input_excerpt
    assert run.input_hash and SAMPLE not in run.input_hash
    db.close()


def test_retention_purges_old_runs_and_decided_actions_keeps_pending(monkeypatch):
    monkeypatch.setenv("RETENTION_DAYS", "30")
    client, aid = active_with_actions("ret@example.com")
    client.post(f"/api/automations/{aid}/runs", json={"input_text": SAMPLE})
    client.post(f"/api/automations/{aid}/runs", json={"input_text": SAMPLE + " Deuxième demande."})
    actions = client.get("/api/actions").json()
    decided = actions[0]["id"]
    client.post(f"/api/actions/{decided}/reject")
    db = SessionLocal()
    old = datetime.now(timezone.utc) - timedelta(days=40)
    db.query(AutomationRun).update({AutomationRun.created_at: old})
    db.query(PendingAction).update({PendingAction.created_at: old, PendingAction.decided_at: old})
    db.commit()
    user_id = db.query(User).filter(User.email == "ret@example.com").one().id
    counts = retention.purge_expired(db, user_id=user_id)
    assert counts["actions"] >= 1
    assert db.query(PendingAction).filter(PendingAction.id == decided).count() == 0
    remaining = db.query(PendingAction).all()
    assert remaining and all(a.status == "pending" for a in remaining)
    # Runs still referenced by a pending action are kept; the test run without actions is gone.
    kept = {a.run_id for a in remaining}
    assert {r.id for r in db.query(AutomationRun).all()} == kept
    assert db.query(AuditLog).filter(AuditLog.action == "retention.purged").count() == 1
    db.close()
    policy = client.get("/api/retention").json()
    assert policy["retention_days"] == 30


def test_retention_days_invalid_values_fall_back(monkeypatch):
    monkeypatch.setenv("RETENTION_DAYS", "abc")
    assert retention.retention_days() == 365
    monkeypatch.setenv("RETENTION_DAYS", "0")
    assert retention.retention_days() == 1


# --------------------------------------------------------------------------- engine (business logic)
def test_order_number_not_taken_from_quantity():
    assert extract_field("order_number", "Nous passons commande 500 kg de dattes", "fr")["value"] is None
    explicit = extract_field("order_number", "Commande n° 4512 pour 20 palettes", "fr")
    assert explicit["value"] == "4512" and explicit["needs_review"] is False
    bare = extract_field("order_number", "Order 77812", "en")
    assert bare["value"] == "77812" and bare["needs_review"] is True


def test_amounts_do_not_cross_lines_and_handle_separators():
    assert extract_field("amounts", "Livraison avant le 15/03/2027\n1200 EUR", "fr")["value"] == ["1200 EUR"]
    assert extract_field("amounts", "Total 1 500,50 EUR", "fr")["value"] == ["1 500,50 EUR"]
    assert extract_field("amounts", "€ 350", "fr")["value"] == ["350 EUR"]
    ambiguous = extract_field("amounts", "prix 1,500 $", "en")
    assert ambiguous["needs_review"] is True and ambiguous["review_reason"] == "ambiguous_currency"
    dinars = extract_field("amounts", "montant 12 000 dinars", "fr")
    assert dinars["needs_review"] is True


def test_dates_ambiguous_invalid_and_clear():
    assert assess_date("15/03/2027") == "clear"
    assert assess_date("03/04/2027") == "ambiguous"
    assert assess_date("45/13/2027") == "invalid"
    assert assess_date("2027-02-30") == "invalid"
    assert assess_date("15 mars") == "ambiguous"
    ambiguous = extract_field("deadline", "avant le 03/04/2027", "fr")
    assert ambiguous["needs_review"] is True and ambiguous["review_reason"] == "ambiguous_date"
    invalid = extract_field("deadline", "avant le 45/13/2027", "fr")
    assert invalid["needs_review"] is True and invalid["review_reason"] == "invalid_date"
    assert extract_field("deadline", "avant le 15/03/2027", "fr")["needs_review"] is False


def test_multiple_incoterms_need_review():
    field = extract_field("incoterm", "FOB Sfax ou CIF Marseille", "fr")
    assert field["needs_review"] is True and field["review_reason"] == "multiple_values"
    assert extract_field("incoterm", "CIF Marseille", "fr")["needs_review"] is False


def test_missing_field_is_marked_not_found():
    field = extract_field("incoterm", "Bonjour, merci pour votre message.", "fr")
    assert field["value"] is None and field["needs_review"] is True and field["review_reason"] == "not_found"


def docs(text, lang="fr"):
    answers = {"required_documents": ["commercial_invoice", "packing_list", "certificate_of_origin"], "reply_language": lang}
    return run_template("missing_documents", answers, text, lang)


def test_negated_document_mention_is_not_counted_as_received():
    out = docs("Il manque encore la facture commerciale. Voici la liste de colisage.")
    assert classify_mention("Il manque encore la facture commerciale.", "commercial_invoice") == "absent"
    labels = out["documents"]["present"]
    assert all("Facture" not in label for label in labels)
    assert any("colisage" in label for label in labels)


def test_proforma_is_not_a_commercial_invoice():
    out = docs("Facture proforma jointe. Liste de colisage jointe.")
    assert "documents_to_verify" in out["warnings"]
    assert out["documents"]["to_verify"] and all("Facture" not in label for label in out["documents"]["present"])


def test_missing_documents_english_and_arabic():
    en = docs("Attached: commercial invoice and packing list. Certificate of origin not received yet.", "en")
    assert any("origin" in label.lower() for label in en["documents"]["missing"])
    ar = run_template("missing_documents", {"required_documents": ["commercial_invoice"], "reply_language": "ar"}, "مرحبا، نرسل لكم الطلبية.", "ar")
    assert ar["documents"]["missing"]
    assert "keyword_detection" in ar["warnings"]


def test_reference_document_content_is_not_claimed_and_no_price_invented():
    answers = {"fields": ["company", "products", "incoterm", "deadline"], "pricing": "reference_document",
               "reference_document": "doc-fictif", "reply_language": "fr", "signature": "Service export"}
    out = run_template("quote_reply", answers, SAMPLE, "fr", "tarifs_2027.pdf")
    blob = str(out)
    assert "reference_not_read" in out["warnings"] and "prices_not_filled" in out["warnings"]
    assert "consultée" not in blob and "consulted" not in blob
    assert "tarifs_2027.pdf" in blob
    for draft in [str(v) for v in out.values()]:
        assert "€" not in draft


def test_api_rejects_empty_whitespace_and_oversized_input():
    client = registered("input@example.com")
    automation = client.post("/api/automations", json={"template_id": "quote_reply", "description": "Devis"}).json()
    aid = automation["id"]
    client.post(f"/api/automations/{aid}/answers", json={"answers": automation["answers"]})
    assert client.post(f"/api/automations/{aid}/test", json={"input_text": ""}).status_code == 422
    res = client.post(f"/api/automations/{aid}/test", json={"input_text": "   \n "})
    assert res.status_code == 422 and res.json()["detail"]["code"] == "empty_input"
    assert client.post(f"/api/automations/{aid}/test", json={"input_text": "a" * 20001}).status_code == 422


def test_catalog_labels_do_not_claim_reading_reference_content():
    client = registered("labels@example.com")
    blob = str(client.get("/api/catalog?lang=fr").json())
    assert "Consulter le document de référence" not in blob
    assert "Lire le document de référence" not in blob
    assert "Compare les pièces reçues" not in blob


# --------------------------------------------------------------------------- documents
def upload(client, name, content, mime):
    return client.post("/api/documents/upload", files={"file": (name, BytesIO(content), mime)})


PNG = (b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01\x08\x06\x00\x00\x00\x1f\x15\xc4\x89"
       b"\x00\x00\x00\rIDATx\x9cc\xf8\x0f\x00\x00\x01\x01\x00\x05\x18\xd8N\x00\x00\x00\x00IEND\xaeB`\x82")


def test_extension_must_match_detected_type():
    client = registered("doc@example.com")
    assert upload(client, "image.png", PNG, "image/png").status_code == 200
    res = upload(client, "facture.pdf", PNG, "application/pdf")
    assert res.status_code == 400
    assert upload(client, "facture.exe", b"MZ" + b"0" * 100, "application/octet-stream").status_code == 400


def test_analyze_without_ocr_reports_unavailable_and_documents_are_isolated():
    owner = registered("own@example.com")
    doc_id = upload(owner, "scan.pdf", b"%PDF-1.4\n" + b"0" * 100, "application/pdf").json()["id"]
    res = owner.post(f"/api/documents/analyze/{doc_id}")
    assert res.status_code == 503 and "aucune donnée" in res.json()["detail"].lower()
    intruder = registered("intrus@example.com")
    assert intruder.post(f"/api/documents/analyze/{doc_id}").status_code == 404
    assert intruder.delete(f"/api/documents/{doc_id}").status_code == 404


def test_document_field_parsing_is_cautious():
    from app.routes.documents import ALLOWED_FIELDS, DISCLAIMER, parse_field
    assert list(ALLOWED_FIELDS) == ["nom", "date_expiration", "devise", "montant"]
    name = parse_field("nom", "Nom : Hélène Ben Salah\nAdresse : 1 rue Exemple")
    assert name.value == "Hélène Ben Salah"
    plain_date = parse_field("date_expiration", "Facture du 12/01/2027")
    assert plain_date.value == "12/01/2027" and plain_date.needs_review is True
    labelled = parse_field("date_expiration", "Date d'expiration : 12/01/2028")
    assert labelled.needs_review is False
    amount = parse_field("montant", "Commande 42 cartons, total 1 250,00 EUR")
    assert amount.value == "1 250,00" and amount.needs_review is True
    assert parse_field("montant", "Commande 42 cartons").value is None
    assert parse_field("devise", "EUR ou USD").needs_review is True
    assert "authenticité" in DISCLAIMER and "conformité" in DISCLAIMER
