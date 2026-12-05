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

def create_app(client):
    client.post("/api/auth/register",json={"email":"a@b.com","password":"Pass1234"})
    res=client.post("/api/visas/",json={"nationality":"Tunisian","destination":"France","visa_type":"short_stay","purpose":"tourism"})
    return res.json()["id"]

def test_create_item(client):
    app_id=create_app(client)
    res=client.post("/api/dashboard/items",json={"application_id":app_id,"label":"Passeport","status":"uploaded","confirmed_by_user":True})
    assert res.status_code==200
    assert res.json()["status"]=="uploaded"

def test_update_item(client):
    app_id=create_app(client)
    res=client.post("/api/dashboard/items",json={"application_id":app_id,"label":"Passeport"})
    item_id=res.json()["id"]
    res=client.patch(f"/api/dashboard/items/{item_id}",json={"status":"ready","confirmed_by_user":True})
    assert res.json()["status"]=="ready"

def test_dashboard_timeline(client):
    app_id=create_app(client)
    client.post("/api/dashboard/items",json={"application_id":app_id,"label":"Passeport","status":"uploaded","confirmed_by_user":True,"due_date":(datetime.now()+timedelta(days=7)).isoformat()})
    client.post("/api/dashboard/items",json={"application_id":app_id,"label":"Photo","status":"pending"})
    res=client.get(f"/api/dashboard/{app_id}")
    data=res.json()
    assert len(data["timeline"])==2
    assert "Passeport" in data["remaining_tasks"] or "Photo" in data["remaining_tasks"]
    assert len(data["important_dates"])==1

def test_dashboard_disclaimer(client):
    app_id=create_app(client)
    res=client.get(f"/api/dashboard/{app_id}")
    assert "consulaire" in res.json()["disclaimer"].lower()

def test_dashboard_unauthenticated(client):
    res=client.get("/api/dashboard/1")
    assert res.status_code==401

def test_dashboard_wrong_user(client):
    app_id=create_app(client)
    client.post("/api/auth/register",json={"email":"b@b.com","password":"Pass1234"})
    # Logout current user, login as b
    client.post("/api/auth/logout")
    client.post("/api/auth/login",data={"username":"b@b.com","password":"Pass1234"})
    res=client.get(f"/api/dashboard/{app_id}")
    assert res.status_code==404
