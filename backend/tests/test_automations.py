import os

os.environ["JWT_SECRET"] = "test_secret"
os.environ["JWT_REFRESH_SECRET"] = "test_refresh_secret"

import pytest
from fastapi.testclient import TestClient

from app.database import Base, engine
from app.main import app

SAMPLE = "Société Exemple Import demande un devis pour 500 kg de dattes, CIF Marseille, avant le 15/03/2027. Contact : achats@example.com"


@pytest.fixture(autouse=True)
def setup_db():
    Base.metadata.create_all(bind=engine)
    yield
    Base.metadata.drop_all(bind=engine)


def make_client(email="owner@example.com", sector="exporter"):
    client = TestClient(app, headers={"Origin": "http://localhost:3000"})
    body = {"email": email, "password": "correct horse battery staple"}
    if sector:
        body["business_sector"] = sector
    assert client.post("/api/auth/register", json=body).status_code == 200
    return client


def create_ready(client, mode=None):
    automation = client.post("/api/automations", json={"template_id": "quote_reply", "description": "Répondre aux demandes de devis"}).json()
    aid = automation["id"]
    defaults = automation["answers"]
    assert client.post(f"/api/automations/{aid}/answers", json={"answers": defaults}).status_code == 200
    assert client.post(f"/api/automations/{aid}/test", json={"input_text": SAMPLE}).status_code == 200
    assert client.post(f"/api/automations/{aid}/approve").status_code == 200
    return aid


def test_requires_authentication():
    client = TestClient(app, headers={"Origin": "http://localhost:3000"})
    assert client.get("/api/automations").status_code == 401
    assert client.get("/api/actions").status_code == 401


def test_register_rejects_unknown_sector():
    client = TestClient(app, headers={"Origin": "http://localhost:3000"})
    res = client.post("/api/auth/register", json={"email": "x@example.com", "password": "correct horse battery staple", "business_sector": "casino"})
    assert res.status_code == 400


def test_catalog_and_profile():
    client = make_client(sector=None)
    catalog = client.get("/api/catalog?lang=ar").json()
    exporter = next(s for s in catalog["sectors"] if s["id"] == "exporter")
    assert exporter["label"] == "مؤسسة مصدّرة"
    assert len(exporter["templates"]) == 3
    assert client.get("/api/profile").json()["business_sector"] is None
    # Creating an automation requires a sector.
    assert client.post("/api/automations", json={"template_id": "quote_reply", "description": "devis"}).json()["detail"]["code"] == "sector_required"
    assert client.post("/api/profile/sector", json={"business_sector": "nope"}).status_code == 400
    assert client.post("/api/profile/sector", json={"business_sector": "exporter"}).status_code == 200
    assert client.get("/api/profile").json()["business_sector"] == "exporter"


def test_match_endpoint():
    client = make_client()
    res = client.post("/api/automations/match", json={"description": "Quand je reçois une demande de devis, prépare une réponse"}).json()
    assert res["status"] == "matched" and res["template"]["id"] == "quote_reply"
    out = client.post("/api/automations/match", json={"description": "Gère ma comptabilité et mes impôts"}).json()
    assert out["status"] == "out_of_scope"


def test_template_must_match_sector():
    client = make_client(sector="law_firm")
    res = client.post("/api/automations", json={"template_id": "quote_reply", "description": "devis"})
    assert res.status_code == 400 and res.json()["detail"]["code"] == "template_not_for_sector"


def test_full_lifecycle_with_human_approval():
    client = make_client()
    aid = create_ready(client)
    detail = client.get(f"/api/automations/{aid}").json()
    assert detail["status"] == "approved" and detail["test_is_current"]
    assert detail["activation_blockers"] == []

    # Test runs never queue actions.
    assert client.get("/api/actions").json() == []

    assert client.post(f"/api/automations/{aid}/activate").json()["status"] == "active"
    run = client.post(f"/api/automations/{aid}/runs", json={"input_text": SAMPLE})
    assert run.status_code == 200
    actions = client.get("/api/actions").json()
    assert {a["type"] for a in actions} == {"send_email", "update_record"}
    assert all(a["status"] == "pending" for a in actions)

    email_action = next(a for a in actions if a["type"] == "send_email")
    approved = client.post(f"/api/actions/{email_action['id']}/approve").json()
    assert approved["status"] == "approved"
    assert approved["execution"] == "manual_required"  # nothing is sent without an integration
    assert client.post(f"/api/actions/{email_action['id']}/approve").status_code == 409
    other = next(a for a in actions if a["type"] == "update_record")
    assert client.post(f"/api/actions/{other['id']}/reject").json()["status"] == "rejected"

    history = [entry["action"] for entry in client.get("/api/activity").json()]
    for expected in ("automation.created", "automation.tested", "automation.approved", "automation.activated", "automation.run", "action.approved", "action.rejected"):
        assert expected in history


