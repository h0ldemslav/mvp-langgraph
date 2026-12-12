import pytest
from fastapi.testclient import TestClient
from app.main import app
import os

os.environ["APP_ENV"] = "test"
client = TestClient(app)

def test_registration_with_group_code_directly():
    client.post("/api/v1/test/reset")
    event_id = "11111111-1111-4111-8111-111111111111"

    # 1. Adult registers as group_leader and creates group
    res_leader = client.post("/api/v1/test/login-as", json={"email": "directleader@example.com"})
    leader_headers = {"Authorization": f"Bearer {res_leader.json()['token']}"}
    client.post(f"/api/v1/events/{event_id}/registrations", json={
        "role": "group_leader",
        "data": {
            "basic": {"firstName": "Vedoucí", "lastName": "Přímý", "birthDate": "1990-01-01"},
            "contact": {"email": "directleader@example.com"}
        }
    }, headers=leader_headers)

    res_group = client.post(f"/api/v1/events/{event_id}/groups", json={"name": "Přímá skupina"}, headers=leader_headers)
    assert res_group.status_code == 201
    join_code = res_group.json()["joinCode"]

    # 2. Minor registers directly with groupCode -> status completed, groupId assigned
    res_minor = client.post("/api/v1/test/login-as", json={"email": "directminor@example.com"})
    minor_headers = {"Authorization": f"Bearer {res_minor.json()['token']}"}

    reg_payload = {
        "role": "participant",
        "groupCode": join_code,
        "data": {
            "basic": {"firstName": "Nezletilý", "lastName": "S Kódem", "birthDate": "2012-05-15"},
            "contact": {"email": "directminor@example.com"}
        }
    }
    res_reg = client.post(f"/api/v1/events/{event_id}/registrations", json=reg_payload, headers=minor_headers)
    assert res_reg.status_code == 201
    data = res_reg.json()
    assert data["status"] == "completed"
    assert data["groupId"] == res_group.json()["id"]
    assert not data["blockingReasons"]
