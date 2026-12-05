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

def make_admin(client,email="admin@b.com"):
    client.post("/api/auth/register",json={"email":email,"password":"Pass1234"})
    from app.database import SessionLocal
    from app.models import User
    db=SessionLocal()
    u=db.query(User).filter(User.email==email).first()
    u.is_admin=True
    db.commit();db.close()
    client.post("/api/auth/login",data={"username":email,"password":"Pass1234"})

def setup_requirement(client):
    make_admin(client)
    res=client.post("/api/registry/sources",json={"title":"Test","url":"https://example.com","country":"France","organization":"Test","content_type":"page","consulted_at":datetime.now().isoformat()})
    src_id=res.json()["id"]
    from app.database import SessionLocal
    from app.models import OfficialSource
    db=SessionLocal()
    s=db.query(OfficialSource).filter(OfficialSource.id==src_id).first()
    s.verification_status="verified"
    db.commit();db.close()
    res=client.post("/api/registry/requirements",json={"label":"Passeport","source_id":src_id,"country":"France","visa_type":"short_stay","valid_from":datetime.now().isoformat()})
    return res.json()["id"]

def test_update_creates_new_version(client):
    req_id=setup_requirement(client)
    res=client.post(f"/api/rules-admin/requirements/{req_id}/update",json={"label":"Passeport modifié","source_id":1,"reason":"Mise à jour"})
    assert res.status_code==200
    assert res.json()["version"]==2
    assert res.json()["active"]==False

def test_validate_activates(client):
    req_id=setup_requirement(client)
    res=client.post(f"/api/rules-admin/requirements/{req_id}/validate")
    assert res.json()["active"]==True

def test_deactivate(client):
    req_id=setup_requirement(client)
    client.post(f"/api/rules-admin/requirements/{req_id}/validate")
    res=client.post(f"/api/rules-admin/requirements/{req_id}/deactivate")
    assert res.json()["active"]==False

def test_non_admin_forbidden(client):
    client.post("/api/auth/register",json={"email":"user@b.com","password":"Pass1234"})
    res=client.post("/api/rules-admin/requirements/1/update",json={"label":"X","source_id":1,"reason":"Y"})
    assert res.status_code==403

def test_audit_history(client):
    req_id=setup_requirement(client)
    client.post(f"/api/rules-admin/requirements/{req_id}/update",json={"label":"Modifié","source_id":1,"reason":"Test"})
    from app.database import SessionLocal
    from app.models import AuditLog
    db=SessionLocal()
    logs=db.query(AuditLog).filter(AuditLog.entity_type=="checklist_requirement").all()
    db.close()
    assert len(logs)>0
