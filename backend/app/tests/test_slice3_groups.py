from __future__ import annotations

import pytest
from fastapi.testclient import TestClient
from app.main import app
import os

os.environ["APP_ENV"] = "test"
client = TestClient(app)

def test_group_full_and_max_group_size():
    client.post("/api/v1/test/reset")

    # 1. Create an event with maxGroupSize = 2 (leader + 1 member) using admin
    res_admin = client.post("/api/v1/test/login-as", json={"email": "jan.novak@skaut.cz"})
    admin_headers = {"Authorization": f"Bearer {res_admin.json()['token']}"}

    event_payload = {
        "name": "Akce s malou skupinou",
        "startDate": "2025-07-01T09:00:00Z",
        "endDate": "2025-07-05T17:00:00Z",
        "registrationOpensAt": "2025-01-01T00:00:00Z",
        "registrationClosesAt": "2025-07-05T17:00:00Z",
        "capacity": 50,
        "maxGroupSize": 2,
        "organizerUserIds": [res_admin.json()["user"]["id"]],
        "openRoles": ["participant", "group_leader"]
    }
    res_ev = client.post("/api/v1/events", json=event_payload, headers=admin_headers)
    assert res_ev.status_code == 201
    ev_id = res_ev.json()["id"]

    # 2. Leader registers & creates group
    res_leader = client.post("/api/v1/test/login-as", json={"email": "leader2@example.com"})
    leader_headers = {"Authorization": f"Bearer {res_leader.json()['token']}"}
    client.post(f"/api/v1/events/{ev_id}/registrations", json={
        "role": "group_leader",
        "data": {
            "basic": {"firstName": "Vedoucí", "lastName": "Dva", "birthDate": "1985-01-01"},
            "contact": {"email": "leader2@example.com", "phone": "+420111222333"}
        }
    }, headers=leader_headers)

    res_group = client.post(f"/api/v1/events/{ev_id}/groups", json={"name": "Malá družina"}, headers=leader_headers)
    assert res_group.status_code == 201
