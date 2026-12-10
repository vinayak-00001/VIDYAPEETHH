from fastapi.testclient import TestClient


def test_health_check(client: TestClient) -> None:
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok", "database": "connected"}


def test_public_branches_and_semesters_seeded(client: TestClient) -> None:
    branches_resp = client.get("/api/branches")
    assert branches_resp.status_code == 200
    branch_codes = {b["code"] for b in branches_resp.json()}
    assert {"CSE", "AIML", "IT", "ECE", "IOT", "CS"}.issubset(branch_codes)

    sems_resp = client.get("/api/semesters")
    assert sems_resp.status_code == 200
    assert len(sems_resp.json()) == 8
