import os
os.environ["JWT_SECRET"]="test_secret"
os.environ["JWT_REFRESH_SECRET"]="test_refresh_secret"
from fastapi.testclient import TestClient
from app.main import app
from app.database import Base,engine
import pytest
from datetime import datetime,timedelta
from zoneinfo import ZoneInfo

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

def test_create_appointment(client):
    app_id=create_app(client)
    res=client.post("/api/appointments/",json={"application_id":app_id,"appointment_date":(datetime.now()+timedelta(days=7)).isoformat(),"timezone":"Europe/Paris"})
    assert res.status_code==200
    assert "ne réserve pas de créneau" in res.json()["disclaimer"]

def test_cancel_appointment(client):
    app_id=create_app(client)
    res=client.post("/api/appointments/",json={"application_id":app_id,"appointment_date":(datetime.now()+timedelta(days=7)).isoformat()})
    appt_id=res.json()["id"]
    res=client.post(f"/api/appointments/{appt_id}/cancel")
    assert res.json()["cancelled"]==True

def test_timezone_handling(client):
    app_id=create_app(client)
    # Test avec fuseau horaire différent
    res=client.post("/api/appointments/",json={"application_id":app_id,"appointment_date":(datetime.now(ZoneInfo("America/New_York"))+timedelta(days=7)).isoformat(),"timezone":"America/New_York"})
    assert res.status_code==200
    assert res.json()["timezone"]=="America/New_York"

def test_consent_grant_revoke(client):
    client.post("/api/auth/register",json={"email":"a@b.com","password":"Pass1234"})
    client.post("/api/appointments/consent",json={"channel":"email","granted":True})
    res=client.post("/api/appointments/consent/revoke",json={"channel":"email","granted":False})
    assert res.status_code==200
