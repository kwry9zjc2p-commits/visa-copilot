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

def make_admin(client):
    client.post("/api/auth/register",json={"email":"admin@b.com","password":"Pass1234"})
    from app.database import SessionLocal
    from app.models import User
    db=SessionLocal()
    u=db.query(User).filter(User.email=="admin@b.com").first()
    u.is_admin=True
    db.commit();db.close()
    client.post("/api/auth/login",data={"username":"admin@b.com","password":"Pass1234"})

def test_stale_source_detected(client):
    make_admin(client)
    from app.database import SessionLocal
    from app.models import OfficialSource
    db=SessionLocal()
    s=OfficialSource(title="Old",url="https://example.com",country="France",organization="Test",content_type="page",consulted_at=datetime.now()-timedelta(days=400),verification_status="verified")
    db.add(s);db.commit();db.close()
    res=client.get("/api/freshness/admin")
    assert len(res.json()["stale_sources"])==1

def test_expired_requirement_detected(client):
    make_admin(client)
    from app.database import SessionLocal
    from app.models import OfficialSource,ChecklistRequirement
    db=SessionLocal()
    s=OfficialSource(title="Test",url="https://example.com",country="France",organization="Test",content_type="page",consulted_at=datetime.now(),verification_status="verified")
    db.add(s);db.commit()
    r=ChecklistRequirement(label="Passeport",source_id=s.id,country="France",visa_type="short_stay",valid_from=datetime.now()-timedelta(days=100),valid_until=datetime.now()-timedelta(days=1),active=True)
    db.add(r);db.commit();db.close()
    res=client.get("/api/freshness/admin")
    assert len(res.json()["stale_requirements"])==1

def test_user_sees_a_confirmer(client):
    client.post("/api/auth/register",json={"email":"a@b.com","password":"Pass1234"})
    from app.database import SessionLocal
    from app.models import OfficialSource,ChecklistRequirement
    db=SessionLocal()
    s=OfficialSource(title="Test",url="https://example.com",country="France",organization="Test",content_type="page",consulted_at=datetime.now(),verification_status="verified")
    db.add(s);db.commit()
    r=ChecklistRequirement(label="Passeport",source_id=s.id,country="France",visa_type="short_stay",valid_from=datetime.now()-timedelta(days=100),valid_until=datetime.now()-timedelta(days=1),active=True)
    db.add(r);db.commit();db.close()
    res=client.get("/api/freshness/user?country=France&visa_type=short_stay")
    assert res.json()["requirements"][0]["status"]=="à_confirmer"

def test_no_auto_update(client):
    make_admin(client)
    res=client.get("/api/freshness/admin")
    assert "validation humaine" in res.json()["disclaimer"]
