import os
os.environ["JWT_SECRET"]="test_secret"
os.environ["JWT_REFRESH_SECRET"]="test_refresh_secret"
from fastapi.testclient import TestClient
from app.main import app
from app.database import Base,engine
import pytest
from datetime import datetime,timedelta

@pytest.fixture(scope="function",autouse=True)
def setup_db():
    Base.metadata.create_all(bind=engine)
    yield
    Base.metadata.drop_all(bind=engine)

@pytest.fixture
def client():
    return TestClient(app)

def create_app(client,email="a@b.com"):
    client.post("/api/auth/register",json={"email":email,"password":"Pass1234"})
    res=client.post("/api/visas/",json={"nationality":"Tunisian","destination":"France","visa_type":"short_stay","purpose":"tourism"})
    return res.json()["id"]

def test_create_application_persists_duration_and_residence(client):
    client.post("/api/auth/register",json={"email":"a@b.com","password":"Pass1234"})
    response=client.post("/api/visas/",json={"nationality":"Tunisian","destination":"France","visa_type":"short_stay","purpose":"tourism","duration":"15 days","residence_country":"Tunisia"})
    assert response.status_code==200
    assert response.json()["duration"]=="15 days"
    assert response.json()["residence_country"]=="Tunisia"

def test_checklist_unsupported_combination(client):
    app_id=create_app(client)
    res=client.get(f"/api/visas/checklist?application_id={app_id}")
    assert res.status_code==200
    assert res.json()["status"]=="unsupported_combination"

def test_checklist_with_active_rule(client):
    app_id=create_app(client)
    from app.database import SessionLocal
    from app.models import OfficialSource,ChecklistRequirement
    db=SessionLocal()
    s=OfficialSource(title="Test",url="https://example.com",country="France",organization="Test",content_type="page",consulted_at=datetime.now(),verification_status="verified")
    db.add(s);db.commit()
    r=ChecklistRequirement(label="Passeport",source_id=s.id,country="France",visa_type="short_stay",valid_from=datetime.now(),valid_until=datetime.now()+timedelta(days=30),active=True)
    db.add(r);db.commit();db.close()
    res=client.get(f"/api/visas/checklist?application_id={app_id}")
    data=res.json()
    assert data["status"]=="ok"
    assert data["requirements"][0]["status"]=="ok"
    assert data["requirements"][0]["source"]["title"]=="Test"

def test_checklist_expired_rule(client):
    app_id=create_app(client)
    from app.database import SessionLocal
    from app.models import OfficialSource,ChecklistRequirement
    db=SessionLocal()
    s=OfficialSource(title="Test",url="https://example.com",country="France",organization="Test",content_type="page",consulted_at=datetime.now(),verification_status="verified")
    db.add(s);db.commit()
    r=ChecklistRequirement(label="Passeport",source_id=s.id,country="France",visa_type="short_stay",valid_from=datetime.now()-timedelta(days=100),valid_until=datetime.now()-timedelta(days=1),active=True)
    db.add(r);db.commit();db.close()
    res=client.get(f"/api/visas/checklist?application_id={app_id}")
    assert res.json()["requirements"][0]["status"]=="a_confirmer"

def test_checklist_unauthenticated(client):
    res=client.get("/api/visas/checklist?application_id=1")
    assert res.status_code==401

def test_checklist_wrong_user(client):
    app_id=create_app(client,"a@b.com")
    client.post("/api/auth/logout")
    client.post("/api/auth/register",json={"email":"b@b.com","password":"Pass1234"})
    res=client.get(f"/api/visas/checklist?application_id={app_id}")
    assert res.status_code==404
