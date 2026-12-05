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

def test_draft_only_confirmed_facts(client):
    client.post("/api/auth/register",json={"email":"a@b.com","password":"Pass1234"})
    res=client.post("/api/draft/generate",json={"fields":{"nom":{"label":"Nom","value":"DUPONT Jean","source":"user_answer","source_ref":None},"emploi":{"label":"Emploi","value":None,"source":"user_answer","source_ref":None}}})
    data=res.json()
    assert "DUPONT Jean" in data["draft"]
    assert "emploi" in data["missing_fields"]
    assert "[À COMPLÉTER]" in data["draft"]

def test_draft_no_invented_facts(client):
    client.post("/api/auth/register",json={"email":"a@b.com","password":"Pass1234"})
    res=client.post("/api/draft/generate",json={"fields":{"nom":{"label":"Nom","value":"DUPONT Jean","source":"user_answer","source_ref":None}}})
    data=res.json()
    # Vérifie qu'aucun fait non fourni n'est ajouté
    assert "emploi" not in data["draft"].lower()
    assert "revenus" not in data["draft"].lower()
    assert "famille" not in data["draft"].lower()
    assert "réservation" not in data["draft"].lower()
    assert "motif" not in data["draft"].lower()

def test_draft_disclaimer(client):
    client.post("/api/auth/register",json={"email":"a@b.com","password":"Pass1234"})
    res=client.post("/api/draft/generate",json={"fields":{}})
    assert "Validez avant export" in res.json()["disclaimer"]
