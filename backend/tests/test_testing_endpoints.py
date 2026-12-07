import pytest
from fastapi.testclient import TestClient
from app.main import app
import os

os.environ["APP_ENV"] = "test"

client = TestClient(app)

def test_bulk_users_openapi_contract():
    client.post("/api/v1/test/reset")
    res = client.post("/api/v1/test/bulk-users", json={"count": 3, "eventId": "11111111-1111-4111-8111-111111111111", "registered": False})
    assert res.status_code == 200
    data = res.json()
    assert "items" in data
    assert len(data["items"]) == 3
    assert "userId" in data["items"][0]
    assert "token" in data["items"][0]
    assert "email" in data["items"][0]

def test_patch_event_working():
    client.post("/api/v1/test/reset")
    res = client.post("/api/v1/test/login-as", json={"email": "admin@example.com"})
    from app.core.database import SessionLocal, UserDB
    db = SessionLocal()
    user = db.query(UserDB).filter(UserDB.email == "admin@example.com").first()
    user.is_admin = True
    db.commit()
    db.close()
    token = res.json()["token"]

    patch_res = client.patch(
        "/api/v1/events/11111111-1111-4111-8111-111111111111",
        json={"name": "Upravená výchozí akce", "capacity": 150},
        headers={"Authorization": f"Bearer {token}"}
    )
    assert patch_res.status_code == 200
    assert patch_res.json()["name"] == "Upravená výchozí akce"
    assert patch_res.json()["capacity"] == 150
