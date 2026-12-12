from __future__ import annotations

import pytest
from fastapi.testclient import TestClient
from app.main import app
import os

os.environ["APP_ENV"] = "test"
client = TestClient(app)

def test_available_for_roles_validation():
    client.post("/api/v1/test/reset")
    event_id = "11111111-1111-4111-8111-111111111111"
    admin_res = client.post("/api/v1/test/login-as", json={"email": "jan.novak@skaut.cz"})
    admin_headers = {"Authorization": f"Bearer {admin_res.json()['token']}"}

    # Invalid role value -> 422
    res_inv = client.post(f"/api/v1/events/{event_id}/programs", json={
        "name": "Invalid Role Program",
        "startsAt": "2025-06-01T10:00:00Z",
        "endsAt": "2025-06-01T11:00:00Z",
        "location": "Místo",
        "capacity": 10,
        "availableForRoles": ["string"]
    }, headers=admin_headers)
    assert res_inv.status_code == 422

    # Duplicate roles -> 422
    res_dup = client.post(f"/api/v1/events/{event_id}/programs", json={
        "name": "Duplicate Role Program",
        "startsAt": "2025-06-01T10:00:00Z",
        "endsAt": "2025-06-01T11:00:00Z",
        "location": "Místo",
        "capacity": 10,
        "availableForRoles": ["participant", "participant"]
    }, headers=admin_headers)
    assert res_dup.status_code == 422

    # Valid unique roles -> 201
    res_ok = client.post(f"/api/v1/events/{event_id}/programs", json={
        "name": "Valid Role Program",
        "startsAt": "2025-06-01T10:00:00Z",
        "endsAt": "2025-06-01T11:00:00Z",
        "location": "Místo",
        "capacity": 10,
        "availableForRoles": ["participant", "group_leader"]
    }, headers=admin_headers)
    assert res_ok.status_code == 201
