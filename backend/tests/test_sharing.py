import os
os.environ["JWT_SECRET"]="test_secret"
os.environ["JWT_REFRESH_SECRET"]="test_refresh_secret"
from fastapi.testclient import TestClient
from app.main import app
from app.database import Base,engine
import pytest
from datetime import datetime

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

def test_grant_and_access(client):
    app_id=create_app(client)
    res=client.post("/api/sharing/grant",json={"application_id":app_id,"grantee_email":"b@b.com","document_ids":[1,2]})
    grant_id=res.json()["id"]
    # Login as b
    client.post("/api/auth/logout")
    client.post("/api/auth/register",json={"email":"b@b.com","password":"Pass1234"})
    res=client.get(f"/api/sharing/access/{grant_id}")
    assert res.status_code==200
    assert res.json()["document_ids"]==["1","2"]

def test_isolation_between_users(client):
    app_id=create_app(client,"a@b.com")
    res=client.post("/api/sharing/grant",json={"application_id":app_id,"grantee_email":"b@b.com","document_ids":[1,2]})
    grant_id=res.json()["id"]
    # Login as c (not granted)
    client.post("/api/auth/logout")
    client.post("/api/auth/register",json={"email":"c@b.com","password":"Pass1234"})
    res=client.get(f"/api/sharing/access/{grant_id}")
    assert res.status_code==403

def test_revoke_blocks_access(client):
    app_id=create_app(client)
    res=client.post("/api/sharing/grant",json={"application_id":app_id,"grantee_email":"b@b.com","document_ids":[1,2]})
    grant_id=res.json()["id"]
    client.post("/api/sharing/revoke",json={"grant_id":grant_id})
    client.post("/api/auth/logout")
    client.post("/api/auth/register",json={"email":"b@b.com","password":"Pass1234"})
    res=client.get(f"/api/sharing/access/{grant_id}")
    assert res.status_code==403

def test_expiry_blocks_access(client):
    app_id=create_app(client)
    res=client.post("/api/sharing/grant",json={"application_id":app_id,"grantee_email":"b@b.com","document_ids":[1,2],"expires_in_days":0})
    grant_id=res.json()["id"]
    client.post("/api/auth/logout")
    client.post("/api/auth/register",json={"email":"b@b.com","password":"Pass1234"})
    res=client.get(f"/api/sharing/access/{grant_id}")
    assert res.status_code==403

def test_audit_log(client):
    app_id=create_app(client)
    res=client.post("/api/sharing/grant",json={"application_id":app_id,"grantee_email":"b@b.com","document_ids":[1,2]})
    grant_id=res.json()["id"]
    from app.database import SessionLocal
    from app.models import ShareAuditLog
    db=SessionLocal()
    logs=db.query(ShareAuditLog).filter(ShareAuditLog.grant_id==grant_id).all()
    db.close()
    assert len(logs)>0
