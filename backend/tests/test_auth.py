import pytest
from fastapi.testclient import TestClient
from app.main import app
import os

os.environ["APP_ENV"] = "test"

client = TestClient(app)

def test_skautis_mock_flow():
    client.post("/api/v1/test/reset")
    
    # Get persons
    response = client.get("/api/v1/auth/skautis-mock/persons")
    assert response.status_code == 200
    persons = response.json()["items"]
    assert len(persons) > 0
    person_id = persons[0]["personId"]
    
    # Login
    response = client.post("/api/v1/auth/skautis-mock/login", json={"personId": person_id})
    assert response.status_code == 200
    token = response.json()["token"]
    
    # Auth me
    response = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert response.status_code == 200
    assert response.json()["user"]["personId"] == person_id
    
    # Logout
    response = client.post("/api/v1/auth/logout", headers={"Authorization": f"Bearer {token}"})
    assert response.status_code == 204
    
    # Auth me again (should fail)
    response = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert response.status_code == 401
