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

def test_group_full_and_max_group_size():
    client.post("/api/v1/test/reset")
    
    # 1. Create an event with maxGroupSize = 2 (leader + 1 member) using admin
    res_admin = client.post("/api/v1/test/login-as", json={"email": "jan.novak@skaut.cz"})
    admin_headers = {"Authorization": f"Bearer {res_admin.json()['token']}"}

    event_payload = {
        "name": "Akce s malou skupinou",
        "startDate": "2035-07-01T09:00:00Z",
        "endDate": "2035-07-05T17:00:00Z",
        "registrationOpensAt": "2025-01-01T00:00:00Z",
        "registrationClosesAt": "2035-07-05T17:00:00Z",
        "capacity": 50,
        "maxGroupSize": 2,
        "organizerUserIds": [res_admin.json()["user"]["id"]],
        "openRoles": ["participant", "group_leader"]
    }
    res_ev = client.post("/api/v1/events", json=event_payload, headers=admin_headers)
    assert res_ev.status_code == 201
    ev_id = res_ev.json()["id"]

    # 2. Leader registers & creates group
    res_leader = client.post("/api/v1/test/login-as", json={"email": "leader2@example.com"})
    leader_headers = {"Authorization": f"Bearer {res_leader.json()['token']}"}
    res_reg = client.post(f"/api/v1/events/{ev_id}/registrations", json={
        "role": "group_leader",
        "data": {
            "basic": {"firstName": "Vedoucí", "lastName": "Dva", "birthDate": "1985-01-01"},
            "contact": {"email": "leader2@example.com", "phone": "+420111222333"}
        }
    }, headers=leader_headers)
    assert res_reg.status_code == 201

    res_group = client.post(f"/api/v1/events/{ev_id}/groups", json={"name": "Malá družina"}, headers=leader_headers)
    assert res_group.status_code == 201
    join_code = res_group.json()["joinCode"]

    # 3. First member joins successfully
    res_m1 = client.post("/api/v1/test/login-as", json={"email": "member1@example.com"})
    m1_headers = {"Authorization": f"Bearer {res_m1.json()['token']}"}
    res_reg_m1 = client.post(f"/api/v1/events/{ev_id}/registrations", json={
        "role": "participant",
        "data": {
            "basic": {"firstName": "Člen", "lastName": "Jedna", "birthDate": "2010-01-01"},
            "contact": {"email": "member1@example.com", "phone": "+420444555666"}
        }
    }, headers=m1_headers)
    assert res_reg_m1.status_code == 201
    r_join1 = client.post(f"/api/v1/events/{ev_id}/groups/join", json={"code": join_code}, headers=m1_headers)
    assert r_join1.status_code == 200

    # 4. Second member tries to join -> GROUP_FULL (409)
    res_m2 = client.post("/api/v1/test/login-as", json={"email": "member2@example.com"})
    m2_headers = {"Authorization": f"Bearer {res_m2.json()['token']}"}
    res_reg_m2 = client.post(f"/api/v1/events/{ev_id}/registrations", json={
        "role": "participant",
        "data": {
            "basic": {"firstName": "Člen", "lastName": "Dva", "birthDate": "2011-01-01"},
            "contact": {"email": "member2@example.com", "phone": "+420777888999"}
        }
    }, headers=m2_headers)
    assert res_reg_m2.status_code == 201
    r_join2 = client.post(f"/api/v1/events/{ev_id}/groups/join", json={"code": join_code}, headers=m2_headers)
    assert r_join2.status_code == 409
    assert r_join2.json()["code"] == "GROUP_FULL"
