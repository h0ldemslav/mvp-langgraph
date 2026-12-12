from __future__ import annotations

import pytest
from fastapi.testclient import TestClient
from app.main import app
import os

os.environ["APP_ENV"] = "test"
client = TestClient(app)

def test_minor_requires_group_and_leader_validation():
    client.post("/api/v1/test/reset")
    event_id = "11111111-1111-4111-8111-111111111111"

    # 1. Login as minor user (Petr Mladý, born 2010-02-10)
    res = client.post("/api/v1/test/login-as", json={"email": "petr.mlady@skaut.cz"})
    token = res.json()["token"]
    headers = {"Authorization": f"Bearer {token}"}

    # Register minor without groupCode -> should get status 201 with status=awaiting_group and blockingReasons=['MINOR_REQUIRES_GROUP']
    reg_res = client.post(
        f"/api/v1/events/{event_id}/registrations",
        json={
            "role": "participant",
            "data": {
                "basic": {"firstName": "Petr", "lastName": "Mladý", "birthDate": "2010-02-10"},
                "contact": {"email": "petr.mlady@skaut.cz"}
            }
        },
        headers=headers
    )
    assert reg_res.status_code == 201
    data = reg_res.json()
    assert data["status"] == "awaiting_group"
    assert "MINOR_REQUIRES_GROUP" in data["blockingReasons"]

    # 2. Minor trying to register as group_leader -> HTTP 409 LEADER_MUST_BE_ADULT
    res_other = client.post("/api/v1/test/login-as", json={"email": "other.minor@skaut.cz"})
    other_token = res_other.json()["token"]
    other_headers = {"Authorization": f"Bearer {other_token}"}

    leader_reg = client.post(
        f"/api/v1/events/{event_id}/registrations",
        json={
            "role": "group_leader",
            "data": {
                "basic": {"firstName": "Mladý", "lastName": "Vedoucí", "birthDate": "2012-05-15"},
                "contact": {"email": "other.minor@skaut.cz"}
            }
        },
        headers=other_headers
    )
    assert leader_reg.status_code == 409
    assert leader_reg.json()["code"] == "LEADER_MUST_BE_ADULT"
