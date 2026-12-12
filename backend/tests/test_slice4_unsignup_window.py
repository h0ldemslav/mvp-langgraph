from __future__ import annotations

import pytest
from fastapi.testclient import TestClient
from app.main import app
import os

os.environ["APP_ENV"] = "test"
client = TestClient(app)

def test_unsignup_unregistered_user_returns_404():
    client.post("/api/v1/test/reset")
    ev_id = "11111111-1111-4111-8111-111111111111"

    # Create program as admin
    admin_res = client.post("/api/v1/test/login-as", json={"email": "jan.novak@skaut.cz"})
    admin_headers = {"Authorization": f"Bearer {admin_res.json()['token']}"}
    prog_res = client.post(f"/api/v1/events/{ev_id}/programs", json={
        "name": "Test Program",
        "startsAt": "2025-06-05T10:00:00Z",
        "endsAt": "2025-06-05T12:00:00Z",
        "location": "Místnost 1",
        "capacity": 10
    }, headers=admin_headers)
    prog_id = prog_res.json()["id"]

    # Login as a user who has NOT registered for the event
    user_res = client.post("/api/v1/test/login-as", json={"email": "marie.skautska@skaut.cz"})
    user_token = user_res.json()["token"]
    user_headers = {"Authorization": f"Bearer {user_token}"}

    # Attempt to unsignup without event registration
    res = client.delete(f"/api/v1/events/{ev_id}/programs/{prog_id}/signups/me", headers=user_headers)
    # Must return 404 NOT_FOUND (not 409 PROGRAM_SELECTION_CLOSED)
    assert res.status_code == 404
    assert res.json()["code"] == "NOT_FOUND"
