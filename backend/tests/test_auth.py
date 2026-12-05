import os
os.environ["JWT_SECRET"]="test_secret"
os.environ["JWT_REFRESH_SECRET"]="test_refresh_secret"
from fastapi.testclient import TestClient
from app.main import app
from app.database import Base,engine,SessionLocal
from app.models import User
from app.auth import hash_password
import pytest

@pytest.fixture(scope="function",autouse=True)
def setup_db():
    Base.metadata.create_all(bind=engine)
    yield
    Base.metadata.drop_all(bind=engine)

@pytest.fixture
def client():
    return TestClient(app)

def test_register(client):
    res=client.post("/api/auth/register",json={"email":"a@b.com","password":"Pass1234"})
    assert res.status_code==200
    assert "vc_token" in res.cookies

def test_register_duplicate(client):
    client.post("/api/auth/register",json={"email":"a@b.com","password":"Pass1234"})
    res=client.post("/api/auth/register",json={"email":"a@b.com","password":"Pass1234"})
    assert res.status_code==400

def test_login_success(client):
    client.post("/api/auth/register",json={"email":"a@b.com","password":"Pass1234"})
    res=client.post("/api/auth/login",data={"username":"a@b.com","password":"Pass1234"})
    assert res.status_code==200
    assert "vc_token" in res.cookies

def test_login_wrong_password(client):
    client.post("/api/auth/register",json={"email":"a@b.com","password":"Pass1234"})
    res=client.post("/api/auth/login",data={"username":"a@b.com","password":"wrong"})
    assert res.status_code==401

def test_protected_route_without_token(client):
    res=client.get("/api/visas/")
    assert res.status_code==401

def test_protected_route_with_token(client):
    client.post("/api/auth/register",json={"email":"a@b.com","password":"Pass1234"})
    res=client.get("/api/visas/")
    assert res.status_code==200

def test_logout_revokes(client):
    client.post("/api/auth/register",json={"email":"a@b.com","password":"Pass1234"})
    client.post("/api/auth/logout")
    res=client.get("/api/visas/")
    assert res.status_code==401

def test_refresh_rotates(client):
    client.post("/api/auth/register",json={"email":"a@b.com","password":"Pass1234"})
    old_refresh=client.cookies.get("vc_refresh")
    res=client.post("/api/auth/refresh")
    assert res.status_code==200
    new_refresh=client.cookies.get("vc_refresh")
    assert new_refresh!=old_refresh

def test_admin_route_forbidden(client):
    client.post("/api/auth/register",json={"email":"a@b.com","password":"Pass1234"})
    res=client.get("/api/admin/users")
    assert res.status_code==403
