"""Order / shipment dossiers: CRUD, provenance, isolation, checklist, drafts, actions, CSV. Fictitious data only."""

import os

os.environ["JWT_SECRET"] = "test_secret"
os.environ["JWT_REFRESH_SECRET"] = "test_refresh_secret"
os.environ.setdefault("STORAGE_DIR", "./test_storage_dossiers")

import shutil
from datetime import datetime, timedelta, timezone
from io import BytesIO

import pytest
from fastapi.testclient import TestClient

from app import retention
from app.database import Base, SessionLocal, engine
from app.main import app
from app.models import PendingAction, User
from app.ocr import OCREngine, OCRUnavailableError, set_engine

SAMPLE = "Société Exemple Import demande un devis pour 500 kg de dattes, CIF Marseille, avant le 15/03/2027. Contact : achats@example.com"
DOCS_SAMPLE = "Pour l'expédition EXP-001, nous avons reçu la facture commerciale et la liste de colisage."
PDF = b"%PDF-1.4\n" + b"0" * 100


class NoOCR(OCREngine):
    def extract(self, path: str) -> str:
        raise OCRUnavailableError("OCR non configuré")


@pytest.fixture(autouse=True)
def setup_db():
    Base.metadata.create_all(bind=engine)
    yield
    set_engine(None)
    Base.metadata.drop_all(bind=engine)
    shutil.rmtree(os.environ["STORAGE_DIR"], ignore_errors=True)


def make_client(email="owner@example.com"):
    client = TestClient(app, headers={"Origin": "http://localhost:3000"})
    res = client.post("/api/auth/register", json={"email": email, "password": "correct horse battery staple", "business_sector": "exporter"})
    assert res.status_code == 200
    return client


def create(client, **fields):
    res = client.post("/api/dossiers", json={"kind": "order", "fields": fields})
    assert res.status_code == 200, res.text
    return res.json()


def upload(client, name="facture.pdf"):
    res = client.post("/api/documents/upload", files={"file": (name, BytesIO(PDF), "application/pdf")})
    assert res.status_code == 200, res.text
    return res.json()


def test_run(client, template="quote_reply", text=SAMPLE):
    automation = client.post("/api/automations", json={"template_id": template, "description": "test"}).json()
    client.post(f"/api/automations/{automation['id']}/answers", json={"answers": automation["answers"]})
    run = client.post(f"/api/automations/{automation['id']}/test", json={"input_text": text})
    assert run.status_code == 200, run.text
    return run.json()


test_run.__test__ = False  # helper, not a test


# --------------------------------------------------------------------------- CRUD and validation
def test_requires_authentication():
    client = TestClient(app, headers={"Origin": "http://localhost:3000"})
    assert client.get("/api/dossiers").status_code == 401
    assert client.post("/api/dossiers", json={}).status_code == 401


def test_create_with_no_information_is_allowed():
    client = make_client()
    dossier = create(client)
    assert dossier["status"] == "to_complete" and dossier["version"] == 1
    assert all(value is None for value in dossier["fields"].values())
    assert dossier["items"] == [] and dossier["field_meta"] == {}
    assert "reference" in dossier["empty_fields"]


def test_create_full_dossier_and_manual_provenance():
    client = make_client()
    res = client.post("/api/dossiers", json={
        "kind": "shipment", "status": "ready_for_review",
        "fields": {"reference": "CMD-2027-001", "client_name": "Société Fictive SARL", "order_date": "2027-01-10",
                   "incoterm": "fob", "incoterm_place": "Radès", "currency": "eur", "total_amount": "12 500,00",
                   "destination": "Marseille, France"},
        "items": [{"product": "Huile d'olive", "quantity": "1 000", "unit": "L", "unit_price": "4,50"}],
    })
    assert res.status_code == 200, res.text
    dossier = res.json()
    assert dossier["fields"]["incoterm"] == "FOB" and dossier["fields"]["currency"] == "EUR"
    assert dossier["fields"]["total_amount"] == "12500.00"
    assert dossier["items"][0]["quantity"] == "1000" and dossier["items"][0]["unit_price"] == "4.50"
    assert dossier["items"][0]["source"] == "manual"
    assert dossier["field_meta"]["reference"]["source"] == "manual"
    assert dossier["field_meta"]["reference"]["confirmed"] is True


