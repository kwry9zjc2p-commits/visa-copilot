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

def make_admin(client):
    client.post("/api/auth/register",json={"email":"admin@b.com","password":"Pass1234"})
    from app.database import SessionLocal
    from app.models import User
    db=SessionLocal()
    u=db.query(User).filter(User.email=="admin@b.com").first()
    u.is_admin=True
    db.commit();db.close()
    client.post("/api/auth/login",data={"username":"admin@b.com","password":"Pass1234"})

def test_create_source_unverified(client):
    make_admin(client)
    res=client.post("/api/registry/sources",json={"title":"Test","url":"https://example.com","country":"France","organization":"Test","content_type":"page","consulted_at":datetime.now().isoformat()})
    assert res.status_code==200
    assert res.json()["verification_status"]=="unverified"

def test_requirement_requires_verified_source(client):
    make_admin(client)
    res=client.post("/api/registry/sources",json={"title":"Test","url":"https://example.com","country":"France","organization":"Test","content_type":"page","consulted_at":datetime.now().isoformat()})
    src_id=res.json()["id"]
    res=client.post("/api/registry/requirements",json={"label":"Passeport","source_id":src_id,"country":"France","visa_type":"short_stay","valid_from":datetime.now().isoformat()})
    assert res.status_code==400  # source non vérifiée

def test_requirement_with_verified_source(client):
    make_admin(client)
    res=client.post("/api/registry/sources",json={"title":"Test","url":"https://example.com","country":"France","organization":"Test","content_type":"page","consulted_at":datetime.now().isoformat()})
    src_id=res.json()["id"]
    # Marquer comme vérifiée
    from app.database import SessionLocal
    from app.models import OfficialSource
    db=SessionLocal()
    s=db.query(OfficialSource).filter(OfficialSource.id==src_id).first()
    s.verification_status="verified"
    db.commit();db.close()
    res=client.post("/api/registry/requirements",json={"label":"Passeport","source_id":src_id,"country":"France","visa_type":"short_stay","valid_from":datetime.now().isoformat()})
    assert res.status_code==200
    assert res.json()["active"]==False  # inactive jusqu'à validation

def test_fictive_examples(client):
    make_admin(client)
    # Source fictive
    res=client.post("/api/registry/sources",json={"title":"Source fictive","url":"https://example.com/fictif","country":"France","organization":"Fictif","content_type":"page","consulted_at":datetime.now().isoformat()})
    src_id=res.json()["id"]
    from app.database import SessionLocal
    from app.models import OfficialSource
    db=SessionLocal()
    s=db.query(OfficialSource).filter(OfficialSource.id==src_id).first()
    s.verification_status="verified"
    db.commit();db.close()
    res=client.post("/api/registry/requirements",json={"label":"Passeport fictif","source_id":src_id,"country":"France","visa_type":"short_stay","valid_from":datetime.now().isoformat()})
    assert res.status_code==200
