from __future__ import annotations

import pytest
from fastapi.testclient import TestClient
from app.main import app
import os
from datetime import datetime, timedelta, timezone

os.environ["APP_ENV"] = "test"
client = TestClient(app)

def test_program_team_cannot_view_signups_or_delete_program():
    client.post("/api/v1/test/reset")
    event_id = "11111111-1111-4111-8111-111111111111"

    admin_res = client.post("/api/v1/test/login-as", json={"email": "jan.novak@skaut.cz"})
    admin_headers = {"Authorization": f"Bearer {admin_res.json()['token']}"}

    res_p = client.post(f"/api/v1/events/{event_id}/programs", json={
        "name": "Program pro test týmu",
        "startsAt": "2025-06-01T10:00:00Z",
        "endsAt": "2025-06-01T11:00:00Z",
        "location": "Místo",
        "capacity": 10
    }, headers=admin_headers)
    assert res_p.status_code == 201
    prog_id = res_p.json()["id"]

    marie_res = client.post("/api/v1/test/login-as", json={"email": "marie.skautska@skaut.cz"})
    marie_headers = {"Authorization": f"Bearer {marie_res.json()['token']}"}

    client.post(f"/api/v1/events/{event_id}/registrations", json={
        "data": {
            "basic": {"firstName": "Marie", "lastName": "Skautská", "birthDate": "1995-08-20"},
            "contact": {"email": "marie.skautska@skaut.cz"}
        },
        "role": "participant"
    }, headers=marie_headers)

    from app.core.database import SessionLocal
    from app.registrations.models import RegistrationDB
    db = SessionLocal()
    reg = db.query(RegistrationDB).filter(RegistrationDB.event_id == event_id, RegistrationDB.email == "marie.skautska@skaut.cz").first()
    if reg:
        reg.roles = "participant,program_team"
        db.commit()
    db.close()

    # Marie has program_team role. She can access occupancy (200 OK):
    occ_res = client.get(f"/api/v1/events/{event_id}/programs/occupancy", headers=marie_headers)
    assert occ_res.status_code == 200

    # But Marie CANNOT view signups list (403 FORBIDDEN):
    signups_res = client.get(f"/api/v1/events/{event_id}/programs/{prog_id}/signups", headers=marie_headers)
    assert signups_res.status_code == 403

    # And Marie CANNOT delete the program (403 FORBIDDEN):
    del_res = client.delete(f"/api/v1/events/{event_id}/programs/{prog_id}", headers=marie_headers)
    assert del_res.status_code == 403
