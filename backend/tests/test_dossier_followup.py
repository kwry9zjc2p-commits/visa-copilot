"""Export order follow-up: progress statuses, pasted text, follow-up tracking. Fictitious data only."""

import os

os.environ["JWT_SECRET"] = "test_secret"
os.environ["JWT_REFRESH_SECRET"] = "test_refresh_secret"
os.environ.setdefault("STORAGE_DIR", "./test_storage_followup")

import shutil

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text

from app import dossiers as rules
from app.database import Base, engine
from app.main import app, run_light_migrations

ORDER_TEXT = (
    "Bonjour, veuillez trouver notre commande n° PO-2027-042 de la société Exemple Import SARL. "
    "500 kg — dattes Deglet Nour, CIF Marseille, livraison avant le 15/03/2027. Contact : achats@example.com"
)


@pytest.fixture(autouse=True)
def setup_db():
    Base.metadata.create_all(bind=engine)
    yield
    Base.metadata.drop_all(bind=engine)
    shutil.rmtree(os.environ["STORAGE_DIR"], ignore_errors=True)


def make_client(email="exporter@example.com"):
    client = TestClient(app, headers={"Origin": "http://localhost:3000"})
    assert client.post("/api/auth/register", json={"email": email, "password": "correct horse battery staple", "business_sector": "exporter"}).status_code == 200
    return client


# --------------------------------------------------------------------------- statuses
def test_new_dossier_starts_to_complete_and_accepts_progress_statuses():
    client = make_client()
    dossier = client.post("/api/dossiers", json={"fields": {"reference": "CMD-1"}}).json()
    assert dossier["status"] == "to_complete"
    version = dossier["version"]
    for status in ("ready_for_review", "waiting_customer", "ready_to_ship", "shipped"):
        res = client.patch(f"/api/dossiers/{dossier['id']}", json={"version": version, "status": status})
        assert res.status_code == 200 and res.json()["status"] == status
        version = res.json()["version"]
    assert client.patch(f"/api/dossiers/{dossier['id']}", json={"version": version, "status": "open"}).status_code == 422
    listed = client.get("/api/dossiers?status=shipped").json()
    assert listed["total"] == 1


def test_suggested_status_is_only_a_hint():
    client = make_client()
    dossier = client.post("/api/dossiers", json={"fields": {"reference": "CMD-2", "client_name": "Client Fictif"}}).json()
    assert dossier["suggested_status"] is None  # empty checklist: stays "to complete"
    dossier = client.post(f"/api/dossiers/{dossier['id']}/checklist", json={"label": "Facture commerciale", "status": "present"}).json()
    assert dossier["suggested_status"] == "ready_for_review"
    assert dossier["status"] == "to_complete"  # never changed automatically
    client.post(f"/api/dossiers/{dossier['id']}/checklist", json={"label": "Certificat d'origine", "status": "missing"})
    assert client.get(f"/api/dossiers/{dossier['id']}").json()["suggested_status"] is None


def test_suggest_status_rules():
    present = [{"status": "present"}]
    assert rules.suggest_status("ready_for_review", [{"status": "missing"}], [], []) == "to_complete"
    assert rules.suggest_status("to_complete", present, [], ["client_name"]) is None
    assert rules.suggest_status("waiting_customer", present, [], []) is None
    assert rules.suggest_status("shipped", [], [], []) is None


def test_legacy_statuses_are_migrated(tmp_path):
    db_engine = create_engine(f"sqlite:///{tmp_path / 'old.db'}")
    Base.metadata.create_all(bind=db_engine)
    with db_engine.begin() as connection:
        connection.execute(text("INSERT INTO users (id, email, hashed_password) VALUES (1, 'old@example.com', 'x')"))
        for status in ("open", "in_preparation", "shipped"):
            connection.execute(text("INSERT INTO dossiers (user_id, kind, status, version) VALUES (1, 'order', :s, 1)"), {"s": status})
    run_light_migrations(db_engine)
    run_light_migrations(db_engine)  # idempotent
    with db_engine.connect() as connection:
        statuses = [row[0] for row in connection.execute(text("SELECT status FROM dossiers ORDER BY id"))]
    assert statuses == ["to_complete", "to_complete", "shipped"]


