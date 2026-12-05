import pytest
from fastapi.testclient import TestClient
from app.main import app
import os

os.environ["APP_ENV"] = "test"

client = TestClient(app)

def test_health():
    response = client.get("/api/v1/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}

def test_reset_db():
    response = client.post("/api/v1/test/reset")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}

def test_login_as():
    client.post("/api/v1/test/reset")
    response = client.post("/api/v1/test/login-as", json={"email": "test@example.com"})
    assert response.status_code == 200
    data = response.json()
    assert "token" in data
    assert data["user"]["email"] == "test@example.com"

def test_bulk_users():
    client.post("/api/v1/test/reset")
    response = client.post("/api/v1/test/bulk-users", json={"count": 5})
    assert response.status_code == 200
    assert response.json()["count"] == 5
