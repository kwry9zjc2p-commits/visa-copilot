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

def test_demo_payment_no_real_charge(client):
    app_id=create_app(client)
    res=client.post("/api/payments/intent",json={"application_id":app_id,"amount":1000,"currency":"EUR"})
    assert res.status_code==200
    assert res.json()["provider"]=="demo"
    assert "aucun paiement réel" in res.json()["disclaimer"]

def test_demo_payment_confirm(client):
    app_id=create_app(client)
    res=client.post("/api/payments/intent",json={"application_id":app_id,"amount":1000,"currency":"EUR"})
    intent_id=res.json()["intent_id"]
    res=client.post(f"/api/payments/intent/{intent_id}/confirm")
    assert res.status_code==200
    assert res.json()["status"]=="paid"

def test_no_card_data_stored(client):
    app_id=create_app(client)
    client.post("/api/payments/intent",json={"application_id":app_id,"amount":1000,"currency":"EUR"})
    from app.database import SessionLocal
    from app.models import PaymentIntent
    db=SessionLocal()
    pis=db.query(PaymentIntent).all()
    db.close()
    for pi in pis:
        assert not hasattr(pi,"card_number")
        assert not hasattr(pi,"cvv")
        assert not hasattr(pi,"expiry")
