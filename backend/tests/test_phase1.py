from fastapi.testclient import TestClient

from tests.conftest import csrf_headers, login


def _create_planner(client: TestClient, name: str, owner_email: str, owner_name: str) -> dict:
    response = client.post(
        "/api/v1/platform/organizations",
        json={
            "name": name,
            "owner_email": owner_email,
            "owner_name": owner_name,
            "email": owner_email,
        },
    )
    assert response.status_code == 200, response.text
    return response.json()


def _accept_invite(client: TestClient, token: str, full_name: str, password: str) -> None:
    headers = csrf_headers(client)
    response = client.post(
        "/api/v1/invitations/accept",
        json={"token": token, "full_name": full_name, "password": password},
        headers=headers,
    )
    assert response.status_code == 200, response.text


def test_health(client: TestClient) -> None:
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"


def test_login_success_and_failure(client: TestClient) -> None:
    headers = csrf_headers(client)
    failed = client.post(
        "/api/v1/auth/login",
        json={"email": "admin@eventora.com", "password": "wrong-password"},
        headers=headers,
    )
    assert failed.status_code == 401

    login(client, "admin@eventora.com", "ChangeMeNow!23")
    me = client.get("/api/v1/auth/me")
    assert me.status_code == 200
    assert me.json()["email"] == "admin@eventora.com"


def test_password_reset_token_single_use(client: TestClient) -> None:
    headers = csrf_headers(client)
    forgot = client.post("/api/v1/auth/forgot-password", json={"email": "admin@eventora.com"}, headers=headers)
    token = forgot.json()["dev_token"]
    assert token
    reset = client.post(
        "/api/v1/auth/reset-password",
        json={"token": token, "password": "ChangeMeNow!23"},
        headers=headers,
    )
    assert reset.status_code == 200
    again = client.post(
        "/api/v1/auth/reset-password",
        json={"token": token, "password": "ChangeMeNow!99"},
        headers=headers,
    )
    assert again.status_code == 400


def test_session_revocation(client: TestClient) -> None:
    login(client, "admin@eventora.com", "ChangeMeNow!23")
    sessions = client.get("/api/v1/auth/sessions")
    assert sessions.status_code == 200
    session_id = sessions.json()[0]["id"]
    revoked = client.delete(f"/api/v1/auth/sessions/{session_id}")
    assert revoked.status_code == 200
    me = client.get("/api/v1/auth/me")
    assert me.status_code == 401


def test_tenant_isolation_and_event_membership(client: TestClient) -> None:
    login(client, "admin@eventora.com", "ChangeMeNow!23")
    planner_a = _create_planner(client, "Planner A", "ownera@example.com", "Owner A")
    planner_b = _create_planner(client, "Planner B", "ownerb@example.com", "Owner B")
    token_a = planner_a["owner_invitation_token"]
    token_b = planner_b["owner_invitation_token"]
    org_a = planner_a["organization"]["id"]
    org_b = planner_b["organization"]["id"]

    client.post("/api/v1/auth/logout")
    _accept_invite(client, token_a, "Owner A", "Password123!")
    _accept_invite(client, token_b, "Owner B", "Password123!")

    login(client, "ownera@example.com", "Password123!")
    event_a = client.post(f"/api/v1/organizations/{org_a}/events", json={"title": "Event A"})
    assert event_a.status_code == 200, event_a.text
    event_a_id = event_a.json()["id"]

    forbidden_org = client.get(f"/api/v1/organizations/{org_b}")
    assert forbidden_org.status_code == 403

    client.post("/api/v1/auth/logout")
    login(client, "ownerb@example.com", "Password123!")
    event_b = client.post(f"/api/v1/organizations/{org_b}/events", json={"title": "Event B"})
    assert event_b.status_code == 200, event_b.text
    event_b_id = event_b.json()["id"]

    # TC-001 Planner A cannot access Planner B event
    client.post("/api/v1/auth/logout")
    login(client, "ownera@example.com", "Password123!")
    denied = client.get(f"/api/v1/events/{event_b_id}")
    assert denied.status_code in {403, 404}

    invite = client.post(
        f"/api/v1/organizations/{org_a}/invitations",
        json={"email": "eventadmin@example.com", "role_code": "planner_staff"},
    )
    assert invite.status_code == 200, invite.text
    staff_token = invite.json()["dev_token"]
    client.post("/api/v1/auth/logout")
    _accept_invite(client, staff_token, "Event Admin", "Password123!")

    login(client, "ownera@example.com", "Password123!")
    added = client.post(
        f"/api/v1/events/{event_a_id}/members",
        json={"email": "eventadmin@example.com", "role_code": "event_admin"},
    )
    assert added.status_code == 200, added.text

    event_a2 = client.post(f"/api/v1/organizations/{org_a}/events", json={"title": "Event A2"})
    event_a2_id = event_a2.json()["id"]

    client.post("/api/v1/auth/logout")
    login(client, "eventadmin@example.com", "Password123!")
    allowed = client.get(f"/api/v1/events/{event_a_id}")
    assert allowed.status_code == 200
    # TC-002 Event admin cannot access unassigned event
    unassigned = client.get(f"/api/v1/events/{event_a2_id}")
    assert unassigned.status_code == 403

    # TC-003 different roles in two events
    client.post("/api/v1/auth/logout")
    login(client, "ownera@example.com", "Password123!")
    client.post(
        f"/api/v1/events/{event_a2_id}/members",
        json={"email": "eventadmin@example.com", "role_code": "counter_staff"},
    )
    client.post("/api/v1/auth/logout")
    login(client, "eventadmin@example.com", "Password123!")
    members_a = client.get(f"/api/v1/events/{event_a_id}/members")
    assert members_a.status_code == 200
    members_a2 = client.get(f"/api/v1/events/{event_a2_id}/members")
    assert members_a2.status_code == 403


def test_suspended_organization_blocks_planner(client: TestClient) -> None:
    login(client, "admin@eventora.com", "ChangeMeNow!23")
    planner = _create_planner(client, "Suspended Planner", "suspended@example.com", "Suspended Owner")
    org_id = planner["organization"]["id"]
    token = planner["owner_invitation_token"]
    client.post("/api/v1/auth/logout")
    _accept_invite(client, token, "Suspended Owner", "Password123!")

    login(client, "admin@eventora.com", "ChangeMeNow!23")
    suspended = client.post(f"/api/v1/platform/organizations/{org_id}/suspend")
    assert suspended.status_code == 200

    client.post("/api/v1/auth/logout")
    login(client, "suspended@example.com", "Password123!")
    response = client.get(f"/api/v1/organizations/{org_id}")
    assert response.status_code == 403


def test_workspaces_after_login(client: TestClient) -> None:
    login(client, "admin@eventora.com", "ChangeMeNow!23")
    workspaces = client.get("/api/v1/workspaces")
    assert workspaces.status_code == 200
    types = {item["type"] for item in workspaces.json()["items"]}
    assert "platform" in types
