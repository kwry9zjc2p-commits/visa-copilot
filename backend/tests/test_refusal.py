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

def test_explain_insufficient_funds_en(client):
    client.post("/api/auth/register",json={"email":"a@b.com","password":"Pass1234"})
    res=client.post("/api/refusal/explain",json={"text":"Your application was refused due to insufficient funds."})
    data=res.json()
    assert len(data["explanations"])==1
    assert data["explanations"][0]["quote"]=="insufficient funds"

def test_explain_fonds_insuffisants_fr(client):
    client.post("/api/auth/register",json={"email":"a@b.com","password":"Pass1234"})
    res=client.post("/api/refusal/explain",json={"text":"Votre demande a été refusée en raison de fonds insuffisants."})
    data=res.json()
    assert len(data["explanations"])==1
    assert data["explanations"][0]["quote"]=="fonds insuffisants"

def test_explain_ambiguous_motif(client):
    client.post("/api/auth/register",json={"email":"a@b.com","password":"Pass1234"})
    res=client.post("/api/refusal/explain",json={"text":"The purpose of travel was not clearly established."})
    data=res.json()
    assert len(data["explanations"])==1
    assert "motif" in data["explanations"][0]["quote"] or "purpose" in data["explanations"][0]["quote"]

def test_no_recours_recommendation(client):
    client.post("/api/auth/register",json={"email":"a@b.com","password":"Pass1234"})
    res=client.post("/api/refusal/explain",json={"text":"Insufficient funds."})
    assert "recours" not in res.json()["disclaimer"].lower() or "aucune recommandation de recours" in res.json()["disclaimer"].lower()

def test_no_training_on_document(client):
    client.post("/api/auth/register",json={"email":"a@b.com","password":"Pass1234"})
    res=client.post("/api/refusal/explain",json={"text":"Insufficient funds."})
    # Vérifie qu'aucun champ n'indique un usage pour l'entraînement
    assert "train" not in str(res.json()).lower()
