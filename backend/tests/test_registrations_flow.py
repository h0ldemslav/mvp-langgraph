import pytest
from fastapi.testclient import TestClient
from app.main import app

client = TestClient(app)

def test_leader_must_be_adult_on_patch():
    client.post("/api/v1/test/reset")
    
    # Login as adult user
    res = client.post("/api/v1/test/login-as", json={"email": "jan.novak@skaut.cz"})
    token = res.json()["token"]
    headers = {"Authorization": f"Bearer {token}"}
    event_id = "11111111-1111-4111-8111-111111111111"

    # Register as group_leader successfully
    payload = {
        "role": "group_leader",
        "data": {
            "basic": {"firstName": "Jan", "lastName": "Novák", "birthDate": "1990-05-15"},
            "contact": {"email": "jan.novak@skaut.cz"}
        }
    }
    r = client.post(f"/api/v1/events/{event_id}/registrations", json=payload, headers=headers)
    assert r.status_code == 201

    # Now patch birthDate to make them a minor (e.g. 2015-01-01)
    patch_payload = {
        "data": {
            "basic": {
                "birthDate": "2015-01-01"
            }
        }
    }
    r_patch = client.patch(f"/api/v1/events/{event_id}/registrations/me", json=patch_payload, headers=headers)
    assert r_patch.status_code == 409
    assert r_patch.json()["code"] == "LEADER_MUST_BE_ADULT"

def test_event_date_validation_registration_closes():
    client.post("/api/v1/test/reset")
    res = client.post("/api/v1/test/login-as", json={"email": "jan.novak@skaut.cz"})
    token = res.json()["token"]
    headers = {"Authorization": f"Bearer {token}"}

    # Try creating event where registrationClosesAt is after endDate
    event_payload = {
        "name": "Invalid Event",
        "startDate": "2025-06-01T09:00:00Z",
        "endDate": "2025-06-05T17:00:00Z",
        "registrationOpensAt": "2025-01-01T00:00:00Z",
        "registrationClosesAt": "2025-06-06T00:00:00Z", # after endDate!
        "organizerUserIds": ["11111111-1111-4111-8111-111111111111"]
    }
    r = client.post("/api/v1/events", json=event_payload, headers=headers)
    assert r.status_code == 422