# --------------------------------------------------------------------------- pasted text
def test_create_from_pasted_text_marks_every_value_to_check():
    client = make_client()
    res = client.post("/api/dossiers/from-text", json={"text": ORDER_TEXT})
    assert res.status_code == 200, res.text
    dossier = res.json()["dossier"]
    assert dossier["status"] == "to_complete"
    assert dossier["fields"]["reference"] == "PO-2027-042"
    assert dossier["fields"]["client_contact"] == "achats@example.com"
    assert dossier["fields"]["incoterm"] == "CIF"
    assert dossier["field_meta"]["reference"]["source"] == "text"
    assert dossier["field_meta"]["reference"]["confirmed"] is False
    assert "reference" in dossier["fields_to_review"]
    assert all(item["needs_review"] for item in dossier["items"])
    assert dossier["source_run_id"] is None
    assert dossier["fields"]["total_amount"] is None  # no amount in the text: nothing invented


def test_pasted_text_without_order_data_creates_nothing():
    client = make_client()
    res = client.post("/api/dossiers/from-text", json={"text": "Bonjour, merci pour votre message."})
    assert res.status_code == 422 and res.json()["detail"]["code"] == "nothing_to_import"
    assert client.get("/api/dossiers").json()["total"] == 0


def test_import_text_fills_only_empty_fields_and_reports_conflicts():
    client = make_client()
    dossier = client.post("/api/dossiers", json={"fields": {"reference": "CMD-MANUELLE"}}).json()
    res = client.post(f"/api/dossiers/{dossier['id']}/import-text", json={"text": ORDER_TEXT})
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["dossier"]["fields"]["reference"] == "CMD-MANUELLE"
    assert body["dossier"]["field_meta"]["reference"]["source"] == "manual"
    assert {"field": "reference", "current": "CMD-MANUELLE", "found": "PO-2027-042"} in body["conflicts"]
    assert "client_contact" in body["filled"]


def test_pasted_text_limits_and_isolation():
    client = make_client()
    assert client.post("/api/dossiers/from-text", json={"text": ""}).status_code == 422
    assert client.post("/api/dossiers/from-text", json={"text": "a" * (rules.MAX_PASTED_CHARS + 1)}).status_code == 422
    dossier = client.post("/api/dossiers", json={}).json()
    other = make_client("other@example.com")
    assert other.post(f"/api/dossiers/{dossier['id']}/import-text", json={"text": ORDER_TEXT}).status_code == 404


# --------------------------------------------------------------------------- follow-ups
def test_follow_up_counts_reflect_only_what_the_user_declared():
    client = make_client()
    dossier = client.post("/api/dossiers", json={"fields": {"reference": "CMD-3", "client_contact": "client@example.com"}}).json()
    dossier = client.post(f"/api/dossiers/{dossier['id']}/checklist", json={"label": "Certificat d'origine", "status": "missing"}).json()
    assert dossier["follow_ups"] == {"pending": 0, "to_send": 0, "done": 0, "last_done_at": None}
    action = client.post(f"/api/dossiers/{dossier['id']}/actions", json={"kind": "missing_documents", "language": "fr"}).json()
    assert client.get(f"/api/dossiers/{dossier['id']}").json()["follow_ups"]["pending"] == 1
    approved = client.post(f"/api/actions/{action['id']}/approve")
    assert approved.status_code == 200
    data = client.get(f"/api/dossiers/{dossier['id']}").json()
    assert data["follow_ups"]["to_send"] == 1 and data["follow_ups"]["done"] == 0  # approval sends nothing
    assert client.post(f"/api/actions/{action['id']}/complete").status_code == 200
    data = client.get(f"/api/dossiers/{dossier['id']}").json()
    assert data["follow_ups"]["done"] == 1 and data["follow_ups"]["last_done_at"]
    assert data["status"] == "to_complete"  # waiting for the customer is the user's decision
    listed = client.get("/api/dossiers").json()["items"][0]
    assert listed["follow_ups"]["done"] == 1
