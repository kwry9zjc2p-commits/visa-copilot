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

def make_admin(client,email="admin@b.com"):
    client.post("/api/auth/register",json={"email":email,"password":"correct horse battery staple"})
    db=SessionLocal()
    u=db.query(User).filter(User.email==email).first()
    u.is_admin=True
    db.commit();db.close()
    client.post("/api/auth/login",data={"username":email,"password":"correct horse battery staple"})

def test_admin_list_users(client):
    make_admin(client)
    res=client.get("/api/admin/users")
    assert res.status_code==200
    assert isinstance(res.json(),list) or "items" in res.json()

def test_admin_list_automations(client):
    make_admin(client)
    res=client.get("/api/admin/automations")
    assert res.status_code==200

def test_admin_toggle_admin(client):
    make_admin(client)
    with TestClient(app, headers={"Origin": "http://localhost:3000"}) as target_client:
        target_client.post("/api/auth/register",json={"email":"user@b.com","password":"correct horse battery staple"})
    db=SessionLocal()
    u=db.query(User).filter(User.email=="user@b.com").first()
    uid=u.id
    db.close()
    res=client.post(f"/api/admin/users/{uid}/toggle_admin")
    assert res.status_code==200
    assert res.json()["is_admin"]==True
    res=client.post(f"/api/admin/users/{uid}/toggle_admin")
    assert res.json()["is_admin"]==False

def test_admin_route_forbidden_for_non_admin(client):
    client.post("/api/auth/register",json={"email":"user@b.com","password":"correct horse battery staple"})
    res=client.get("/api/admin/users")
    assert res.status_code==403

def test_admin_route_unauthenticated(client):
    res=client.get("/api/admin/users")
    assert res.status_code==401
