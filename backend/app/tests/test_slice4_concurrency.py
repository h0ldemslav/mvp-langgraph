from __future__ import annotations

import pytest
import concurrent.futures
from fastapi.testclient import TestClient
from app.main import app
import os

os.environ["APP_ENV"] = "test"
client = TestClient(app)

def test_concurrent_program_signups_load():
    client.post("/api/v1/test/reset")

    # 1. Login admin & create a program with very small capacity (e.g., 2)
    res_admin = client.post("/api/v1/test/login-as", json={"email": "jan.novak@skaut.cz"})
    admin_token = res_admin.json()["token"]
    admin_headers = {"Authorization": f"Bearer {admin_token}"}
    ev_id = "11111111-1111-4111-8111-111111111111"

    prog_payload = {
        "name": "Zátěžový program",
        "startsAt": "2025-07-03T10:00:00Z",
        "endsAt": "2025-07-03T12:00:00Z",
        "location": "Lesní tábořiště",
        "capacity": 2,
        "availableForRoles": ["participant"]
    }
    res_prog = client.post(f"/api/v1/events/{ev_id}/programs", json=prog_payload, headers=admin_headers)
    assert res_prog.status_code == 201
    prog_id = res_prog.json()["id"]

    # 2. Create 10 bulk users and register them
    res_bulk = client.post("/api/v1/test/bulk-users", json={"count": 10})
    assert res_bulk.status_code == 201
    users = res_bulk.json()["users"]

    tokens = []
    for u in users:
        res_login = client.post("/api/v1/test/login-as", json={"email": u["email"]})
        t = res_login.json()["token"]
        tokens.append(t)
        # Register user for event
        client.post(f"/api/v1/events/{ev_id}/registrations", json={
            "role": "participant",
            "data": {
                "basic": {"firstName": u["firstName"], "lastName": u["lastName"], "birthDate": "2000-01-01"},
                "contact": {"email": u["email"]}
            }
        }, headers={"Authorization": f"Bearer {t}"})

    # 3. Concurrently sign up all 10 users to capacity 2 program
    def try_signup(token):
        c = TestClient(app)
        r = c.post(
            f"/api/v1/events/{ev_id}/programs/{prog_id}/signups",
            headers={"Authorization": f"Bearer {token}"}
        )
        return r.status_code

    with concurrent.futures.ThreadPoolExecutor(max_workers=5) as executor:
        futures = [executor.submit(try_signup, t) for t in tokens]
        results = [f.result() for f in concurrent.futures.as_completed(futures)]

    success_count = sum(1 for status in results if status == 201)
    full_count = sum(1 for status in results if status == 409)

    assert success_count == 2
    assert full_count == 8
