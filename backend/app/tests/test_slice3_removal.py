from __future__ import annotations

import pytest
from fastapi.testclient import TestClient
from app.main import app
import os

os.environ["APP_ENV"] = "test"
client = TestClient(app)

def test_group_member_removal_and_awaiting_group_transition():
    client.post("/api/v1/test/reset")
    event_id = "11111111-1111-4111-8111-111111111111"

    # 1. Adult leader login & registration & group creation
    res_leader = client.post("/api/v1/test/login-as", json={"email": "jan.novak@skaut.cz"})
    leader_token = res_leader.json()["token"]
    leader_headers = {"Authorization": f"Bearer {leader_token}"}

    client.post(
        f"/api/v1/events/{event_id}/registrations",
        json={
            "role": "group_leader",
            "data": {
                "basic": {"firstName": "Jan", "lastName": "Novák", "birthDate": "1990-05-15"},
                "contact": {"email": "jan.novak@skaut.cz"}
            }
        },
        headers=leader_headers
    )

    group_res = client.post(
        f"/api/v1/events/{event_id}/groups",
        json={"name": "Skautský oddíl"},
        headers=leader_headers
    )
    group_data = group_res.json()
    groupId = group_data["id"]
    joinCode = group_data["joinCode"]

    # 2. Minor member joins group (petr.mlady@skaut.cz)
    res_minor = client.post("/api/v1/test/login-as", json={"email": "petr.mlady@skaut.cz"})
    minor_token = res_minor.json()["token"]
    minor_headers = {"Authorization": f"Bearer {minor_token}"}

    client.post(
        f"/api/v1/events/{event_id}/registrations",
        json={
            "role": "participant",
            "data": {
                "basic": {"firstName": "Petr", "lastName": "Mladý", "birthDate": "2010-02-10"},
                "contact": {"email": "petr.mlady@skaut.cz"}
            }
        },
        headers=minor_headers
    )

    join_res = client.post(
        f"/api/v1/events/{event_id}/groups/join",
        json={"code": joinCode},
        headers=minor_headers
    )
    assert join_res.status_code == 200
    assert join_res.json()["status"] == "completed"
    minor_reg_id = join_res.json()["id"]

    # 3. Leader removes minor member from group
    del_res = client.delete(
        f"/api/v1/events/{event_id}/groups/{groupId}/members/{minor_reg_id}",
        headers=leader_headers
    )
    assert del_res.status_code == 204

    # 4. Check minor registration status is now awaiting_group
    check_res = client.get(
        f"/api/v1/events/{event_id}/registrations/me",
        headers=minor_headers
    )
    assert check_res.status_code == 200
    assert check_res.json()["status"] == "awaiting_group"
    assert "MINOR_REQUIRES_GROUP" in check_res.json()["blockingReasons"]
