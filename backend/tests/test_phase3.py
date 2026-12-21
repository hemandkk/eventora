from fastapi.testclient import TestClient

from tests.conftest import login
from tests.test_phase2 import _planner_session


def _create_published_event(client: TestClient, org_id: str, slug: str) -> dict:
    created = client.post(
        f"/api/v1/organizations/{org_id}/events",
        json={"title": slug.replace("-", " ").title(), "slug": slug, "visibility": "public"},
    )
    assert created.status_code == 200, created.text
    event = created.json()
    published = client.post(f"/api/v1/events/{event['id']}/publish")
    assert published.status_code == 200, published.text
    opened = client.patch(
        f"/api/v1/events/{event['id']}/settings",
        json={"registration_open": True},
    )
    assert opened.status_code == 200, opened.text
    packages = client.get(f"/api/v1/events/{event['id']}/packages")
    assert packages.status_code == 200, packages.text
    event["package_id"] = packages.json()[0]["id"]
    return event


def test_online_registration_identity_reuse_and_companions(client: TestClient) -> None:
    org_id = _planner_session(client, "Phase3 Planner", "phase3-owner@example.com")
    event = _create_published_event(client, org_id, "phase3-identity-forum")
    options = client.get("/api/v1/public/events/phase3-identity-forum/registration")
    assert options.status_code == 200, options.text
    assert options.json()["registration_open"] is True
    assert options.json()["packages"]

    first = client.post(
        "/api/v1/public/events/phase3-identity-forum/registrations",
        json={
            "package_id": event["package_id"],
            "primary": {"full_name": "Asha Menon", "email": "asha@example.com", "phone": "9990001111"},
        },
        headers={"Idempotency-Key": "reg-asha-1"},
    )
    assert first.status_code == 200, first.text
    first_body = first.json()
    assert first_body["status"] == "confirmed"
    assert first_body["payment_status"] == "not_required"
    primary_id = first_body["primary_attendee_id"]

    replay = client.post(
        "/api/v1/public/events/phase3-identity-forum/registrations",
        json={
            "package_id": event["package_id"],
            "primary": {"full_name": "Asha Menon", "email": "asha@example.com", "phone": "9990001111"},
        },
        headers={"Idempotency-Key": "reg-asha-1"},
    )
    assert replay.status_code == 200, replay.text
    assert replay.json()["id"] == first_body["id"]

    second = client.post(
        "/api/v1/public/events/phase3-identity-forum/registrations",
        json={
            "package_id": event["package_id"],
            "primary": {"full_name": "Asha Menon", "email": "asha@example.com", "company": "Northstar"},
        },
    )
    assert second.status_code == 200, second.text
    assert second.json()["primary_attendee_id"] == primary_id
    assert second.json()["id"] != first_body["id"]

    companions = client.post(
        "/api/v1/public/events/phase3-identity-forum/registrations",
        json={
            "package_id": event["package_id"],
            "primary": {"full_name": "Ravi Shah", "email": "ravi@example.com"},
            "companions": [{"full_name": "Meera Shah", "email": "meera@example.com"}],
            "registration_type": "group",
        },
    )
    assert companions.status_code == 200, companions.text
    participant_ids = [item["attendee"]["id"] for item in companions.json()["participants"]]
    assert len(participant_ids) == 2
    assert len(set(participant_ids)) == 2

    attendees = client.get(f"/api/v1/events/{event['id']}/attendees")
    assert attendees.status_code == 200
    names = {item["full_name"] for item in attendees.json()}
    assert {"Asha Menon", "Ravi Shah", "Meera Shah"} <= names


def test_uncertain_duplicate_creates_review_and_name_alone_does_not_merge(client: TestClient) -> None:
    org_id = _planner_session(client, "Duplicate Planner", "dup-owner@example.com")
    event = _create_published_event(client, org_id, "phase3-duplicate-forum")
    first = client.post(
        f"/api/v1/events/{event['id']}/registrations",
        json={
            "package_id": event["package_id"],
            "primary": {"full_name": "Kiran Das", "email": "shared@example.com"},
            "registration_type": "admin",
        },
    )
    assert first.status_code == 200, first.text
    second = client.post(
        f"/api/v1/events/{event['id']}/registrations",
        json={
            "package_id": event["package_id"],
            "primary": {"full_name": "Kiran Kumar", "email": "shared@example.com"},
            "registration_type": "admin",
        },
    )
    assert second.status_code == 200, second.text
    assert second.json()["primary_attendee_id"] != first.json()["primary_attendee_id"]
    matches = client.get(f"/api/v1/events/{event['id']}/attendees/matches")
    assert matches.status_code == 200, matches.text
    pending = [item for item in matches.json() if item["status"] == "pending"]
    assert pending
    merged = client.post(
        f"/api/v1/events/{event['id']}/attendees/matches/{pending[0]['id']}",
        json={"action": "reuse", "reason": "Same person"},
    )
    assert merged.status_code == 200, merged.text
    remaining = client.get(f"/api/v1/events/{event['id']}/attendees")
    emails = [item["email"] for item in remaining.json() if item["email"] == "shared@example.com"]
    assert len(emails) == 1


