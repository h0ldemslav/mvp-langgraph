import pytest
from fastapi.testclient import TestClient
from app.main import app
import os

os.environ["APP_ENV"] = "test"
client = TestClient(app)

def test_minor_requires_group_and_leader_validation():
    client.post("/api/v1/test/reset")
    event_id = "11111111-1111-4111-8111-111111111111"

    # 1. Register minor without groupCode -> awaiting_group with MINOR_REQUIRES_GROUP
    res_user = client.post("/api/v1/test/login-as", json={"email": "minor@example.com"})
    token = res_user.json()["token"]
    headers = {"Authorization": f"Bearer {token}"}

    payload = {
        "role": "participant",
        "data": {
            "basic": {
                "firstName": "Mladý",
                "lastName": "Skaut",
                "birthDate": "2015-01-01" # 10 years old at 2025-06-01
            },
            "contact": {
                "email": "minor@example.com",
                "phone": "+420123456789"
            }
        }
    }
    res = client.post(f"/api/v1/events/{event_id}/registrations", json=payload, headers=headers)
    assert res.status_code == 201
    data = res.json()
    assert data["status"] == "awaiting_group"
    assert "MINOR_REQUIRES_GROUP" in data["blockingReasons"]

    # 2. Try registering minor as group_leader -> LEADER_MUST_BE_ADULT (409)
    res_minor_leader = client.post("/api/v1/test/login-as", json={"email": "minorleader@example.com"})
    minor_leader_token = res_minor_leader.json()["token"]
    payload_leader = {
        "role": "group_leader",
        "data": {
            "basic": {
                "firstName": "Mladý",
                "lastName": "Vedoucí",
                "birthDate": "2015-01-01"
            },
            "contact": {
                "email": "minorleader@example.com",
                "phone": "+420123456789"
            }
        }
    }
    res_lead = client.post(f"/api/v1/events/{event_id}/registrations", json=payload_leader, headers={"Authorization": f"Bearer {minor_leader_token}"})
    assert res_lead.status_code == 409

def test_group_lifecycle_and_member_removal():
    client.post("/api/v1/test/reset")
    event_id = "11111111-1111-4111-8111-111111111111"

    # 1. Adult registers as group_leader
    res_leader = client.post("/api/v1/test/login-as", json={"email": "leader@example.com"})
    leader_token = res_leader.json()["token"]
    leader_headers = {"Authorization": f"Bearer {leader_token}"}

    reg_leader_payload = {
        "role": "group_leader",
        "data": {
            "basic": {"firstName": "Dospělý", "lastName": "Vedoucí", "birthDate": "1990-01-01"},
            "contact": {"email": "leader@example.com", "phone": "+420111222333"}
        }
    }
    r = client.post(f"/api/v1/events/{event_id}/registrations", json=reg_leader_payload, headers=leader_headers)
    assert r.status_code == 201

    # 2. Leader creates group
    group_payload = {"name": "1. skautský oddíl"}
    res_group = client.post(f"/api/v1/events/{event_id}/groups", json=group_payload, headers=leader_headers)
    assert res_group.status_code == 201
    group_data = res_group.json()
    group_id = group_data["id"]
    join_code = group_data["joinCode"]
    assert len(join_code) == 6

    # 3. Minor registers without group
    res_minor = client.post("/api/v1/test/login-as", json={"email": "member@example.com"})
    minor_token = res_minor.json()["token"]
    minor_headers = {"Authorization": f"Bearer {minor_token}"}

    reg_minor_payload = {
        "role": "participant",
        "data": {
            "basic": {"firstName": "Člen", "lastName": "Nezletilý", "birthDate": "2012-01-01"},
            "contact": {"email": "member@example.com", "phone": "+420444555666"}
        }
    }
    r_min = client.post(f"/api/v1/events/{event_id}/registrations", json=reg_minor_payload, headers=minor_headers)
    assert r_min.status_code == 201
    minor_reg_id = r_min.json()["id"]
    assert r_min.json()["status"] == "awaiting_group"

    # 4. Minor joins group via joinCode
    res_join = client.post(f"/api/v1/events/{event_id}/groups/join", json={"code": join_code}, headers=minor_headers)
    assert res_join.status_code == 200
    assert res_join.json()["status"] == "completed"
    assert res_join.json()["groupId"] == group_id

    # 5. Leader checks group detail
    res_detail = client.get(f"/api/v1/events/{event_id}/groups/{group_id}", headers=leader_headers)
    assert res_detail.status_code == 200
    assert len(res_detail.json()["members"]) == 2

    # 6. Leader removes member from group -> member returns to awaiting_group
    res_remove = client.delete(f"/api/v1/events/{event_id}/groups/{group_id}/members/{minor_reg_id}", headers=leader_headers)
    assert res_remove.status_code == 204

    res_minor_me = client.get(f"/api/v1/events/{event_id}/registrations/me", headers=minor_headers)
    assert res_minor_me.status_code == 200
    assert res_minor_me.json()["status"] == "awaiting_group"
    assert "MINOR_REQUIRES_GROUP" in res_minor_me.json()["blockingReasons"]
    assert res_minor_me.json()["groupId"] is None

    # 7. Leader tries to remove themselves while leader has no members -> wait, if member count is 1 (leader), removal allowed or leader_has_members if other members exist. Leader has 1 member now, so removing leader succeeds.
    leader_reg_id = group_data["leaderRegistrationId"]
    res_remove_leader = client.delete(f"/api/v1/events/{event_id}/groups/{group_id}/members/{leader_reg_id}", headers=leader_headers)
    assert res_remove_leader.status_code == 204