@pytest.mark.parametrize("field,value,reason", [
    ("total_amount", "1,500", "ambiguous_number"),
    ("total_amount", "abc", "invalid_number"),
    ("order_date", "31/02/2027", "invalid_date"),
    ("incoterm", "XYZ", "unknown_incoterm"),
    ("currency", "€", "invalid_currency"),
])
def test_invalid_or_ambiguous_values_are_refused(field, value, reason):
    client = make_client()
    res = client.post("/api/dossiers", json={"fields": {field: value}})
    assert res.status_code == 422
    assert res.json()["detail"] == {"code": "invalid_field", "field": field, "reason": reason}


def test_unknown_status_and_field_refused():
    client = make_client()
    assert client.post("/api/dossiers", json={"status": "teleported"}).json()["detail"]["field"] == "status"
    assert client.post("/api/dossiers", json={"fields": {"password": "x"}}).status_code == 422


def test_update_stale_version_and_archive_rules():
    client = make_client()
    dossier = create(client, reference="CMD-1")
    did = dossier["id"]
    updated = client.patch(f"/api/dossiers/{did}", json={"version": 1, "fields": {"client_name": "Client Test"}, "status": "ready_to_ship"}).json()
    assert updated["version"] == 2 and updated["status"] == "ready_to_ship"
    stale = client.patch(f"/api/dossiers/{did}", json={"version": 1, "fields": {"reference": "X"}})
    assert stale.status_code == 409 and stale.json()["detail"]["code"] == "stale_version"
    # Clearing a field removes its provenance.
    cleared = client.patch(f"/api/dossiers/{did}", json={"version": 2, "fields": {"client_name": ""}}).json()
    assert cleared["fields"]["client_name"] is None and "client_name" not in cleared["field_meta"]
    # Delete requires archiving first; archived dossiers are read-only.
    assert client.delete(f"/api/dossiers/{did}").json()["detail"]["code"] == "archive_first"
    archived = client.post(f"/api/dossiers/{did}/archive").json()
    assert archived["archived_at"]
    assert client.patch(f"/api/dossiers/{did}", json={"version": archived["version"], "fields": {"reference": "Y"}}).json()["detail"]["code"] == "archived"
    assert client.get("/api/dossiers").json()["total"] == 0
    assert client.get("/api/dossiers?archived=true").json()["total"] == 1
    assert client.post(f"/api/dossiers/{did}/unarchive").json()["archived_at"] is None
    client.post(f"/api/dossiers/{did}/archive")
    assert client.delete(f"/api/dossiers/{did}").status_code == 200
    assert client.get(f"/api/dossiers/{did}").status_code == 404


def test_search_filters_and_pagination():
    client = make_client()
    for i in range(25):
        create(client, reference=f"CMD-{i:03d}", client_name="Alpha" if i % 2 else "Beta", destination="Lyon")
    page = client.get("/api/dossiers?page=2&page_size=10").json()
    assert page["total"] == 25 and len(page["items"]) == 10 and page["page"] == 2
    assert client.get("/api/dossiers?q=alpha").json()["total"] == 12
    assert client.get("/api/dossiers?q=CMD-00").json()["total"] == 10
    # LIKE wildcards typed by the user are literal.
    assert client.get("/api/dossiers?q=%25").json()["total"] == 0
    assert client.get("/api/dossiers?q=_").json()["total"] == 0
    assert client.get("/api/dossiers?status=to_complete").json()["total"] == 25
    assert client.get("/api/dossiers?status=bad").status_code == 422
    assert client.get("/api/dossiers?page_size=500").status_code == 422


