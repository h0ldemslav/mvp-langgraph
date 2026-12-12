from datetime import datetime, timedelta
import concurrent.futures
import os
from fastapi.testclient import TestClient
from app.main import app

client = TestClient(app)
os.environ["APP_ENV"] = "test"

def test_programs_crud_and_public_catalog():
    client.post("/api/v1/test/reset")
    event_id = "11111111-1111-4111-8111-111111111111"

    # Login as admin / organizer
    res = client.post("/api/v1/test/login-as", json={"email": "jan.novak@skaut.cz"})
    token = res.json()["token"]
    headers = {"Authorization": f"Bearer {token}"}

    # 1. Create a program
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
    catalog_data = res_catalog.json()
    assert len(catalog_data["items"]) >= 1

    # 3. GET /events/{eventId}/programs/occupancy (requires program_team / organizer / admin)
    res_occ = client.get(f"/api/v1/events/{event_id}/programs/occupancy", headers=headers)
    assert res_occ.status_code == 200
    occ_data = res_occ.json()
    assert occ_data["totals"]["programCount"] >= 1
    assert occ_data["totals"]["capacity"] >= 5

    # 4. PATCH program capacity below signups -> 422 VALIDATION_ERROR (or 409 depending on OpenAPI / validation requirement)
    # First sign someone up
    user_res = client.post("/api/v1/test/login-as", json={"email": "marie.skautska@skaut.cz"})
    u_token = user_res.json()["token"]
    u_headers = {"Authorization": f"Bearer {u_token}"}
    
    # Register participant first
    client.post(f"/api/v1/events/{event_id}/registrations", json={
        "role": "participant",
        "data": {
            "basic": {"firstName": "Marie", "lastName": "Skautská", "birthDate": "1995-08-20"},
            "contact": {"email": "marie.skautska@skaut.cz"}
        }
    }, headers=u_headers)

    client.post(f"/api/v1/events/{event_id}/programs/{program_id}/signups", headers=u_headers)

    # Try patching capacity below signups -> 422 or 409
    res_patch = client.patch(f"/api/v1/events/{event_id}/programs/{program_id}", json={"capacity": 0}, headers=headers)
    assert res_patch.status_code in (409, 422)

def test_program_signup_validation_and_conflicts():
    client.post("/api/v1/test/reset")
    event_id = "11111111-1111-4111-8111-111111111111"

    # Admin creates two overlapping programs
    admin_res = client.post("/api/v1/test/login-as", json={"email": "jan.novak@skaut.cz"})
    admin_headers = {"Authorization": f"Bearer {admin_res.json()['token']}"}

    p1_res = client.post(f"/api/v1/events/{event_id}/programs", json={
        "name": "Program A",
        "startsAt": "2025-06-01T10:00:00Z",
        "endsAt": "2025-06-01T12:00:00Z",
        "location": "Místnost 1",
        "capacity": 10
    }, headers=admin_headers)
    p1_id = p1_res.json()["id"]

    p2_res = client.post(f"/api/v1/events/{event_id}/programs", json={
        "name": "Program B (Overlap)",
        "startsAt": "2025-06-01T11:00:00Z",
        "endsAt": "2025-06-01T13:00:00Z",
        "location": "Místnost 2",
        "capacity": 10
    }, headers=admin_headers)
    p2_id = p2_res.json()["id"]

    # User registration in awaiting_group status (minor without group)
    user_res = client.post("/api/v1/test/login-as", json={"email": "petr.mlady@skaut.cz"})
    u_token = user_res.json()["token"]
    u_headers = {"Authorization": f"Bearer {u_token}"}

    client.post(f"/api/v1/events/{event_id}/registrations", json={
        "role": "participant",
        "data": {
            "basic": {"firstName": "Petr", "lastName": "Mladý", "birthDate": "2010-02-10"},
            "contact": {"email": "petr.mlady@skaut.cz"}
        }
    }, headers=u_headers)

    # 1. Sign up when awaiting_group -> 409 REGISTRATION_NOT_COMPLETED
    res_signup = client.post(f"/api/v1/events/{event_id}/programs/{p1_id}/signups", headers=u_headers)
    assert res_signup.status_code == 409
    assert res_signup.json()["code"] == "REGISTRATION_NOT_COMPLETED"

    # Complete registration (join group or update birth date to adult)
    client.patch(f"/api/v1/events/{event_id}/registrations/me", json={
        "data": {"basic": {"birthDate": "2000-01-01"}}
    }, headers=u_headers)

    # 2. Now sign up for Program A -> success (201)
    res_signup_a = client.post(f"/api/v1/events/{event_id}/programs/{p1_id}/signups", headers=u_headers)
    assert res_signup_a.status_code == 201

    # 3. Sign up again -> 409 ALREADY_SIGNED_UP
    res_signup_again = client.post(f"/api/v1/events/{event_id}/programs/{p1_id}/signups", headers=u_headers)
    assert res_signup_again.status_code == 409
    assert res_signup_again.json()["code"] == "ALREADY_SIGNED_UP"

    # 4. Sign up for overlapping Program B -> 409 PROGRAM_TIME_CONFLICT with conflictingProgramId
    res_conflict = client.post(f"/api/v1/events/{event_id}/programs/{p2_id}/signups", headers=u_headers)
    assert res_conflict.status_code == 409
    err_data = res_conflict.json()
    assert err_data["code"] == "PROGRAM_TIME_CONFLICT"
    assert err_data["conflictingProgramId"] == p1_id

    # 5. Check my schedule & unsignup
    res_sched = client.get(f"/api/v1/events/{event_id}/registrations/me/schedule", headers=u_headers)
    assert res_sched.status_code == 200
    assert len(res_sched.json()["items"]) == 1

    res_unsign = client.delete(f"/api/v1/events/{event_id}/programs/{p1_id}/signups/me", headers=u_headers)
    assert res_unsign.status_code == 204

    # Now signing up for Program B should succeed because conflict is removed
    res_signup_b = client.post(f"/api/v1/events/{event_id}/programs/{p2_id}/signups", headers=u_headers)
    assert res_signup_b.status_code == 201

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

    # Create 15 users via bulk endpoint
    bulk_res = client.post(f"/api/v1/test/bulk-users", json={"count": 15})
    users = bulk_res.json()["items"]

    # Register each user for the event first
    for u in users:
        u_headers = {"Authorization": f"Bearer {u['token']}"}
        client.post(f"/api/v1/events/{event_id}/registrations", json={
            "role": "participant",
            "data": {
                "basic": {"firstName": "User", "lastName": "Test", "birthDate": "2000-01-01"},
                "contact": {"email": u["email"]}
            }
        }, headers=u_headers)

    # Concurrently attempt to sign up all 15 users for capacity 5 program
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

    # Verify final signed up count in occupancy/detail
    res_det = client.get(f"/api/v1/events/{event_id}/programs/{program_id}")
    assert res_det.json()["signedUpCount"] == 5
    assert res_det.json()["freeSpots"] == 0
