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
    return TestClient(app, headers={"Origin": "http://localhost:3000"})

def test_register(client):
    res=client.post("/api/auth/register",json={"email":"a@b.com","password":"correct horse battery staple"})
    assert res.status_code==200
    assert "vc_token" in res.cookies

def test_register_duplicate(client):
    client.post("/api/auth/register",json={"email":"a@b.com","password":"correct horse battery staple"})
    res=client.post("/api/auth/register",json={"email":"a@b.com","password":"correct horse battery staple"})
    assert res.status_code==400

def test_login_success(client):
    client.post("/api/auth/register",json={"email":"a@b.com","password":"correct horse battery staple"})
    res=client.post("/api/auth/login",data={"username":"a@b.com","password":"correct horse battery staple"})
    assert res.status_code==200
    assert "vc_token" in res.cookies

def test_login_wrong_password(client):
    client.post("/api/auth/register",json={"email":"a@b.com","password":"correct horse battery staple"})
    res=client.post("/api/auth/login",data={"username":"a@b.com","password":"wrong"})
    assert res.status_code==401

def test_protected_route_without_token(client):
    res=client.get("/api/automations/")
    assert res.status_code==401

def test_protected_route_with_token(client):
    client.post("/api/auth/register",json={"email":"a@b.com","password":"correct horse battery staple"})
    res=client.get("/api/automations/")
    assert res.status_code==200

def test_logout_revokes(client):
    client.post("/api/auth/register",json={"email":"a@b.com","password":"correct horse battery staple"})
    client.post("/api/auth/logout")
    res=client.get("/api/automations/")
    assert res.status_code==401

def test_refresh_rotates(client):
    client.post("/api/auth/register",json={"email":"a@b.com","password":"correct horse battery staple"})
    old_refresh=client.cookies.get("vc_refresh")
    res=client.post("/api/auth/refresh")
    assert res.status_code==200
    new_refresh=client.cookies.get("vc_refresh")
    assert new_refresh!=old_refresh

def test_admin_route_forbidden(client):
    client.post("/api/auth/register",json={"email":"a@b.com","password":"correct horse battery staple"})
    res=client.get("/api/admin/users")
    assert res.status_code==403

def test_production_rejects_placeholder_jwt_secrets(monkeypatch):
    from app.main import validate_security_configuration
    monkeypatch.setenv("ENV","production")
    monkeypatch.setenv("JWT_SECRET","change_me")
    monkeypatch.setenv("JWT_REFRESH_SECRET","change_me_refresh")
    with pytest.raises(RuntimeError,match="JWT_SECRET"):
        validate_security_configuration()

def test_production_rejects_reused_jwt_secrets(monkeypatch):
    from app.main import validate_security_configuration
    monkeypatch.setenv("ENV","production")
    monkeypatch.setenv("JWT_SECRET","a"*40)
    monkeypatch.setenv("JWT_REFRESH_SECRET","a"*40)
    with pytest.raises(RuntimeError,match="must be different"):
        validate_security_configuration()

def test_non_local_cookie_is_secure(monkeypatch):
    from fastapi import Response
    from app.routes.auth import set_cookies
    monkeypatch.setenv("ENV","staging")
    response=Response()
    set_cookies(response,"access-test","refresh-test")
    cookies=[value.decode() for key,value in response.raw_headers if key.lower()==b"set-cookie"]
    assert len(cookies)==2
    assert all("; Secure" in cookie for cookie in cookies)
    assert all("HttpOnly" in cookie for cookie in cookies)
