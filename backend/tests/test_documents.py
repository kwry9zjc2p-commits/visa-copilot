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
from app.ocr import OCREngine,set_engine
from fastapi import HTTPException
import asyncio
from app.routes.documents import read_upload_limited,MAX_SIZE
from app.ocr import OCRUnavailableError, TesseractOCR, OCR_TIMEOUT_SECONDS

class FixtureOCR(OCREngine):
    def extract(self,path:str)->str:
        return "Nom: TEST USER\nDate d’expiration: 31/12/2027\nDevise: EUR\nMontant: 1500"

@pytest.fixture(scope="function",autouse=True)
def setup_db():
    set_engine(FixtureOCR())
    Base.metadata.create_all(bind=engine)
    yield
    set_engine(None)
    Base.metadata.drop_all(bind=engine)
    shutil.rmtree("./test_storage",ignore_errors=True)

@pytest.fixture
def client():
    return TestClient(app, headers={"Origin": "http://localhost:3000"})

def test_upload_unauthenticated(client):
    res=client.post("/api/documents/upload",files={"file":("test.pdf",BytesIO(b"fake"),"application/pdf")})
    assert res.status_code==401

def upload_valid_pdf(client):
    client.post("/api/auth/register",json={"email":"a@b.com","password":"correct horse battery staple"})
    pdf_content=b"%PDF-1.4\n"+b"0"*100
    res=client.post("/api/documents/upload",files={"file":("test.pdf",BytesIO(pdf_content),"application/pdf")})
    assert res.status_code==200
    return res.json()["id"]

def test_upload_valid_pdf(client):
    assert upload_valid_pdf(client)

def test_analyze_extracts_whitelisted_fields(client):
    doc_id=upload_valid_pdf(client)
    res=client.post(f"/api/documents/analyze/{doc_id}")
    assert res.status_code==200
    data=res.json()
    assert set(f["field"] for f in data["fields"])=={"nom","date_expiration","devise","montant"}
    assert data["disclaimer"]!=""

def test_analyze_marks_ambiguous_for_review(client):
    doc_id=upload_valid_pdf(client)
    res=client.post(f"/api/documents/analyze/{doc_id}")
    data=res.json()
    montant=[f for f in data["fields"] if f["field"]=="montant"][0]
    assert montant["needs_review"]==True

def test_analyze_unread_fields(client):
    doc_id=upload_valid_pdf(client)
    res=client.post(f"/api/documents/analyze/{doc_id}")
    data=res.json()
    assert isinstance(data["unread_fields"],list)

def test_analyze_returns_service_unavailable_without_ocr(client):
    doc_id=upload_valid_pdf(client)
    set_engine(None)
    res=client.post(f"/api/documents/analyze/{doc_id}")
    assert res.status_code==503
    assert "aucune donnée n’a été extraite" in res.json()["detail"]

def test_upload_size_is_bounded_before_full_read():
    class CountingUpload:
        def __init__(self):
            self.total_read=0
        async def read(self,size=-1):
            chunk_size=min(size,65536)
            self.total_read+=chunk_size
            return b"x"*chunk_size
    upload=CountingUpload()
    with pytest.raises(HTTPException) as error:
        asyncio.run(read_upload_limited(upload))
    assert error.value.status_code==413
    assert upload.total_read==MAX_SIZE+1

def test_upload_invalid_extension(client):
    client.post("/api/auth/register",json={"email":"a@b.com","password":"correct horse battery staple"})
    res=client.post("/api/documents/upload",files={"file":("test.exe",BytesIO(b"fake"),"application/octet-stream")})
    assert res.status_code==400

def test_upload_too_large(client):
    client.post("/api/auth/register",json={"email":"a@b.com","password":"correct horse battery staple"})
    big=b"0"*(11*1024*1024)
    res=client.post("/api/documents/upload",files={"file":("big.pdf",BytesIO(big),"application/pdf")})
    assert res.status_code==413

def test_delete_document(client):
    doc_id=upload_valid_pdf(client)
    res=client.delete(f"/api/documents/{doc_id}")
    assert res.status_code==200

def test_tesseract_ocr_timeout_is_bounded_and_reported(tmp_path,monkeypatch):
    import sys
    from types import SimpleNamespace
    from PIL import Image

    path=tmp_path/"scan.png"
    Image.new("RGB",(2,2)).save(path)
    received=[]
    def slow_ocr(image,timeout=None):
        received.append(timeout)
        raise RuntimeError("tesseract timeout")
    monkeypatch.setitem(sys.modules,"pytesseract",SimpleNamespace(image_to_string=slow_ocr))
    with pytest.raises(OCRUnavailableError):
        TesseractOCR().extract(str(path))
    assert received==[OCR_TIMEOUT_SECONDS]
