import pytest
from fastapi.testclient import TestClient
from app.main import app

client = TestClient(app)

def test_leader_must_be_adult_on_patch():
    client.post("/api/v1/test/reset")
    
    # Login as adult user
    res = client.post("/api/v1/test/login-as", json={"email": "jan.novak@skaut.cz"})
    token = res.json()["token"]
    headers = {"Authorization": f"Bearer {token}"}
    event_id = "11111111-1111-4111-8111-111111111111"

    # Register as group_leader successfully
    payload = {
        "role": "group_leader",
        "data": {
            "basic": {"firstName": "Jan", "lastName": "Novák", "birthDate": "1990-05-15"},
            "contact": {"email": "jan.novak@skaut.cz"}
        }
    }
    r = client.post(f"/api/v1/events/{event_id}/registrations", json=payload, headers=headers)
    assert r.status_code == 201

    # Now patch birthDate to make them a minor (e.g. 2015-01-01)
    patch_payload = {
        "data": {
            "basic": {
                "birthDate": "2015-01-01"
            }
        }
    }
    r_patch = client.patch(f"/api/v1/events/{event_id}/registrations/me", json=patch_payload, headers=headers)
    assert r_patch.status_code == 409
    assert r_patch.json()["code"] == "LEADER_MUST_BE_ADULT"

def test_event_date_validation_registration_closes():
    client.post("/api/v1/test/reset")
    res = client.post("/api/v1/test/login-as", json={"email": "jan.novak@skaut.cz"})
    token = res.json()["token"]
    headers = {"Authorization": f"Bearer {token}"}

    # Try creating event where registrationClosesAt is after endDate
    event_payload = {
        "name": "Invalid Event",
        "startDate": "2025-06-01T09:00:00Z",
        "endDate": "2025-06-05T17:00:00Z",
        "registrationOpensAt": "2025-01-01T00:00:00Z",
        "registrationClosesAt": "2025-06-06T00:00:00Z", # after endDate!
        "organizerUserIds": ["11111111-1111-4111-8111-111111111111"]
    }
    r = client.post("/api/v1/events", json=event_payload, headers=headers)
    assert r.status_code == 422


def test_registration_closed_utc_timezone_offset():
    from datetime import datetime, timedelta, timezone
    from app.core.database import SessionLocal, UserDB

    client.post("/api/v1/test/reset")
    res = client.post("/api/v1/test/login-as", json={"email": "jan.novak@skaut.cz"})
    db = SessionLocal()
    user = db.query(UserDB).filter(UserDB.email == "jan.novak@skaut.cz").first()
    user.is_admin = True
    user_id = str(user.id)
    db.commit()
    db.close()

    res = client.post("/api/v1/test/login-as", json={"email": "jan.novak@skaut.cz"})
    token = res.json()["token"]
    headers = {"Authorization": f"Bearer {token}"}

    # Close 10 minutes ago in UTC, but formatted with +02:00 offset so naive wall-clock looks in the future
    now_utc = datetime.now(timezone.utc)
    plus_two = timezone(timedelta(hours=2))
    closed_utc = now_utc - timedelta(minutes=10)
    opens_utc = now_utc - timedelta(hours=5)
    start_utc = now_utc + timedelta(days=1)
    end_utc = now_utc + timedelta(days=3)

    ev_res = client.post(
        "/api/v1/events",
        json={
            "name": "TZ Closed Event",
            "startDate": start_utc.astimezone(plus_two).isoformat(),
            "endDate": end_utc.astimezone(plus_two).isoformat(),
            "registrationOpensAt": opens_utc.astimezone(plus_two).isoformat(),
            "registrationClosesAt": closed_utc.astimezone(plus_two).isoformat(),
            "organizerUserIds": [user_id],
        },
        headers=headers,
    )
    assert ev_res.status_code == 201
    ev_json = ev_res.json()
    assert ev_json["registrationClosesAt"].endswith("Z")

    reg_res = client.post(
        f"/api/v1/events/{ev_json['id']}/registrations",
        json={
            "role": "participant",
            "data": {
                "basic": {"firstName": "Jan", "lastName": "Novák", "birthDate": "1990-05-15"},
                "contact": {"email": "jan.novak@skaut.cz"},
            },
        },
        headers=headers,
    )
    assert reg_res.status_code == 409
    assert reg_res.json()["code"] == "REGISTRATION_CLOSED"
