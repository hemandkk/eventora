import io
from concurrent.futures import ThreadPoolExecutor

from fastapi.testclient import TestClient
from PIL import Image
from sqlalchemy import func, select

from app.core.database import SessionLocal
from app.core.rls import set_rls_bypass
from app.core.security import derive_token
from app.models import AttendeeCredential, AttendeeProfile, CheckIn, Event, Registration, User
from app.modules.onsite import service as onsite
from tests.conftest import login
from tests.test_phase2 import _planner_session
from tests.test_phase3 import _create_published_event

PASSWORD = "Password123!"


def _event(client: TestClient, name: str, price: str = "0") -> tuple[str, dict, str]:
    org_id = _planner_session(client, f"{name} Planner", f"{name}@example.com")
    event = _create_published_event(client, org_id, f"{name}-expo")
    api = f"/api/v1/events/{event['id']}"
    if price != "0":
        package = client.post(
            f"{api}/packages",
            json={"name": "Door", "package_type": "paid", "price": price, "companion_limit": 1},
        )
        assert package.status_code == 200, package.text
        event["package_id"] = package.json()["id"]
    return org_id, event, api


def _walk_in(client: TestClient, api: str, package_id: str, name: str, **extra):
    return client.post(
        f"{api}/onsite/registrations",
        json={
            "package_id": package_id,
            "primary": {"full_name": name, "email": f"{name.replace(' ', '.').lower()}@x.com"},
            **extra,
        },
    )


def _qr(ticket_id: str) -> str:
    db = SessionLocal()
    set_rls_bypass(db, True)
    credential = db.scalar(
        select(AttendeeCredential).where(
            AttendeeCredential.ticket_id == ticket_id, AttendeeCredential.status == "active"
        )
    )
    db.close()
    return derive_token("credential", credential.id)


def _scan(client: TestClient, api: str, code: str, key: str, station: str = "Gate A") -> dict:
    response = client.post(
        f"{api}/check-ins/scan",
        json={"code": code, "idempotency_key": key, "station": station},
    )
    assert response.status_code == 200, response.text
    return response.json()


def test_entry_scan_checks_eligibility_and_blocks_reuse(client: TestClient) -> None:
    """TC-010, TC-011, TC-014, and retry safety for TC-020."""
    _, event, api = _event(client, "p5-gate")
    created = _walk_in(client, api, event["package_id"], "Nila Das")
    assert created.status_code == 200, created.text
    person = created.json()["participants"][0]
    assert created.json()["status"] == "confirmed" and person["ticket_id"]
    assert "***" in person["email"]

    db = SessionLocal()
    set_rls_bypass(db, True)
    stored = db.get(Registration, created.json()["id"])
    owner = db.scalar(select(User).where(User.email == "p5-gate@example.com"))
    assert stored.registration_type == "spot" and stored.created_by_user_id == owner.id
    db.close()

    token = _qr(person["ticket_id"])
    assert _scan(client, api, "not-a-ticket", "scan-bad-1")["result"] == "invalid"
    first = _scan(client, api, token, "scan-0001")
    assert first["result"] == "granted" and first["method"] == "qr"
    # Resending the same scan returns the same answer instead of "already used".
    assert _scan(client, api, token, "scan-0001")["id"] == first["id"]
    second = _scan(client, api, token, "scan-0002", "Gate B")
    assert second["result"] == "already_used" and "Gate A" in second["denial_reason"]
    assert _scan(client, api, person["ticket_code"], "scan-0003")["result"] == "already_used"

    reissued = client.post(f"{api}/tickets/{person['ticket_id']}/reissue").json()
    assert _scan(client, api, token, "scan-0004")["result"] == "revoked"
    assert _scan(client, api, _qr(reissued["id"]), "scan-0005")["result"] == "already_used"

    board = client.get(f"{api}/check-ins/dashboard").json()
    assert (board["expected"], board["checked_in"], board["walk_ins"]) == (1, 1, 1)
    check_in = client.get(f"{api}/onsite/lookup?q=Nila").json()
    check_in_id = check_in["registrations"][0]["participants"][0]["check_in_id"]
    undone = client.post(f"{api}/check-ins/{check_in_id}/undo", json={"reason": "Wrong person"})
    assert undone.status_code == 200, undone.text
    assert _scan(client, api, _qr(reissued["id"]), "scan-0006")["result"] == "granted"

    cancelled = client.patch(
        f"{api}/registrations/{created.json()['id']}", json={"status": "cancelled"}
    )
    assert cancelled.status_code == 200
    assert _scan(client, api, _qr_any(reissued["id"]), "scan-0007")["result"] == "revoked"


def _qr_any(ticket_id: str) -> str:
    db = SessionLocal()
    set_rls_bypass(db, True)
    credential = db.scalar(
        select(AttendeeCredential).where(AttendeeCredential.ticket_id == ticket_id)
    )
    db.close()
    return derive_token("credential", credential.id)