def test_paid_package_stays_pending_and_closed_registration_is_rejected(client: TestClient) -> None:
    org_id = _planner_session(client, "Paid Planner", "paid-owner@example.com")
    event = _create_published_event(client, org_id, "phase3-paid-forum")
    paid = client.post(
        f"/api/v1/events/{event['id']}/packages",
        json={"name": "Delegate", "package_type": "paid", "price": "2500.00", "companion_limit": 0},
    )
    assert paid.status_code == 200, paid.text
    created = client.post(
        "/api/v1/public/events/phase3-paid-forum/registrations",
        json={
            "package_id": paid.json()["id"],
            "primary": {"full_name": "Paid Guest", "email": "paid@example.com"},
        },
    )
    assert created.status_code == 200, created.text
    assert created.json()["status"] == "pending_payment"
    assert created.json()["payment_status"] == "pending"

    client.patch(f"/api/v1/events/{event['id']}/settings", json={"registration_open": False})
    closed = client.post(
        "/api/v1/public/events/phase3-paid-forum/registrations",
        json={
            "package_id": event["package_id"],
            "primary": {"full_name": "Late Guest", "email": "late@example.com"},
        },
    )
    assert closed.status_code == 400


def test_import_uses_identity_model_and_is_idempotent(client: TestClient) -> None:
    org_id = _planner_session(client, "Import Planner", "import-owner@example.com")
    event = _create_published_event(client, org_id, "phase3-import-forum")
    csv_body = "full_name,email,phone\nNila Raj,nila@example.com,8887776666\nNila Raj,nila@example.com,8887776666\n"
    uploaded = client.post(
        f"/api/v1/events/{event['id']}/imports",
        files={"file": ("attendees.csv", csv_body.encode("utf-8"), "text/csv")},
        headers={"Idempotency-Key": "import-nila-1"},
    )
    assert uploaded.status_code == 200, uploaded.text
    job_id = uploaded.json()["id"]
    replay = client.post(
        f"/api/v1/events/{event['id']}/imports",
        files={"file": ("attendees.csv", csv_body.encode("utf-8"), "text/csv")},
        headers={"Idempotency-Key": "import-nila-1"},
    )
    assert replay.json()["id"] == job_id
    ran = client.post(f"/api/v1/events/{event['id']}/imports/{job_id}/run")
    assert ran.status_code == 200, ran.text
    assert ran.json()["success_count"] == 2
    attendees = client.get(f"/api/v1/events/{event['id']}/attendees")
    nila = [item for item in attendees.json() if item["email"] == "nila@example.com"]
    assert len(nila) == 1
    rerun = client.post(f"/api/v1/events/{event['id']}/imports/{job_id}/run")
    assert rerun.status_code == 200, rerun.text
    attendees_again = client.get(f"/api/v1/events/{event['id']}/attendees")
    assert len([item for item in attendees_again.json() if item["email"] == "nila@example.com"]) == 1
    registrations = client.get(f"/api/v1/events/{event['id']}/registrations")
    assert len(registrations.json()) == 2


def test_phase3_tenant_isolation(client: TestClient) -> None:
    login(client, "admin@eventora.com", "ChangeMeNow!23")
    from tests.test_phase1 import _accept_invite, _create_planner

    planner_a = _create_planner(client, "P3 A", "p3a@example.com", "Owner A")
    planner_b = _create_planner(client, "P3 B", "p3b@example.com", "Owner B")
    client.post("/api/v1/auth/logout")
    _accept_invite(client, planner_a["owner_invitation_token"], "Owner A", "Password123!")
    _accept_invite(client, planner_b["owner_invitation_token"], "Owner B", "Password123!")
    login(client, "p3a@example.com", "Password123!")
    event = _create_published_event(client, planner_a["organization"]["id"], "phase3-private-forum")
    client.post("/api/v1/auth/logout")
    login(client, "p3b@example.com", "Password123!")
    denied = client.get(f"/api/v1/events/{event['id']}/attendees")
    assert denied.status_code in {403, 404}
    denied_reg = client.get(f"/api/v1/events/{event['id']}/registrations")
    assert denied_reg.status_code in {403, 404}
    denied_import = client.get(f"/api/v1/events/{event['id']}/imports")
    assert denied_import.status_code in {403, 404}
