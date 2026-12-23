from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta

from fastapi.testclient import TestClient
from sqlalchemy import func, select

from app.core.database import SessionLocal
from app.core.rls import set_rls_bypass
from app.core.security import utcnow
from app.models import AccessEntitlement, Event, User
from app.modules.access_control import service as access
from tests.test_phase5 import _event, _qr, _walk_in


def _point(client: TestClient, api: str, name: str, package_ids, uses: int = 1, **extra) -> dict:
    response = client.post(
        f"{api}/access-points",
        json={
            "name": name,
            "kind": "meal",
            "rules": [{"package_id": item, "uses": uses} for item in package_ids],
            **extra,
        },
    )
    assert response.status_code == 200, response.text
    return response.json()


def _scan(client: TestClient, api: str, point: dict, code: str, key: str, **extra) -> dict:
    response = client.post(
        f"{api}/access-points/{point['id']}/scan",
        json={"code": code, "idempotency_key": key, **extra},
    )
    assert response.status_code == 200, response.text
    return response.json()


def _guest(client: TestClient, api: str, package_id: str, name: str) -> dict:
    response = _walk_in(client, api, package_id, name)
    assert response.status_code == 200, response.text
    return response.json()["participants"][0]


def test_rules_shared_counters_reversal_and_reissue(client: TestClient) -> None:
    """TC-012 and TC-013."""
    _, event, api = _event(client, "p6-rules")
    vip_package = client.post(
        f"{api}/packages", json={"name": "VIP", "package_type": "free", "price": "0"}
    ).json()["id"]
    lunch = _point(client, api, "Lunch", [event["package_id"], vip_package])
    lounge = _point(client, api, "VIP lounge", [vip_package], uses=2)
    for name in ("Counter A", "Counter B"):
        lunch = client.post(
            f"{api}/access-points/{lunch['id']}/counters", json={"name": name}
        ).json()
    counter_a, counter_b = (item["id"] for item in lunch["counters"])

    guest = _guest(client, api, event["package_id"], "Plain Guest")
    token = _qr(guest["ticket_id"])
    first = _scan(client, api, lunch, token, "lunch-0001", counter_id=counter_a)
    assert first["result"] == "granted" and first["remaining_uses"] == 0
    assert _scan(client, api, lunch, token, "lunch-0001", counter_id=counter_a)["id"] == first["id"]
    second = _scan(client, api, lunch, token, "lunch-0002", counter_id=counter_b)
    assert second["result"] == "already_used"
    assert _scan(client, api, lounge, token, "vip-0001")["result"] == "not_eligible"
    assert _scan(client, api, lunch, "nonsense", "lunch-bad1")["result"] == "invalid"
    # A key cannot be replayed against a different access point.
    clash = client.post(
        f"{api}/access-points/{lounge['id']}/scan",
        json={"code": token, "idempotency_key": "lunch-0001"},
    )
    assert clash.status_code == 409

    # Reissuing the ticket must not hand out a second lunch.
    reissued = client.post(f"{api}/tickets/{guest['ticket_id']}/reissue").json()
    assert _scan(client, api, lunch, token, "lunch-0003")["result"] == "revoked"
    fresh = _qr(reissued["id"])
    assert _scan(client, api, lunch, fresh, "lunch-0004")["result"] == "already_used"

    reversed_ = client.post(
        f"{api}/access-scans/{first['id']}/reverse", json={"reason": "Served the wrong person"}
    )
    assert reversed_.status_code == 200 and reversed_.json()["reversed"] is True
    # Reversing twice must not give back two uses.
    client.post(f"{api}/access-scans/{first['id']}/reverse", json={"reason": "Again"})
    assert _scan(client, api, lunch, fresh, "lunch-0005")["result"] == "granted"
    assert _scan(client, api, lunch, fresh, "lunch-0006")["result"] == "already_used"

    allowed = client.put(
        f"{api}/access-points/{lounge['id']}/overrides",
        json={"ticket_code": reissued["ticket_code"], "uses": 1, "reason": "Invited speaker"},
    )
    assert allowed.status_code == 200, allowed.text
    assert _scan(client, api, lounge, fresh, "vip-0002")["result"] == "granted"

    board = {row["name"]: row for row in client.get(f"{api}/access-live").json()["access_points"]}
    assert (board["Lunch"]["used"], board["Lunch"]["eligible"], board["Lunch"]["remaining"]) == (
        1,
        1,
        0,
    )
    assert board["Lunch"]["duplicates"] == 3
    assert board["Lunch"]["counters"] == [{"name": "Lunch", "count": 1}]
    assert board["VIP lounge"]["used"] == 1
    # Access point scans stay out of the entrance check-in figures.
    entrance = client.get(f"{api}/check-ins/dashboard").json()
    assert entrance["denied"] == 0 and entrance["recent"] == []


def test_time_window_capacity_and_closed_points(client: TestClient) -> None:
    _, event, api = _event(client, "p6-limits")
    package = event["package_id"]
    later = (utcnow() + timedelta(hours=2)).isoformat()
    closed = _point(client, api, "Dinner", [package], opens_at=later)
    capped = _point(client, api, "Workshop", [package], capacity=1)
    off = _point(client, api, "Annex", [package], status="inactive")
    first = _guest(client, api, package, "First Person")
    second = _guest(client, api, package, "Second Person")

    assert _scan(client, api, closed, first["ticket_code"], "t-000001")["result"] == "outside_time"
    assert _scan(client, api, off, first["ticket_code"], "t-000002")["result"] == "not_eligible"
    assert _scan(client, api, capped, first["ticket_code"], "t-000003")["result"] == "granted"
    full = _scan(client, api, capped, second["ticket_code"], "t-000004")
    assert full["result"] == "capacity_full"


