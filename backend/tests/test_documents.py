import os
os.environ["JWT_SECRET"]="test_secret"
os.environ["JWT_REFRESH_SECRET"]="test_refresh_secret"
os.environ["STORAGE_DIR"]="./test_storage"
from fastapi.testclient import TestClient
from app.main import app
from app.database import Base,engine
import pytest
from io import BytesIO
import shutil

@pytest.fixture(scope="function",autouse=True)
def setup_db():
    Base.metadata.create_all(bind=engine)
    yield
    Base.metadata.drop_all(bind=engine)
    shutil.rmtree("./test_storage",ignore_errors=True)

@pytest.fixture
def client():
    return TestClient(app)

def test_upload_unauthenticated(client):
    res=client.post("/api/documents/upload",files={"file":("test.pdf",BytesIO(b"fake"),"application/pdf")})
    assert res.status_code==401

def test_upload_valid_pdf(client):
    client.post("/api/auth/register",json={"email":"a@b.com","password":"Pass1234"})
    pdf_content=b"%PDF-1.4\n"+b"0"*100
    res=client.post("/api/documents/upload",files={"file":("test.pdf",BytesIO(pdf_content),"application/pdf")})
    assert res.status_code==200
    return res.json()["id"]

def test_analyze_extracts_whitelisted_fields(client):
    doc_id=test_upload_valid_pdf(client)
    res=client.post(f"/api/documents/analyze/{doc_id}")
    assert res.status_code==200
    data=res.json()
    assert set(f["field"] for f in data["fields"])=={"nom","date_expiration","devise","montant"}
    assert data["disclaimer"]!=""

def test_analyze_marks_ambiguous_for_review(client):
    doc_id=test_upload_valid_pdf(client)
    res=client.post(f"/api/documents/analyze/{doc_id}")
    data=res.json()
    montant=[f for f in data["fields"] if f["field"]=="montant"][0]
    assert montant["needs_review"]==True

def test_analyze_unread_fields(client):
    doc_id=test_upload_valid_pdf(client)
    res=client.post(f"/api/documents/analyze/{doc_id}")
    data=res.json()
    assert isinstance(data["unread_fields"],list)

def test_upload_invalid_extension(client):
    client.post("/api/auth/register",json={"email":"a@b.com","password":"Pass1234"})
    res=client.post("/api/documents/upload",files={"file":("test.exe",BytesIO(b"fake"),"application/octet-stream")})
    assert res.status_code==400

def test_upload_too_large(client):
    client.post("/api/auth/register",json={"email":"a@b.com","password":"Pass1234"})
    big=b"0"*(11*1024*1024)
    res=client.post("/api/documents/upload",files={"file":("big.pdf",BytesIO(big),"application/pdf")})
    assert res.status_code==413

def test_delete_document(client):
    doc_id=test_upload_valid_pdf(client)
    res=client.delete(f"/api/documents/{doc_id}")
    assert res.status_code==200
