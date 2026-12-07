import pytest
import re
from datetime import date
from fastapi.testclient import TestClient
from app.main import app
from app.registrations import generate_registration_code
import os

os.environ["APP_ENV"] = "test"

client = TestClient(app)

def test_registration_code_generation():
    # US-F3.1: 8 chars, regex ^[A-HJKMNP-Z2-9]{8}$, excludes 0, O, 1, I, L
    pattern = re.compile(r"^[A-HJKMNP-Z2-9]{8}$")
    codes = set()
    for _ in range(100):
        code = generate_registration_code()
        assert len(code) == 8
        assert pattern.match(code)
        assert "0" not in code
        assert "O" not in code
        assert "1" not in code
        assert "I" not in code
        assert "L" not in code
        codes.add(code)
    # Ensure reasonable uniqueness
    assert len(codes) == 100

def test_individual_registration_flow():
    client.post("/api/v1/test/reset")
    
    # Login as user
    res = client.post("/api/v1/test/login-as", json={"email": "participant@example.com"})
    token = res.json()["token"]
    headers = {"Authorization": f"Bearer {token}"}

    event_id = "11111111-1111-4111-8111-111111111111"

    # 1. Register successfully
    reg_payload = {
        "role": "participant",
        "groupCode": None,
        "data": {
            "basic": {
                "firstName": "Jan",
                "lastName": "Skaut",
                "birthDate": "2010-05-15"
            },
            "contact": {
                "email": "jan.skaut@example.com",
                "phone": "+420123456789"
            },
            "health": {
                "conditions": "Žádné",
                "allergies": "Pyel",
                "medications": "Žádné"
            },
            "diet": {
                "notes": "Bez lepku"
            }
        }
    }

    res_reg = client.post(f"/api/v1/events/{event_id}/registrations", json=reg_payload, headers=headers)
    assert res_reg.status_code == 201
    data = res_reg.json()
    assert "code" in data
    assert len(data["code"]) == 8
    assert data["status"] == "awaiting_group" # since minor without groupCode
    assert "MINOR_REQUIRES_GROUP" in data["blockingReasons"]

    # 2. Try registering again (ALREADY_REGISTERED -> 409)
    res_again = client.post(f"/api/v1/events/{event_id}/registrations", json=reg_payload, headers=headers)
    assert res_again.status_code == 409

    # 3. Get my registration (/me)
    res_me = client.get(f"/api/v1/events/{event_id}/registrations/me", headers=headers)
    assert res_me.status_code == 200
    assert res_me.json()["id"] == data["id"]

    # 4. Patch my registration
    patch_payload = {
        "data": {
            "basic": {
                "firstName": "Janek"
            }
        }
    }
    res_patch = client.patch(f"/api/v1/events/{event_id}/registrations/me", json=patch_payload, headers=headers)
    assert res_patch.status_code == 200
    assert res_patch.json()["data"]["basic"]["firstName"] == "Janek"

def test_event_full_conflict():
    client.post("/api/v1/test/reset")
    event_id = "11111111-1111-4111-8111-111111111111"

    # Set capacity to 1
    res_admin = client.post("/api/v1/test/login-as", json={"email": "admin@example.com"})
    from app.core.database import SessionLocal, UserDB
    db = SessionLocal()
    admin_user = db.query(UserDB).filter(UserDB.email == "admin@example.com").first()
    admin_user.is_admin = True
    db.commit()
    db.close()
    
    admin_token = res_admin.json()["token"]
    client.patch(f"/api/v1/events/{event_id}", json={"capacity": 1}, headers={"Authorization": f"Bearer {admin_token}"})

    # User 1 registers
    u1_res = client.post("/api/v1/test/login-as", json={"email": "u1@example.com"})
    u1_token = u1_res.json()["token"]
    payload = {
        "role": "participant",
        "data": {
            "basic": {"firstName": "U1", "lastName": "Test", "birthDate": "2000-01-01"},
            "contact": {"email": "u1@example.com"}
        }
    }
    r1 = client.post(f"/api/v1/events/{event_id}/registrations", json=payload, headers={"Authorization": f"Bearer {u1_token}"})
    assert r1.status_code == 201

    # User 2 registers -> EVENT_FULL (409)
    u2_res = client.post("/api/v1/test/login-as", json={"email": "u2@example.com"})
    u2_token = u2_res.json()["token"]
    r2 = client.post(f"/api/v1/events/{event_id}/registrations", json=payload, headers={"Authorization": f"Bearer {u2_token}"})
    assert r2.status_code == 409