# --------------------------------------------------------------------------- isolation
def test_isolation_between_users():
    alice = make_client("alice@example.com")
    bob = make_client("bob@example.com")
    dossier = create(alice, reference="SECRET-REF")
    did = dossier["id"]
    bob_doc = upload(bob, "bob.pdf")
    assert bob.get(f"/api/dossiers/{did}").status_code == 404
    assert bob.patch(f"/api/dossiers/{did}", json={"version": 1, "fields": {"reference": "pwned"}}).status_code == 404
    assert bob.post(f"/api/dossiers/{did}/archive").status_code == 404
    assert bob.delete(f"/api/dossiers/{did}").status_code == 404
    assert bob.get(f"/api/dossiers/{did}/drafts/clarification").status_code == 404
    assert bob.get("/api/dossiers?q=SECRET").json()["total"] == 0
    assert b"SECRET-REF" not in bob.get("/api/dossiers/export.csv").content
    # Alice cannot attach Bob's document, nor import Bob's run.
    res = alice.post(f"/api/dossiers/{did}/documents", json={"document_id": bob_doc["id"]})
    assert res.status_code == 404 and res.json()["detail"]["code"] == "document_not_found"
    bob_run = test_run(bob)
    assert alice.post("/api/dossiers/from-run", json={"run_id": bob_run["id"]}).status_code == 404
    assert alice.post(f"/api/dossiers/{did}/import-run", json={"run_id": bob_run["id"]}).status_code == 404
    # Actions of a dossier are not visible / actionable by another user.
    create_missing = alice.post(f"/api/dossiers/{did}/checklist", json={"doc_type": "packing_list"})
    assert create_missing.status_code == 200
    action = alice.post(f"/api/dossiers/{did}/actions", json={"kind": "missing_documents"}).json()
    assert bob.get("/api/actions?status=all").json() == []
    assert bob.post(f"/api/actions/{action['id']}/approve").status_code == 404
    assert bob.patch(f"/api/actions/{action['id']}", json={"body": "x"}).status_code == 404
    assert bob.post(f"/api/actions/{action['id']}/complete").status_code == 404


# --------------------------------------------------------------------------- import from analysed text
def test_from_run_never_invents_values():
    client = make_client()
    run = test_run(client)
    dossier = client.post("/api/dossiers/from-run", json={"run_id": run["id"]}).json()
    fields, meta = dossier["fields"], dossier["field_meta"]
    assert fields["client_name"] == "Exemple Import" and meta["client_name"]["source"] == "text"
    assert fields["incoterm"] == "CIF" and fields["incoterm_place"] == "Marseille"
    assert fields["requested_date"] == "2027-03-15"
    # Not in the text: nothing invented.
    assert fields["currency"] is None and fields["total_amount"] is None and fields["reference"] is None
    assert dossier["items"][0]["unit_price"] is None
    assert dossier["items"][0]["needs_review"] is True
    assert all(entry["confirmed"] is False for entry in meta.values())
    assert "client_name" in dossier["fields_to_review"] and "items" in dossier["fields_to_review"]
    assert client.get("/api/dossiers?review=true").json()["total"] == 1


def test_ambiguous_date_from_text_is_not_turned_into_certainty():
    client = make_client()
    run = test_run(client, text="Demande de devis : 200 kg de dattes, FOB Radès, livraison le 05/06/2027. Contact : test@example.com")
    dossier = client.post("/api/dossiers/from-run", json={"run_id": run["id"]}).json()
    assert dossier["fields"]["requested_date"] is None
    assert dossier["field_meta"]["requested_date"]["needs_review"] is True
    # The raw text is kept as a candidate for the user to decide (day/month order unknown).
    assert dossier["field_meta"]["requested_date"]["candidates"] == ["05/06/2027"]


def test_confirm_and_correct_text_values():
    client = make_client()
    run = test_run(client)
    dossier = client.post("/api/dossiers/from-run", json={"run_id": run["id"]}).json()
    did = dossier["id"]
    confirmed = client.post(f"/api/dossiers/{did}/confirm", json={"version": 1, "fields": ["client_name", "items"]}).json()
    assert confirmed["field_meta"]["client_name"]["confirmed"] is True
    assert confirmed["field_meta"]["client_name"]["source"] == "text"
    assert confirmed["fields_to_review"] == []
    corrected = client.patch(f"/api/dossiers/{did}", json={"version": confirmed["version"], "fields": {"client_name": "Exemple Import SA"}}).json()
    assert corrected["field_meta"]["client_name"]["source"] == "manual"
    # Cannot confirm an empty field.
    res = client.post(f"/api/dossiers/{did}/confirm", json={"version": corrected["version"], "fields": ["currency"]})
    assert res.status_code == 422