def test_concurrent_scans_grant_one_entry(client: TestClient) -> None:
    _, event, api = _event(client, "p5-race")
    person = _walk_in(client, api, event["package_id"], "Race Person").json()["participants"][0]
    token = _qr(person["ticket_id"])

    def attempt(index: int) -> str:
        db = SessionLocal()
        try:
            set_rls_bypass(db, True)
            actor = db.scalar(select(User).where(User.email == "p5-race@example.com"))
            result = onsite.scan(
                db, db.get(Event, event["id"]), token, f"Gate {index}", f"race-{index:04}",
                staff_user_id=actor.id,
            )
            db.commit()
            return result["result"]
        finally:
            db.close()

    with ThreadPoolExecutor(max_workers=6) as pool:
        results = sorted(pool.map(attempt, range(6)))
    assert results == ["already_used"] * 5 + ["granted"]
    db = SessionLocal()
    set_rls_bypass(db, True)
    assert db.scalar(
        select(func.count()).select_from(CheckIn).where(CheckIn.event_id == event["id"])
    ) == 1
    db.close()


def test_counter_staff_register_collect_and_print(client: TestClient) -> None:
    """Walk-in payment, role limits, TC-015, badges, and tenant isolation."""
    _planner_session(client, "Desk Person", "p5-desk@example.com")
    client.post("/api/v1/auth/logout")
    client.cookies.clear()
    _, event, api = _event(client, "p5-counter", price="300")
    added = client.post(
        f"{api}/members", json={"email": "p5-desk@example.com", "role_code": "counter_staff"}
    )
    assert added.status_code == 200, added.text
    client.post("/api/v1/auth/logout")
    client.cookies.clear()
    login(client, "p5-desk@example.com", PASSWORD)

    options = client.get(f"{api}/onsite/options").json()
    assert options["can_collect"] is True and options["packages"]
    unpaid = _walk_in(client, api, event["package_id"], "Unpaid Guest").json()
    assert unpaid["status"] == "pending_payment"
    assert unpaid["participants"][0]["ticket_id"] is None
    paid = client.post(f"{api}/onsite/registrations/{unpaid['id']}/payments", json={"method": "cash"})
    assert paid.status_code == 200, paid.text
    assert paid.json()["status"] == "confirmed"

    at_once = _walk_in(
        client, api, event["package_id"], "Quick Guest",
        payment={"method": "upi", "reference": "UPI-9"},
    )
    assert at_once.status_code == 200, at_once.text
    person = at_once.json()["participants"][0]
    assert at_once.json()["payment_status"] == "paid" and person["ticket_id"]

    buffer = io.BytesIO()
    Image.new("RGB", (900, 900), "#cc0000").save(buffer, "PNG")
    photo_url = f"{api}/onsite/attendees/{person['attendee_id']}/photo"
    bad = client.put(photo_url, files={"file": ("a.png", b"nope", "image/png")})
    assert bad.status_code == 400
    saved = client.put(photo_url, files={"file": ("a.png", buffer.getvalue(), "image/png")})
    assert saved.status_code == 200, saved.text
    assert client.get(photo_url).content.startswith(b"\xff\xd8\xff")
    db = SessionLocal()
    set_rls_bypass(db, True)
    profile = db.scalar(
        select(AttendeeProfile).where(AttendeeProfile.attendee_id == person["attendee_id"])
    )
    assert profile.photo_key.startswith("db:")
    db.close()

    printed = client.post(f"{api}/badges/print", json={"ticket_ids": [person["ticket_id"]]})
    assert printed.status_code == 200, printed.text
    assert printed.content.startswith(b"%PDF")
    found = client.get(f"{api}/onsite/lookup?q=Quick").json()
    assert found["registrations"][0]["participants"][0]["badges_printed"] == 1
    assert found["permissions"]["undo"] is False
    assert client.get(f"{api}/onsite/lookup?q=%25%25").json()["registrations"] == []

    granted = _scan(client, api, person["ticket_code"], "desk-0001")
    assert granted["result"] == "granted" and granted["has_photo"] is True
    for path in ("check-ins/dashboard", "payments", "registrations", "badge-template"):
        assert client.get(f"{api}/{path}").status_code == 403, path

    client.post("/api/v1/auth/logout")
    client.cookies.clear()
    login(client, "p5-counter@example.com", PASSWORD)
    board = client.get(f"{api}/check-ins/dashboard").json()
    assert sorted(row["method"] for row in board["collections"]) == ["cash", "upi"]
    assert board["walk_ins"] == 2
    together = _walk_in(
        client, api, event["package_id"], "Group Lead",
        companions=[{"full_name": "Group Mate", "email": "group.mate@x.com"}],
    )
    assert together.status_code == 200, together.text
    assert client.get(f"{api}/check-ins/dashboard").json()["walk_ins"] == 4

    client.post("/api/v1/auth/logout")
    client.cookies.clear()
    login(client, "admin@eventora.com", "ChangeMeNow!23")
    client.post("/api/v1/auth/logout")
    client.cookies.clear()
    _planner_session(client, "Other P5", "p5-intruder@example.com")
    for path in ("onsite/lookup?q=Quick", "check-ins/dashboard", "onsite/options"):
        assert client.get(f"{api}/{path}").status_code in {403, 404}, path
    assert client.get(photo_url).status_code in {403, 404}
    blocked = client.post(
        f"{api}/check-ins/scan", json={"code": "x", "idempotency_key": "intrude-01"}
    )
    assert blocked.status_code in {403, 404}
