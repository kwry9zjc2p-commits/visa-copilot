import os
os.environ["JWT_SECRET"]="test_secret"
os.environ["JWT_REFRESH_SECRET"]="test_refresh_secret"
os.environ["STORAGE_DIR"]="./test_storage"
from fastapi.testclient import TestClient
from app.main import app
from app.database import Base,engine
from app.quality import DummyQualityChecker,RealQualityChecker,set_checker
import pytest
from io import BytesIO
import shutil

@pytest.fixture(scope="function",autouse=True)
def setup_db():
    Base.metadata.create_all(bind=engine)
    set_checker(DummyQualityChecker())  # explicit: example issues for tests only
    yield
    set_checker(None)
    Base.metadata.drop_all(bind=engine)
    shutil.rmtree("./test_storage",ignore_errors=True)

@pytest.fixture
def client():
    return TestClient(app, headers={"Origin": "http://localhost:3000"})

def upload_doc(client,filename,content,mime):
    client.post("/api/auth/register",json={"email":"a@b.com","password":"correct horse battery staple"})
    res=client.post("/api/documents/upload",files={"file":(filename,BytesIO(content),mime)})
    return res.json()["id"]

def test_pdf_quality_check(client):
    doc_id=upload_doc(client,"test.pdf",b"%PDF-1.4\n"+b"0"*100,"application/pdf")
    res=client.post(f"/api/documents/quality/{doc_id}")
    assert res.status_code==200
    issues=res.json()["issues"]
    assert any(i["issue"]=="pages_manquantes" for i in issues)

def test_image_quality_check(client):
    doc_id=upload_doc(client,"test.jpg",b"\xff\xd8\xff\xe0"+b"0"*100,"image/jpeg")
    res=client.post(f"/api/documents/quality/{doc_id}")
    assert res.status_code==200
    issues=res.json()["issues"]
    assert any(i["issue"]=="image_floue" for i in issues)

def test_quality_disclaimer(client):
    doc_id=upload_doc(client,"test.pdf",b"%PDF-1.4\n"+b"0"*100,"application/pdf")
    res=client.post(f"/api/documents/quality/{doc_id}")
    assert "authenticité" in res.json()["disclaimer"]
    assert "crédible" not in res.json()["disclaimer"]
    assert "approuvé" not in res.json()["disclaimer"]

def test_quality_unauthenticated(client):
    res=client.post("/api/documents/quality/1")
    assert res.status_code==401

def test_quality_unavailable_by_default(client):
    set_checker(None)
    doc_id=upload_doc(client,"test.pdf",b"%PDF-1.4\n"+b"0"*100,"application/pdf")
    res=client.post(f"/api/documents/quality/{doc_id}")
    assert res.status_code==503
    assert "pas configuré" in res.json()["detail"]

def test_real_checker_placeholder_reports_unavailable(client):
    set_checker(RealQualityChecker())
    doc_id=upload_doc(client,"test.jpg",b"\xff\xd8\xff\xe0"+b"0"*100,"image/jpeg")
    res=client.post(f"/api/documents/quality/{doc_id}")
    assert res.status_code==503