def test_import_run_fills_only_empty_fields_and_reports_conflicts():
    client = make_client()
    dossier = create(client, client_name="Client Saisi")
    run = test_run(client)
    result = client.post(f"/api/dossiers/{dossier['id']}/import-run", json={"run_id": run["id"]}).json()
    assert result["dossier"]["fields"]["client_name"] == "Client Saisi"
    assert result["dossier"]["field_meta"]["client_name"]["source"] == "manual"
    assert {"field": "client_name", "current": "Client Saisi", "found": "Exemple Import"} in result["conflicts"]
    assert "incoterm" in result["filled"]


def test_checklist_from_missing_documents_run_is_indicative():
    client = make_client()
    run = test_run(client, template="missing_documents", text=DOCS_SAMPLE)
    dossier = client.post("/api/dossiers/from-run", json={"run_id": run["id"]}).json()
    by_type = {item["doc_type"]: item for item in dossier["checklist"]}
    assert by_type["commercial_invoice"]["status"] == "present" and by_type["commercial_invoice"]["source"] == "text"
    assert by_type["certificate_of_origin"]["status"] == "missing"
    # A manual decision replaces the indicative status and is never overwritten by a later import.
    item = by_type["certificate_of_origin"]
    updated = client.patch(f"/api/dossiers/{dossier['id']}/checklist/{item['id']}", json={"status": "to_confirm"}).json()
    item = next(i for i in updated["checklist"] if i["id"] == item["id"])
    assert item["source"] == "manual" and item["status"] == "to_confirm"
    again = client.post(f"/api/dossiers/{dossier['id']}/import-run", json={"run_id": run["id"]}).json()
    assert next(i for i in again["dossier"]["checklist"] if i["id"] == item["id"])["status"] == "to_confirm"


# --------------------------------------------------------------------------- documents
def test_documents_attach_detach_and_status(monkeypatch):
    client = make_client()
    dossier = create(client, reference="CMD-DOC")
    did = dossier["id"]
    doc = upload(client)
    assert doc["analysis_status"] == "not_analyzed" and doc["uploaded_at"]
    attached = client.post(f"/api/dossiers/{did}/documents", json={"document_id": doc["id"]}).json()
    assert attached["documents"][0]["filename"] == "facture.pdf" and attached["documents"][0]["size"] == len(PDF)
    # Attaching twice is idempotent.
    assert len(client.post(f"/api/dossiers/{did}/documents", json={"document_id": doc["id"]}).json()["documents"]) == 1
    listed = client.get("/api/documents/").json()
    assert listed[0]["dossier_ids"] == [did]
    # Without OCR the analysis is recorded as unavailable, not as a success.
    set_engine(NoOCR())
    assert client.post(f"/api/documents/analyze/{doc['id']}").status_code == 503
    assert client.get("/api/documents/").json()[0]["analysis_status"] == "unavailable"
    # Link a checklist item to the document, then use it as the source of a field.
    with_item = client.post(f"/api/dossiers/{did}/checklist", json={"doc_type": "commercial_invoice", "status": "present"}).json()
    item_id = with_item["checklist"][0]["id"]
    client.patch(f"/api/dossiers/{did}/checklist/{item_id}", json={"document_id": doc["id"]})
    current = client.get(f"/api/dossiers/{did}").json()
    sourced = client.patch(f"/api/dossiers/{did}", json={"version": current["version"], "fields": {"total_amount": "980.50"}, "document_sources": {"total_amount": doc["id"]}}).json()
    assert sourced["field_meta"]["total_amount"] == {**sourced["field_meta"]["total_amount"], "source": "document", "document_id": doc["id"]}
    detached = client.delete(f"/api/dossiers/{did}/documents/{doc['id']}").json()
    assert detached["documents"] == [] and detached["checklist"][0]["document_id"] is None
    assert detached["field_meta"]["total_amount"]["source"] == "manual"
    # The file itself is still in the library after detaching.
    assert len(client.get("/api/documents/").json()) == 1
    # A source document must be linked to the dossier.
    res = client.patch(f"/api/dossiers/{did}", json={"version": detached["version"], "fields": {"currency": "EUR"}, "document_sources": {"currency": doc["id"]}})
    assert res.json()["detail"]["reason"] == "document_not_linked"


