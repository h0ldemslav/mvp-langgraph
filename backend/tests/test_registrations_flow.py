import pytest
from fastapi.testclient import TestClient
from app.main import app

client = TestClient(app)

def test_registration_flow():
    # 0. Reset database for clean isolation
    client.post("/api/v1/test/reset")

    # 1. Login as user
    persons_res = client.get("/api/v1/auth/skautis-mock/persons")
    person = persons_res.json()["items"][1] # Marie Skautská
    
    login_res = client.post("/api/v1/auth/skautis-mock/login", json={"personId": person["personId"]})
    token = login_res.json()["token"]
    headers = {"Authorization": f"Bearer {token}"}

    event_id = "11111111-1111-4111-8111-111111111111"

    # 2. Register for event
    reg_payload = {
        "role": "participant",
        "groupCode": None,
        "data": {
            "basic": {
                "firstName": person["firstName"],
                "lastName": person["lastName"],
                "birthDate": person["birthDate"]
            },
            "contact": {
                "email": person["email"],
                "phone": "+420123456789"
            },
            "health": {
                "conditions": "Žádné",
                "allergies": "Pyel",
                "medications": "Žádné"
            },
            "diet": {
                "notes": "Bez omezení"
            }
        }
    }

    res = client.post(f"/api/v1/events/{event_id}/registrations", json=reg_payload, headers=headers)
    assert res.status_code == 201
    data = res.json()
    assert "code" in data
    assert len(data["code"]) == 8
    reg_id = data["id"]

    # 3. Duplicate registration should return 409 ALREADY_REGISTERED
    res_dup = client.post(f"/api/v1/events/{event_id}/registrations", json=reg_payload, headers=headers)
    assert res_dup.status_code == 409
    dup_data = res_dup.json()
    assert dup_data["code"] == "ALREADY_REGISTERED"
    assert dup_data["existingRegistrationId"] == reg_id

    # 4. Get own registration
    res_me = client.get(f"/api/v1/events/{event_id}/registrations/me", headers=headers)
    assert res_me.status_code == 200
    assert res_me.json()["id"] == reg_id

    # 5. Patch own registration
    patch_payload = {
        "data": {
            "contact": {
                "email": "nova.marie@skaut.cz",
                "phone": "+420999888777"
            }
        }
    }
    res_patch = client.patch(f"/api/v1/events/{event_id}/registrations/me", json=patch_payload, headers=headers)
    assert res_patch.status_code == 200
    assert res_patch.json()["data"]["contact"]["email"] == "nova.marie@skaut.cz"
    assert res_patch.json()["data"]["contact"]["phone"] == "+420999888777"
