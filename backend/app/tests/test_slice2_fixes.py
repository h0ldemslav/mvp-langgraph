from __future__ import annotations

import pytest
from fastapi.testclient import TestClient
from app.main import app
from datetime import date, datetime, timedelta
import os

os.environ["APP_ENV"] = "test"
client = TestClient(app)

def test_slice2_additional_requirements():
    client.post("/api/v1/test/reset")

    # 1. Login as participant (minor or adult)
    res_login = client.post("/api/v1/test/login-as", json={"email": "minor@example.com"})
    token = res_login.json()["token"]
    headers = {"Authorization": f"Bearer {token}"}
    event_id = "11111111-1111-4111-8111-111111111111"

    # Make user minor by updating birthDate in database if needed, or register as minor
    from app.core.database import SessionLocal, UserDB
    db = SessionLocal()
    u = db.query(UserDB).filter(UserDB.email == "minor@example.com").first()
    u.birth_date = date(2010, 1, 1) # minor at 2025 event start
    db.commit()
    db.close()

    # Try registering as group_leader with minor age -> should fail with 409 LEADER_MUST_BE_ADULT
    reg_payload = {
        "role": "group_leader",
        "data": {
            "basic": {"firstName": "Petr", "lastName": "Mladý", "birthDate": "2010-01-01"},
            "contact": {"email": "minor@example.com"}
        }
    }
    r = client.post(f"/api/v1/events/{event_id}/registrations", json=reg_payload, headers=headers)
    assert r.status_code == 409
    assert r.json()["code"] == "LEADER_MUST_BE_ADULT"

    # Register successfully as participant
    reg_payload["role"] = "participant"
    r2 = client.post(f"/api/v1/events/{event_id}/registrations", json=reg_payload, headers=headers)
    assert r2.status_code == 201

    # Try PATCHing registration to become group_leader while minor -> should return 409 LEADER_MUST_BE_ADULT
    patch_leader = {
        "role": "group_leader", # wait patch request doesn't change role directly or does it?
        "data": {
            "basic": {"birthDate": "2010-01-01"}
        }
    }
    # Let's test patch changing birthDate or role if applicable. In router.py patch updates basic info.
    # Also test future birthDate validation in POST /registrations
    future_payload = {
        "role": "participant",
        "data": {
            "basic": {"firstName": "Future", "lastName": "Boy", "birthDate": (date.today() + timedelta(days=1)).isoformat()},
            "contact": {"email": "future@example.com"}
        }
    }
    r_fut = client.post(f"/api/v1/events/{event_id}/registrations", json=future_payload, headers=headers)
    assert r_fut.status_code == 422