def test_deleting_a_document_removes_its_links():
    client = make_client()
    did = create(client)["id"]
    doc = upload(client)
    client.post(f"/api/dossiers/{did}/documents", json={"document_id": doc["id"]})
    assert client.delete(f"/api/documents/{doc['id']}").status_code == 200
    assert client.get(f"/api/dossiers/{did}").json()["documents"] == []


# --------------------------------------------------------------------------- checklist, drafts, actions
def test_checklist_crud_and_limits():
    client = make_client()
    did = create(client)["id"]
    preset = client.post(f"/api/dossiers/{did}/checklist/preset", json={"doc_types": ["commercial_invoice", "packing_list", "commercial_invoice"]}).json()
    assert [i["doc_type"] for i in preset["checklist"]] == ["commercial_invoice", "packing_list"]
    assert all(i["status"] == "missing" for i in preset["checklist"])
    custom = client.post(f"/api/dossiers/{did}/checklist", json={"label": "Photo des palettes", "status": "to_confirm"}).json()
    assert custom["checklist_open"] == 3
    assert client.post(f"/api/dossiers/{did}/checklist", json={"label": "  "}).status_code == 422
    assert client.post(f"/api/dossiers/{did}/checklist", json={"label": "x", "status": "maybe"}).status_code == 422
    item_id = custom["checklist"][0]["id"]
    assert client.delete(f"/api/dossiers/{did}/checklist/{item_id}").status_code == 200
    assert client.delete(f"/api/dossiers/{did}/checklist/{item_id}").status_code == 404


def test_drafts_use_corrected_data_and_never_send():
    client = make_client()
    dossier = create(client, reference="CMD-77", client_name="Client Fictif", client_contact="achats@example.com")
    did = dossier["id"]
    assert client.get(f"/api/dossiers/{did}/drafts/missing_documents").json()["detail"]["code"] == "nothing_to_draft"
    client.post(f"/api/dossiers/{did}/checklist", json={"doc_type": "certificate_of_origin"})
    draft = client.get(f"/api/dossiers/{did}/drafts/missing_documents?language=en").json()
    assert draft["to"] == "achats@example.com" and "CMD-77" in draft["subject"] and "Certificate of origin" in draft["body"]
    clar = client.get(f"/api/dossiers/{did}/drafts/clarification").json()
    assert "Incoterm" in clar["body"]
    current = client.get(f"/api/dossiers/{did}").json()
    client.patch(f"/api/dossiers/{did}", json={"version": current["version"], "fields": {"reference": "CMD-78"}})
    action = client.post(f"/api/dossiers/{did}/actions", json={"kind": "missing_documents"}).json()
    assert "CMD-78" in action["payload"]["subject"]
    assert action["state"] == "to_validate" and action["dossier_id"] == did and action["duplicate"] is False
    again = client.post(f"/api/dossiers/{did}/actions", json={"kind": "missing_documents"}).json()
    assert again["duplicate"] is True and again["id"] == action["id"]
    assert client.post(f"/api/dossiers/{did}/actions", json={"kind": "missing_documents", "to": "pas-un-email"}).status_code == 422

    # Edit while pending, approve: it stays "to do" — nothing is sent.
    edited = client.patch(f"/api/actions/{action['id']}", json={"body": "Bonjour, texte corrigé."}).json()
    assert edited["payload"]["body"] == "Bonjour, texte corrigé."
    approved = client.post(f"/api/actions/{action['id']}/approve").json()
    assert approved["state"] == "approved_todo" and approved["execution"] == "manual_required" and approved["done_at"] is None
    assert client.patch(f"/api/actions/{action['id']}", json={"body": "x"}).json()["detail"]["code"] == "already_decided"
    assert [a["id"] for a in client.get("/api/actions?status=todo").json()] == [action["id"]]
    done = client.post(f"/api/actions/{action['id']}/complete").json()
    assert done["state"] == "done_manually" and done["done_at"] and done["done_by"] == "owner@example.com"
    assert client.post(f"/api/actions/{action['id']}/complete").json()["detail"]["code"] == "already_done"
    assert [a["id"] for a in client.get("/api/actions?status=done").json()] == [action["id"]]
    assert client.get("/api/actions?status=todo").json() == []
    # The state "executed automatically" is never produced: no connector exists.
    assert all(a["state"] != "executed_automatically" for a in client.get("/api/actions?status=all").json())


