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

def test_submit_unknown_combination(client):
    client.post("/api/auth/register",json={"email":"a@b.com","password":"Pass1234"})
    res=client.post("/api/questionnaire/submit",json={"destination":"Mars","visa_type":"short_stay","nationality":"Tunisian","residence_country":"Tunisia","situation":"tourism"})
    assert res.status_code==200
    assert res.json()["status"]=="information_non_verifiee"

def test_submit_known_combination(client):
    client.post("/api/auth/register",json={"email":"a@b.com","password":"Pass1234"})
    from app.database import SessionLocal
    from app.models import OfficialSource,ChecklistRequirement
    db=SessionLocal()
    s=OfficialSource(title="Test",url="https://example.com",country="France",organization="Test",content_type="page",consulted_at=datetime.now(),verification_status="verified")
    db.add(s);db.commit()
    r=ChecklistRequirement(label="Passeport",source_id=s.id,country="France",visa_type="short_stay",valid_from=datetime.now(),active=True)
    db.add(r);db.commit();db.close()
    res=client.post("/api/questionnaire/submit",json={"destination":"France","visa_type":"short_stay","nationality":"Tunisian","residence_country":"Tunisia","situation":"tourism"})
    assert res.status_code==200
    assert res.json()["status"]=="ok"
    assert len(res.json()["requirements"])==1

def test_contradictory_answers(client):
    client.post("/api/auth/register",json={"email":"a@b.com","password":"Pass1234"})
    res=client.post("/api/questionnaire/submit",json={"destination":"France","visa_type":"short_stay","nationality":"Tunisian","residence_country":"France","situation":"tourism"})
    assert res.status_code==200
    assert any("résidence" in q for q in res.json()["questions"])