def test_concurrent_counters_and_capacity(client: TestClient) -> None:
    """Exit criterion: counters share one entitlement and never grant it twice."""
    _, event, api = _event(client, "p6-race")
    package = event["package_id"]
    lunch = _point(client, api, "Lunch", [package])
    tea = _point(client, api, "Tea", [package], capacity=2)
    one = _qr(_guest(client, api, package, "Race One")["ticket_id"])
    others = [
        _qr(_guest(client, api, package, f"Race Extra {index}")["ticket_id"]) for index in range(5)
    ]

    def attempt(point_id: str, code: str, key: str) -> str:
        db = SessionLocal()
        try:
            set_rls_bypass(db, True)
            actor = db.scalar(select(User).where(User.email == "p6-race@example.com"))
            result = access.scan(
                db, db.get(Event, event["id"]), point_id, code, key, staff_user_id=actor.id
            )
            db.commit()
            return result["result"]
        finally:
            db.close()

    with ThreadPoolExecutor(max_workers=6) as pool:
        same = sorted(pool.map(lambda i: attempt(lunch["id"], one, f"same-{i:04}"), range(6)))
        full = sorted(pool.map(lambda i: attempt(tea["id"], others[i], f"cap-{i:05}"), range(5)))
    assert same == ["already_used"] * 5 + ["granted"]
    assert full == ["capacity_full"] * 3 + ["granted"] * 2
    db = SessionLocal()
    set_rls_bypass(db, True)
    assert db.scalar(
        select(func.sum(AccessEntitlement.used)).where(
            AccessEntitlement.access_point_id == lunch["id"]
        )
    ) == 1
    db.close()


def test_scanner_devices_cards_and_offline_log(client: TestClient) -> None:
    """TC-020: nothing read offline is ever granted."""
    _, event, api = _event(client, "p6-device")
    package = event["package_id"]
    lunch = _point(client, api, "Lunch", [package])
    guest = _guest(client, api, package, "Card Holder")
    other = _guest(client, api, package, "No Card")

    card = f"{api}/tickets/{guest['ticket_id']}/card"
    assert client.put(card, json={"uid": "04:A3:9F:22"}).status_code == 200
    taken = client.put(f"{api}/tickets/{other['ticket_id']}/card", json={"uid": "04a39f22"})
    assert taken.status_code == 409

    created = client.post(
        f"{api}/scanners", json={"name": "Phone 1", "access_point_id": lunch["id"]}
    ).json()
    door = client.post(f"{api}/scanners", json={"name": "Door phone"}).json()

    scanner = TestClient(client.app)
    assert scanner.get("/api/v1/scanner/me").status_code == 401
    assert scanner.post("/api/v1/scanner/pair", json={"code": "WRONGCODE"}).status_code == 400
    paired = scanner.post("/api/v1/scanner/pair", json={"code": created["pairing_code"].lower()})
    assert paired.status_code == 200, paired.text
    again = scanner.post("/api/v1/scanner/pair", json={"code": created["pairing_code"]})
    assert again.status_code == 400
    auth = {"Authorization": f"Bearer {paired.json()['token']}"}

    def send(path: str, body: dict, headers=auth):
        return scanner.post(f"/api/v1/scanner/{path}", json=body, headers=headers)

    # Offline reads are logged but consume nothing.
    offline = {
        "items": [
            {"code": "04A39F22", "idempotency_key": "off-00001",
             "captured_at": utcnow().isoformat()}
        ]
    }
    assert send("unverified", offline).json()["results"][0]["result"] == "not_verified"
    granted = send("scan", {"code": "04a39f22", "idempotency_key": "dev-00001"}).json()
    assert granted["result"] == "granted" and granted["method"] == "rfid"
    # Reporting an already decided scan as offline returns the decision, changing nothing.
    offline["items"][0]["idempotency_key"] = "dev-00001"
    assert send("unverified", offline).json()["results"][0]["result"] == "granted"
    # The scanner token opens no admin API.
    assert scanner.get(f"{api}/access-points", headers=auth).status_code == 401

    door_token = scanner.post(
        "/api/v1/scanner/pair", json={"code": door["pairing_code"]}
    ).json()["token"]
    door_auth = {"Authorization": f"Bearer {door_token}"}
    entry = send("scan", {"code": other["ticket_code"], "idempotency_key": "door-0001"}, door_auth)
    assert entry.json()["result"] == "granted" and entry.json()["station"] == "Door phone"

    assert client.post(f"{api}/scanners/{created['id']}/revoke").status_code == 200
    blocked = send("scan", {"code": "04a39f22", "idempotency_key": "dev-00002"})
    assert blocked.status_code == 401

    # A reissued ticket retires its card.
    client.post(f"{api}/tickets/{guest['ticket_id']}/reissue")
    assert _scan(client, api, lunch, "04A39F22", "card-0001")["result"] == "revoked"

    client.post("/api/v1/auth/logout")
    client.cookies.clear()
    _event(client, "p6-intruder")
    for path in ("access-points", "access-live", "scanners"):
        assert client.get(f"{api}/{path}").status_code in {403, 404}, path
