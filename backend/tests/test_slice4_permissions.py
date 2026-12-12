from __future__ import annotations

import pytest
from fastapi.testclient import TestClient
from app.main import app
import os

os.environ["APP_ENV"] = "test"
client = TestClient(app)

def test_program_team_access_and_permissions():
    client.post("/api/v1/test/reset")
    event_id = "11111111-1111-4111-8111-111111111111"

    # Login as normal user (Marie Skautská)
    user_res = client.post("/api/v1/test/login-as", json={"email": "marie.skautska@skaut.cz"})
    user_headers = {"Authorization": f"Bearer {user_res.json()['token']}"}

    # Try creating program as normal user -> 403
    prog_payload = {
        "name": "Test Program",
        "startsAt": "2025-06-01T10:00:00Z",
        "endsAt": "2025-06-01T12:00:00Z",
        "location": "Zasedačka",
        "capacity": 10,
        "availableForRoles": ["participant"]
    }
    res = client.post(f"/api/v1/events/{event_id}/programs", json=prog_payload, headers=user_headers)
    assert res.status_code == 403

    # Login as admin (Jan Novák)
    admin_res = client.post("/api/v1/test/login-as", json={"email": "jan.novak@skaut.cz"})
    admin_headers = {"Authorization": f"Bearer {admin_res.json()['token']}"}

    # Create program as admin
    res = client.post(f"/api/v1/events/{event_id}/programs", json=prog_payload, headers=admin_headers)
    assert res.status_code == 201
    prog_id = res.json()["id"]

    # Try accessing signups list as normal user -> 403
    res_signups = client.get(f"/api/v1/events/{event_id}/programs/{prog_id}/signups", headers=user_headers)
    assert res_signups.status_code == 403

    # Access signups list as admin -> 200
    res_signups_admin = client.get(f"/api/v1/events/{event_id}/programs/{prog_id}/signups", headers=admin_headers)
    assert res_signups_admin.status_code == 200
    assert "items" in res_signups_admin.json()

    # Try deleting program as normal user -> 403
    res_del = client.delete(f"/api/v1/events/{event_id}/programs/{prog_id}", headers=user_headers)
    assert res_del.status_code == 403

    # Delete program as admin -> 204
    res_del_admin = client.delete(f"/api/v1/events/{event_id}/programs/{prog_id}", headers=admin_headers)
    assert res_del_admin.status_code == 204
