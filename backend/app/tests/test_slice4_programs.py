from __future__ import annotations

import pytest
import concurrent.futures
from fastapi.testclient import TestClient
from app.main import app
import os

os.environ["APP_ENV"] = "test"
client = TestClient(app)

def test_programs_crud_and_public_catalog():
    client.post("/api/v1/test/reset")
    event_id = "11111111-1111-4111-8111-111111111111"

    # 1. Create program with admin
    admin_res = client.post("/api/v1/test/login-as", json={"email": "jan.novak@skaut.cz"})
    headers = {"Authorization": f"Bearer {admin_res.json()['token']}"}

    prog_payload = {
        "name": "Skautská orientace v přírodě",
        "description": "Základy práce s buzolou a mapou.",
        "startsAt": "2025-06-01T10:00:00Z",
        "endsAt": "2025-06-01T12:00:00Z",
        "location": "Lesní tábořiště",
        "capacity": 5,
        "availableForRoles": ["participant"]
    }
    res_create = client.post(f"/api/v1/events/{event_id}/programs", json=prog_payload, headers=headers)
    assert res_create.status_code == 201
    prog_data = res_create.json()
    assert prog_data["name"] == "Skautská orientace v přírodě"
    assert prog_data["capacity"] == 5
    assert prog_data["signedUpCount"] == 0
    assert prog_data["freeSpots"] == 5
    assert prog_data["fillRate"] == 0.0

    program_id = prog_data["id"]

    # 2. GET /events/{eventId}/programs without auth (public catalog)
    res_catalog = client.get(f"/api/v1/events/{event_id}/programs")
    assert res_catalog.status_code == 200
    assert len(res_catalog.json()["items"]) >= 1

    # 3. GET occupancy without osobní údaje
    res_occ = client.get(f"/api/v1/events/{event_id}/programs/occupancy", headers=headers)
    assert res_occ.status_code == 200
    assert "items" in res_occ.json()
    assert "totals" in res_occ.json()

def test_concurrent_program_signups_load():
    client.post("/api/v1/test/reset")
    event_id = "11111111-1111-4111-8111-111111111111"

    admin_res = client.post("/api/v1/test/login-as", json={"email": "jan.novak@skaut.cz"})
    admin_headers = {"Authorization": f"Bearer {admin_res.json()['token']}"}

    p_res = client.post(f"/api/v1/events/{event_id}/programs", json={
        "name": "Limitovaný workshop",
        "startsAt": "2025-06-02T14:00:00Z",
        "endsAt": "2025-06-02T16:00:00Z",
        "location": "Stan 1",
        "capacity": 5
    }, headers=admin_headers)
    program_id = p_res.json()["id"]

    bulk_res = client.post(f"/api/v1/test/bulk-users", json={"count": 15})
    users = bulk_res.json()["users"]

    for u in users:
        u_headers = {"Authorization": f"Bearer {u['token']}"}
        client.post(f"/api/v1/events/{event_id}/registrations", json={
            "role": "participant",
            "data": {
                "basic": {"firstName": "User", "lastName": "Test", "birthDate": "2000-01-01"},
                "contact": {"email": u["email"]}
            }
        }, headers=u_headers)

    def attempt_signup(token):
        c = TestClient(app)
        res = c.post(
            f"/api/v1/events/{event_id}/programs/{program_id}/signups",
            headers={"Authorization": f"Bearer {token}"}
        )
        return res.status_code

    with concurrent.futures.ThreadPoolExecutor(max_workers=10) as executor:
        futures = [executor.submit(attempt_signup, u["token"]) for u in users]
        results = [f.result() for f in concurrent.futures.as_completed(futures)]

    success_count = sum(1 for status in results if status == 201)
    full_count = sum(1 for status in results if status == 409)

    assert success_count == 5
    assert full_count == 10

    res_det = client.get(f"/api/v1/events/{event_id}/programs/{program_id}")
    assert res_det.json()["signedUpCount"] == 5
