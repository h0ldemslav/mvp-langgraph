from __future__ import annotations

import pytest
from fastapi.testclient import TestClient
from app.main import app
import os

os.environ["APP_ENV"] = "test"
client = TestClient(app)

def test_minor_birth_date_and_adult_leader_validation():
    client.post("/api/v1/test/reset")
    event_id = "11111111-1111-4111-8111-111111111111"

    # 1. Test updating or registering leader with minor birthdate when they have members or trying to register as leader under 18
    res_leader = client.post("/api/v1/test/login-as", json={"email": "leader.test@example.com"})
    token = res_leader.json()["token"]
    headers = {"Authorization": f"Bearer {token}"}

    # Register as group_leader with minor birthdate (2010-01-01) -> should fail LEADER_MUST_BE_ADULT
    res = client.post(
        f"/api/v1/events/{event_id}/registrations",
        json={
            "role": "group_leader",
            "data": {
                "basic": {"firstName": "Mladý", "lastName": "Vedoucí", "birthDate": "2010-01-01"},
                "contact": {"email": "leader.test@example.com"}
            }
        },
        headers=headers
    )
    assert res.status_code == 409
    assert res.json()["code"] == "LEADER_MUST_BE_ADULT"
