from __future__ import annotations

import pytest
from fastapi.testclient import TestClient
from app.main import app
import os

os.environ["APP_ENV"] = "test"
client = TestClient(app)

def test_program_time_bounds_and_capacity_validation():
    client.post("/api/v1/test/reset")
    ev_id = "11111111-1111-4111-8111-111111111111"

    admin_res = client.post("/api/v1/test/login-as", json={"email": "jan.novak@skaut.cz"})
    headers = {"Authorization": f"Bearer {admin_res.json()['token']}"}

    # Try creating a program outside event range (e.g., 2025-05-20)
    bad_prog = {
        "name": "Mimo termín",
        "startsAt": "2025-05-20T10:00:00Z",
        "endsAt": "2025-05-20T12:00:00Z",
        "location": "Místo",
        "capacity": 10
    }
    res = client.post(f"/api/v1/events/{ev_id}/programs", json=bad_prog, headers=headers)
    assert res.status_code == 422

    # Try patch capacity below 1 (should return 422 VALIDATION_ERROR per openAPI)
    good_prog = {
        "name": "Platný program",
        "startsAt": "2025-06-02T10:00:00Z",
        "endsAt": "2025-06-02T12:00:00Z",
        "location": "Místo",
        "capacity": 10
    }
    res_p = client.post(f"/api/v1/events/{ev_id}/programs", json=good_prog, headers=headers)
    assert res_p.status_code == 201
    pid = res_p.json()["id"]

    res_patch = client.patch(f"/api/v1/events/{ev_id}/programs/{pid}", json={"capacity": 0}, headers=headers)
    assert res_patch.status_code in (409, 422)
