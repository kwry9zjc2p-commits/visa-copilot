import os
os.environ["JWT_SECRET"]="test_secret"
os.environ["JWT_REFRESH_SECRET"]="test_refresh_secret"
from fastapi.testclient import TestClient
from app.main import app
from app.database import Base,engine
import pytest

@pytest.fixture(scope="function",autouse=True)
def setup_db():
    Base.metadata.create_all(bind=engine)
    yield
    Base.metadata.drop_all(bind=engine)

@pytest.fixture
def client():
    return TestClient(app)

def create_app(client):
    client.post("/api/auth/register",json={"email":"a@b.com","password":"Pass1234"})
    res=client.post("/api/visas/",json={"nationality":"Tunisian","destination":"France","visa_type":"short_stay","purpose":"tourism"})
    return res.json()["id"]

def test_consent_required_before_review(client):
    app_id=create_app(client)
    res=client.post("/api/review/request",json={"application_id":app_id})
    assert res.status_code==403

def test_review_after_consent(client):
    app_id=create_app(client)
    client.post("/api/review/consent",json={"application_id":app_id,"scope":"document_sharing","granted":True})
    res=client.post("/api/review/request",json={"application_id":app_id})
    assert res.status_code==200
    assert "garantit aucun résultat" in res.json()["disclaimer"]

def test_consent_timestamp_is_persisted(client):
    app_id=create_app(client)
    res=client.post("/api/review/consent",json={"application_id":app_id,"scope":"document_sharing","granted":True})
    assert res.status_code==200
    from app.database import SessionLocal
    from app.models import Consent
    db=SessionLocal()
    consent=db.query(Consent).filter(Consent.application_id==app_id).first()
    assert consent is not None
    assert consent.granted is True
    assert consent.granted_at is not None
    db.close()

def test_review_disclaimer_no_legal_advice(client):
    app_id=create_app(client)
    client.post("/api/review/consent",json={"application_id":app_id,"scope":"document_sharing","granted":True})
    res=client.post("/api/review/request",json={"application_id":app_id})
    assert "conseil juridique" in res.json()["disclaimer"]

def test_admin_assign_review(client):
    app_id=create_app(client)
    client.post("/api/review/consent",json={"application_id":app_id,"scope":"document_sharing","granted":True})
    res=client.post("/api/review/request",json={"application_id":app_id})
    review_id=res.json()["id"]
    # Promote to admin
    from app.database import SessionLocal
    from app.models import User
    db=SessionLocal()
    u=db.query(User).filter(User.email=="a@b.com").first()
    u.is_admin=True
    db.commit();db.close()
    client.post("/api/auth/login",data={"username":"a@b.com","password":"Pass1234"})
    res=client.post(f"/api/review/{review_id}/assign")
    assert res.status_code==200
    assert res.json()["status"]=="in_progress"

def test_audit_log_recorded(client):
    app_id=create_app(client)
    client.post("/api/review/consent",json={"application_id":app_id,"scope":"document_sharing","granted":True})
    client.post("/api/review/request",json={"application_id":app_id})
    from app.database import SessionLocal
    from app.models import AuditLog
    db=SessionLocal()
    logs=db.query(AuditLog).all()
    db.close()
    assert len(logs)>0