def test_complete_requires_approval_and_outdated_flag():
    client = make_client()
    did = create(client, reference="R1")["id"]
    client.post(f"/api/dossiers/{did}/checklist", json={"doc_type": "eur1"})
    action = client.post(f"/api/dossiers/{did}/actions", json={"kind": "missing_documents"}).json()
    assert client.post(f"/api/actions/{action['id']}/complete").json()["detail"]["code"] == "not_approved_action"
    client.post(f"/api/actions/{action['id']}/reject")
    assert client.post(f"/api/actions/{action['id']}/complete").json()["detail"]["code"] == "not_approved_action"
    second = client.post(f"/api/dossiers/{did}/actions", json={"kind": "missing_documents"}).json()
    current = client.get(f"/api/dossiers/{did}").json()
    client.patch(f"/api/dossiers/{did}", json={"version": current["version"], "fields": {"reference": "R2"}})
    listed = client.get(f"/api/actions?status=pending&dossier_id={did}").json()
    assert listed[0]["id"] == second["id"] and listed[0]["dossier_outdated"] is True and listed[0]["dossier_reference"] == "R2"


def test_retention_keeps_approved_actions_still_to_do(monkeypatch):
    monkeypatch.setenv("RETENTION_DAYS", "30")
    client = make_client()
    did = create(client, reference="RET")["id"]
    client.post(f"/api/dossiers/{did}/checklist", json={"doc_type": "eur1"})
    ids = []
    for body in ("A", "B", "C"):
        ids.append(client.post(f"/api/dossiers/{did}/actions", json={"kind": "missing_documents", "body": body}).json()["id"])
    todo, done, rejected = ids
    client.post(f"/api/actions/{todo}/approve")
    client.post(f"/api/actions/{done}/approve")
    client.post(f"/api/actions/{done}/complete")
    client.post(f"/api/actions/{rejected}/reject")
    db = SessionLocal()
    old = datetime.now(timezone.utc) - timedelta(days=40)
    db.query(PendingAction).update({PendingAction.decided_at: old, PendingAction.created_at: old})
    db.commit()
    user_id = db.query(User).filter(User.email == "owner@example.com").one().id
    retention.purge_expired(db, user_id=user_id)
    assert {a.id for a in db.query(PendingAction).all()} == {todo}
    db.close()
    assert client.get(f"/api/dossiers/{did}").status_code == 200  # dossiers are never purged


# --------------------------------------------------------------------------- CSV export
def test_csv_export_accents_arabic_columns_and_injection():
    client = make_client()
    create(client, reference="=HYPERLINK(\"http://x\")", client_name="Société Générale d'Export", destination="الجزائر", total_amount="1500.5", currency="EUR")
    preview = client.get("/api/dossiers/export/preview?columns=reference,client_name,destination").json()
    assert [c["key"] for c in preview["columns"]] == ["reference", "client_name", "destination"]
    assert preview["total"] == 1 and preview["rows"][0][1] == "Société Générale d'Export"
    res = client.get("/api/dossiers/export.csv?columns=reference,client_name,destination,total_amount&separator=;")
    assert res.status_code == 200
    assert res.headers["content-type"].startswith("text/csv")
    assert "attachment" in res.headers["content-disposition"]
    assert res.content.startswith(b"\xef\xbb\xbf")
    text = res.content.decode("utf-8-sig")
    lines = text.strip().splitlines()
    assert lines[0] == "Référence de commande;Client;Destination;Montant total"
    assert "Société Générale d'Export" in text and "الجزائر" in text
    assert "'=HYPERLINK" in text  # formula neutralised
    assert "1500.5" in text
    assert client.get("/api/dossiers/export.csv?columns=reference,password").status_code == 422
    assert client.get("/api/dossiers/export.csv?separator=|").status_code == 422
    en = client.get("/api/dossiers/export.csv?columns=status&lang=en").content.decode("utf-8-sig")
    assert en.splitlines()[0] == "Status" and "To complete" in en