def test_cannot_approve_without_current_test():
    client = make_client()
    automation = client.post("/api/automations", json={"template_id": "quote_reply", "description": "devis"}).json()
    aid = automation["id"]
    client.post(f"/api/automations/{aid}/answers", json={"answers": automation["answers"]})
    assert client.post(f"/api/automations/{aid}/approve").json()["detail"]["code"] == "not_tested"
    client.post(f"/api/automations/{aid}/test", json={"input_text": SAMPLE})
    # Changing the configuration invalidates the previous test.
    client.post(f"/api/automations/{aid}/answers", json={"answers": {**automation["answers"], "reply_language": "en"}})
    assert client.post(f"/api/automations/{aid}/approve").json()["detail"]["code"] == "not_tested"
    assert client.post(f"/api/automations/{aid}/activate").status_code == 409


def test_invalid_answers_return_field_code():
    client = make_client()
    automation = client.post("/api/automations", json={"template_id": "quote_reply", "description": "devis"}).json()
    res = client.post(f"/api/automations/{automation['id']}/answers", json={"answers": {**automation["answers"], "fields": []}})
    assert res.status_code == 422
    assert res.json()["detail"] == {"code": "invalid_answer", "field": "fields", "reason": "required"}


def test_scheduled_and_event_modes_need_integrations():
    client = make_client()
    aid = create_ready(client)
    res = client.post(f"/api/automations/{aid}/trigger", json={"mode": "scheduled", "schedule": {"frequency": "weekdays", "time": "08:00"}})
    assert res.status_code == 200
    assert res.json()["missing_integrations"][0]["id"] == "email"
    activate = client.post(f"/api/automations/{aid}/activate")
    assert activate.status_code == 409 and activate.json()["detail"]["code"] == "integration_required"
    assert client.post(f"/api/automations/{aid}/trigger", json={"mode": "event", "event": "new_email"}).status_code == 200
    assert client.post(f"/api/automations/{aid}/activate").status_code == 409
    assert client.post(f"/api/automations/{aid}/trigger", json={"mode": "event", "event": "unknown"}).status_code == 422


def test_pause_resume_and_kill_switch():
    client = make_client()
    aid = create_ready(client)
    client.post(f"/api/automations/{aid}/activate")
    # Configuration is locked while active.
    assert client.post(f"/api/automations/{aid}/trigger", json={"mode": "on_demand"}).json()["detail"]["code"] == "pause_first"
    assert client.post(f"/api/automations/{aid}/pause").json()["status"] == "paused"
    assert client.post(f"/api/automations/{aid}/runs", json={"input_text": SAMPLE}).json()["detail"]["code"] == "not_active"
    assert client.post(f"/api/automations/{aid}/activate").json()["status"] == "active"
    assert client.post("/api/automations/pause-all").json() == {"paused": 1}
    assert client.get(f"/api/automations/{aid}").json()["status"] == "paused"


def test_users_cannot_see_each_other():
    owner = make_client()
    aid = create_ready(owner)
    owner.post(f"/api/automations/{aid}/activate")
    owner.post(f"/api/automations/{aid}/runs", json={"input_text": SAMPLE})
    action_id = owner.get("/api/actions").json()[0]["id"]

    intruder = make_client(email="other@example.com")
    assert intruder.get(f"/api/automations/{aid}").status_code == 404
    assert intruder.post(f"/api/automations/{aid}/pause").status_code == 404
    assert intruder.post(f"/api/actions/{action_id}/approve").status_code == 404
    assert intruder.get("/api/actions").json() == []
    assert intruder.delete(f"/api/automations/{aid}").status_code == 404


def test_delete_removes_runs_and_actions():
    client = make_client()
    aid = create_ready(client)
    client.post(f"/api/automations/{aid}/activate")
    client.post(f"/api/automations/{aid}/runs", json={"input_text": SAMPLE})
    assert client.delete(f"/api/automations/{aid}").status_code == 200
    assert client.get(f"/api/automations/{aid}").status_code == 404
    assert client.get("/api/actions?status=all").json() == []


def test_input_size_is_limited():
    client = make_client()
    automation = client.post("/api/automations", json={"template_id": "quote_reply", "description": "devis"}).json()
    client.post(f"/api/automations/{automation['id']}/answers", json={"answers": automation["answers"]})
    res = client.post(f"/api/automations/{automation['id']}/test", json={"input_text": "x" * 20_001})
    assert res.status_code == 422
