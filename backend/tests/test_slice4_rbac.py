from __future__ import annotations

import pytest
from fastapi.testclient import TestClient
from app.main import app
import os

os.environ["APP_ENV"] = "test"
client = TestClient(app)

def test_rbac_program_endpoints():
    client.post("/api/v1/test/reset")
    event_id = "11111111-1111-4111-8111-111111111111"

    # 1. Login as participant (Marie Skautská)
    part_res = client.post("/api/v1/test/login-as", json={"email": "marie.skautska@skaut.cz"})
    part_headers = {"Authorization": f"Bearer {part_res.json()['token']}"}

    # Participant trying to create program -> 403 Forbidden
    res_create = client.post(f"/api/v1/events/{event_id}/programs", json={
        "name": "Nepovolený program",
        "startsAt": "2025-06-01T10:00:00Z",
        "endsAt": "2025-06-01T11:00:00Z",
        "location": "Někde",
        "capacity": 10
    }, headers=part_headers)
    assert res_create.status_code == 403

    # 2. Login as admin (Jan Novák)
    admin_res = client.post("/api/v1/test/login-as", json={"email": "jan.novak@skaut.cz"})
    admin_headers = {"Authorization": f"Bearer {admin_res.json()['token']}"}

    # Admin creates program
    res_p = client.post(f"/api/v1/events/{event_id}/programs", json={
        "name": "Testovací program admina",
        "startsAt": "2025-06-01T10:00:00Z",
        "endsAt": "2025-06-01T11:00:00Z",
        "location": "Hlavní sál",
        "capacity": 10
    }, headers=admin_headers)
    assert res_p.status_code == 201
    prog_id = res_p.json()["id"]

    # Participant trying to get program signups list (GET /programs/{programId}/signups) -> 403 Forbidden
    res_signups_forbidden = client.get(f"/api/v1/events/{event_id}/programs/{prog_id}/signups", headers=part_headers)
    assert res_signups_forbidden.status_code == 403

    # Admin gets program signups list -> 200 OK
    res_signups_admin = client.get(f"/api/v1/events/{event_id}/programs/{prog_id}/signups", headers=admin_headers)
    assert res_signups_admin.status_code == 200

    # Participant trying to delete program -> 403 Forbidden
    res_del_forbidden = client.delete(f"/api/v1/events/{event_id}/programs/{prog_id}", headers=part_headers)
    assert res_del_forbidden.status_code == 403

    # Admin deletes program -> 204 No Content
    res_del_admin = client.delete(f"/api/v1/events/{event_id}/programs/{prog_id}", headers=admin_headers)
    assert res_del_admin.status_code == 204
