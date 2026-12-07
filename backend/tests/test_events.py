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
    res = client.post("/api/v1/test/login-as", json={"email": "user@example.com"})
    token = res.json()["token"]
    
    event_data = {
        "name": "Nová akce",
        "startDate": "2025-02-01T10:00:00Z",
        "endDate": "2025-02-02T10:00:00Z",
        "registrationOpensAt": "2025-01-01T10:00:00Z",
        "registrationClosesAt": "2025-01-31T10:00:00Z",
        "organizerUserIds": ["11111111-1111-4111-8111-111111111111"]
    }
    
    response = client.post("/api/v1/events", json=event_data, headers={"Authorization": f"Bearer {token}"})
    assert response.status_code == 403
    
    # Create event as admin
    res = client.post("/api/v1/test/login-as", json={"email": "admin@example.com"})
    from app.core.database import SessionLocal, UserDB
    db = SessionLocal()
    user = db.query(UserDB).filter(UserDB.email == "admin@example.com").first()
    user.is_admin = True
    # Ensure organizer user exists in db
    org_user = db.query(UserDB).filter(UserDB.id == "11111111-1111-4111-8111-111111111111").first()
    if not org_user:
        org_user = UserDB(
            id="11111111-1111-4111-8111-111111111111",
            person_id="11111111-1111-4111-8111-111111111111",
            first_name="Default",
            last_name="Organizer",
            email="org@example.com",
            is_admin=True,
        )
        db.add(org_user)
    db.commit()
    db.close()
    
    token = res.json()["token"]
    response = client.post("/api/v1/events", json=event_data, headers={"Authorization": f"Bearer {token}"})
    assert response.status_code == 201
    assert response.json()["name"] == "Nová akce"

def test_event_validations_organizers_and_dates():
    client.post("/api/v1/test/reset")
    res = client.post("/api/v1/test/login-as", json={"email": "admin@example.com"})
    from app.core.database import SessionLocal, UserDB
    db = SessionLocal()
    user = db.query(UserDB).filter(UserDB.email == "admin@example.com").first()
    user.is_admin = True
    db.commit()
    db.close()
    token = res.json()["token"]

    headers = {"Authorization": f"Bearer {token}"}

    # 1. Empty organizerUserIds [] -> 422
    bad_orgs_1 = {
        "name": "Bad Orgs",
        "startDate": "2025-02-01T10:00:00Z",
        "endDate": "2025-02-02T10:00:00Z",
        "registrationOpensAt": "2025-01-01T10:00:00Z",
        "registrationClosesAt": "2025-01-31T10:00:00Z",
        "organizerUserIds": []
    }
    r1 = client.post("/api/v1/events", json=bad_orgs_1, headers=headers)
    assert r1.status_code == 422

    # 2. Invalid UUID organizerUserIds ["not-a-uuid"] -> 422
    bad_orgs_2 = {
        **bad_orgs_1,
        "organizerUserIds": ["not-a-uuid"]
    }
    r2 = client.post("/api/v1/events", json=bad_orgs_2, headers=headers)
    assert r2.status_code == 422

    # 3. Invalid dates startDate > endDate -> 422
    bad_dates = {
        "name": "Bad Dates",
        "startDate": "2025-02-05T10:00:00Z",
        "endDate": "2025-02-01T10:00:00Z",
        "registrationOpensAt": "2025-01-01T10:00:00Z",
        "registrationClosesAt": "2025-01-31T10:00:00Z",
        "organizerUserIds": ["11111111-1111-4111-8111-111111111111"]
    }
    r3 = client.post("/api/v1/events", json=bad_dates, headers=headers)
    assert r3.status_code == 422
