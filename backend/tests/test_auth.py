from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.services.seed import create_admin_user


def test_admin_login_cookie_and_me(client: TestClient, db_session: Session) -> None:
    create_admin_user(
        db_session,
        email="owner@example.com",
        full_name="Project Owner",
        plain_password="StrongPassword99!",
    )

    unauth = client.get("/api/admin/auth/me")
    assert unauth.status_code == 401

    bad_login = client.post(
        "/api/admin/auth/login",
        json={"email": "owner@example.com", "password": "WrongPassword1!"},
    )
    assert bad_login.status_code == 401

    login = client.post(
        "/api/admin/auth/login",
        json={"email": "owner@example.com", "password": "StrongPassword99!"},
    )
    assert login.status_code == 200
    body = login.json()
    assert body["admin"]["email"] == "owner@example.com"
    assert "vidyapeethh_admin_token" in client.cookies

    me = client.get("/api/admin/auth/me")
    assert me.status_code == 200
    assert me.json()["email"] == "owner@example.com"

    logout = client.post("/api/admin/auth/logout")
    assert logout.status_code == 200
    me_after = client.get("/api/admin/auth/me")
    assert me_after.status_code == 401
