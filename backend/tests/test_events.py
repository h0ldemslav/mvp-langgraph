import pytest
from fastapi.testclient import TestClient
from app.main import app
import os

os.environ["APP_ENV"] = "test"

client = TestClient(app)

def test_events_flow():
    client.post("/api/v1/test/reset")
    
    # Get events
    response = client.get("/api/v1/events")
    assert response.status_code == 200
    assert len(response.json()["items"]) == 1
    
    # Create event as non-admin (should fail)
    # First, get a non-admin token
    res = client.post("/api/v1/test/login-as", json={"email": "user@example.com"})
    token = res.json()["token"]
    
    event_data = {
        "name": "Nová akce",
        "startDate": "2025-02-01T10:00:00Z",
        "endDate": "2025-02-02T10:00:00Z",
        "registrationOpensAt": "2025-01-01T10:00:00Z",
        "registrationClosesAt": "2025-01-31T10:00:00Z",
    }
    
    response = client.post("/api/v1/events", json=event_data, headers={"Authorization": f"Bearer {token}"})
    assert response.status_code == 403
    
    # Create event as admin
    res = client.post("/api/v1/test/login-as", json={"email": "admin@example.com"})
    # Manually set admin in DB for this test user
    from app.core.database import SessionLocal, UserDB
    db = SessionLocal()
    user = db.query(UserDB).filter(UserDB.email == "admin@example.com").first()
    user.is_admin = True
    db.commit()
    db.close()
    
    token = res.json()["token"]
    response = client.post("/api/v1/events", json=event_data, headers={"Authorization": f"Bearer {token}"})
    assert response.status_code == 201
    assert response.json()["name"] == "Nová akce"
