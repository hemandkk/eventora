import hashlib
import hmac
import json

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.core.database import SessionLocal
from app.core.rls import set_rls_bypass
from app.integrations.payments import razorpay
from app.models import AttendeeCredential, NotificationDelivery, PaymentGatewayConnection
from tests.test_phase2 import _planner_session
from tests.test_phase3 import _create_published_event

KEY_SECRET = "test-key-secret"
WEBHOOK_SECRET = "test-webhook-secret"


def _sign(secret: str, message: bytes) -> str:
    return hmac.new(secret.encode(), message, hashlib.sha256).hexdigest()


def _paid_event(client: TestClient, name: str, price: str = "500", quantity: int | None = None):
    org_id = _planner_session(client, f"{name} Planner", f"{name}@example.com")
    event = _create_published_event(client, org_id, f"{name}-summit")
    package = client.post(
        f"/api/v1/events/{event['id']}/packages",
        json={"name": "Delegate", "package_type": "paid", "price": price, "quantity": quantity,
              "companion_limit": 2},
    )
    assert package.status_code == 200, package.text
    event["paid_package_id"] = package.json()["id"]
    settings = client.put(
        f"/api/v1/events/{event['id']}/payment-settings",
        json={
            "enabled_methods": ["razorpay", "upi", "cash"],
            "upi_id": "planner@upi",
            "razorpay": {"key_id": "rzp_test_abcdefgh", "key_secret": KEY_SECRET,
                         "webhook_secret": WEBHOOK_SECRET},
        },
    )
    assert settings.status_code == 200, settings.text
    assert KEY_SECRET not in settings.text and WEBHOOK_SECRET not in settings.text
    return org_id, event


def _register(client: TestClient, event: dict, email: str, companions: int = 0) -> dict:
    response = client.post(
        f"/api/v1/public/events/{event['slug']}/registrations",
        json={
            "package_id": event["paid_package_id"],
            "primary": {"full_name": "Ravi Kumar", "email": email},
            "companions": [
                {"full_name": f"Guest {i}", "email": f"guest{i}.{email}"} for i in range(companions)
            ],
        },
    )
    assert response.status_code == 200, response.text
    return response.json()


def _public(registration: dict, path: str = "") -> tuple[str, dict]:
    return (
        f"/api/v1/public/registrations/{registration['id']}{path}",
        {"X-Registration-Token": registration["access_token"]},
    )


def _summary(client: TestClient, registration: dict) -> dict:
    url, headers = _public(registration)
    response = client.get(url, headers=headers)
    assert response.status_code == 200, response.text
    return response.json()


@pytest.fixture
def gateway(monkeypatch):
    """Stand-in for Razorpay; signatures are still verified for real."""
    orders: dict[str, dict] = {}

    def create_order(key_id, key_secret, *, amount_minor, currency, receipt):
        order = {"id": f"order_{receipt}_{len(orders)}_{amount_minor}", "amount": amount_minor,
                 "currency": currency}
        orders[order["id"]] = order
        return order

    def fetch_payment(key_id, key_secret, payment_id):
        order = orders[payment_id.removeprefix("pay_")]
        return {"id": payment_id, "order_id": order["id"], "status": "captured", 
            "amount": order["amount"], "currency": order["currency"]}

    monkeypatch.setattr(razorpay, "create_order", create_order)
    monkeypatch.setattr(razorpay, "fetch_payment", fetch_payment)
    monkeypatch.setattr(
        razorpay, "create_refund",
        lambda key_id, key_secret, payment_id, *, amount_minor: {"id": f"rfnd_{payment_id}",
                                                                 "status": "pending"},
    )
    return orders


def _webhook(client: TestClient, payload: dict, event_id: str, secret: str = WEBHOOK_SECRET):
    body = json.dumps(payload).encode()
    return client.post(
        "/api/v1/webhooks/payments/razorpay",
        content=body,
        headers={"X-Razorpay-Signature": _sign(secret, body), "X-Razorpay-Event-Id": event_id},
    )


def test_razorpay_payment_issues_tickets(client: TestClient, gateway) -> None:
    """TC-007 and TC-009."""
    _, event = _paid_event(client, "p4-gateway")
    registration = _register(client, event, "ravi.gateway@example.com", companions=1)
    assert registration["status"] == "pending_payment"
    assert _summary(client, registration)["tickets"] == []

    url, headers = _public(registration, "/payments")
    checkout = client.post(url, json={"method": "razorpay"}, headers=headers)
    assert checkout.status_code == 200, checkout.text
    order = checkout.json()["razorpay"]
    assert order["amount"] == 100000
    again = client.post(url, json={"method": "razorpay"}, headers=headers)
    assert again.json()["razorpay"]["order_id"] == order["order_id"]

    verify_url, _ = _public(registration, "/payments/razorpay/verify")
    proof = {"razorpay_order_id": order["order_id"],
             "razorpay_payment_id": f"pay_{order['order_id']}", "razorpay_signature": "0" * 64}
    forged = client.post(verify_url, json=proof, headers=headers)
    assert forged.status_code == 400
    assert _summary(client, registration)["status"] == "pending_payment"

    proof["razorpay_signature"] = _sign(
        KEY_SECRET, f"{order['order_id']}|{proof['razorpay_payment_id']}".encode()
    )
    verified = client.post(verify_url, json=proof, headers=headers)
    assert verified.status_code == 200, verified.text
    body = verified.json()
    assert body["status"] == "confirmed"
    assert body["payment_status"] == "paid"
    assert len({ticket["ticket_code"] for ticket in body["tickets"]}) == 2

    db = SessionLocal()
    set_rls_bypass(db, True)
    hashes = [
        row.token_hash
        for row in db.scalars(
            select(AttendeeCredential).where(AttendeeCredential.event_id == event["id"])
        )
    ]
    assert len(hashes) == 2 and len(set(hashes)) == 2
    stored = db.scalar(
        select(PaymentGatewayConnection).where(PaymentGatewayConnection.event_id == event["id"])
    )
    assert KEY_SECRET not in stored.credentials_encrypted
    delivery = db.scalars(
        select(NotificationDelivery).where(
            NotificationDelivery.registration_id == registration["id"]
        )
    ).all()
    assert [item.status for item in delivery] == ["logged"]
    db.close()

    ticket = body["tickets"][0]
    pdf_url, _ = _public(registration, f"/tickets/{ticket['id']}")
    assert client.get(pdf_url, headers=headers).content.startswith(b"%PDF")
    png = client.get(pdf_url + "?format=png", headers=headers)
    assert png.content.startswith(b"\x89PNG")
    confirmation_url, _ = _public(registration, "/confirmation.pdf")
    assert client.get(confirmation_url, headers=headers).content.startswith(b"%PDF")
    assert client.get(confirmation_url, headers={"X-Registration-Token": "nope"}).status_code == 404


def test_webhooks_are_signed_and_idempotent(client: TestClient, gateway) -> None:
    """TC-017."""
    _, event = _paid_event(client, "p4-webhook")
    registration = _register(client, event, "ravi.webhook@example.com")
    url, headers = _public(registration, "/payments")
    order = client.post(url, json={"method": "razorpay"}, headers=headers).json()["razorpay"]
    payload = {
        "event": "payment.captured",
        "payload": {"payment": {"entity": {
            "id": "pay_hook_1", "order_id": order["order_id"], "status": "captured",
            "amount": 50000, "currency": "INR"}}},
    }
    assert _webhook(client, payload, "evt_1", secret="wrong").status_code == 400
    assert _summary(client, registration)["status"] == "pending_payment"

    first = _webhook(client, payload, "evt_1")
    assert first.status_code == 200, first.text
    assert first.json()["status"] == "processed"
    assert _webhook(client, payload, "evt_1").json()["status"] == "duplicate"
    # A second event for the same money must not issue or count anything again.
    assert _webhook(client, payload, "evt_2").status_code == 200

    summary = _summary(client, registration)
    assert summary["status"] == "confirmed"
    assert len(summary["tickets"]) == 1
    overview = client.get(f"/api/v1/events/{event['id']}/payments").json()
    assert len(overview["payments"]) == 1
    assert float(overview["totals"][0]["net"]) == 500
    packages = client.get(f"/api/v1/events/{event['id']}/packages").json()
    assert next(p for p in packages if p["id"] == event["paid_package_id"])["sold_count"] == 1

    payment_id = overview["payments"][0]["id"]
    refund = client.post(
        f"/api/v1/events/{event['id']}/payments/{payment_id}/refunds",
        json={"amount": "500", "reason": "Attendee withdrew", "cancel_registration": True},
    )
    assert refund.status_code == 200, refund.text
    assert refund.json()["status"] == "refund_pending"
    assert _summary(client, registration)["tickets"] == []
    processed = {
        "event": "refund.processed",
        "payload": {"refund": {"entity": {"id": "rfnd_pay_hook_1", "payment_id": "pay_hook_1"}}},
    }
    assert _webhook(client, processed, "evt_3").status_code == 200
    after = client.get(f"/api/v1/events/{event['id']}/payments").json()
    assert after["payments"][0]["status"] == "refunded"
    assert float(after["totals"][0]["net"]) == 0


def test_offline_payment_review_and_refunds(client: TestClient) -> None:
    org_id, event = _paid_event(client, "p4-offline")
    registration = _register(client, event, "ravi.offline@example.com")
    admin = f"/api/v1/events/{event['id']}"
    blocked = client.patch(f"{admin}/registrations/{registration['id']}", json={"status": "confirmed"})
    assert blocked.status_code == 409

    url, headers = _public(registration, "/payments")
    assert client.post(url, json={"method": "upi"}, headers=headers).status_code == 400
    assert client.post(url, json={"method": "bank_transfer"}, headers=headers).status_code == 400
    first = client.post(url, json={"method": "upi", "reference": "UTR1"}, headers=headers)
    assert first.status_code == 200, first.text
    payment_id = first.json()["payment_id"]
    receipt_url, _ = _public(registration, f"/payments/{payment_id}/receipt")
    bad = client.post(
        receipt_url, headers=headers, files={"file": ("x.png", b"<html>", "image/png")}
    )
    assert bad.status_code == 400
    good = client.post(
        receipt_url, headers=headers, files={"file": ("r.pdf", b"%PDF-1.4 r", "application/pdf")}
    )
    assert good.status_code == 200, good.text
    assert client.post(url, json={"method": "cash"}, headers=headers).status_code == 409

    rejected = client.post(f"{admin}/payments/{payment_id}/reject", json={"reason": "Not found"})
    assert rejected.status_code == 200, rejected.text
    assert _summary(client, registration)["status"] == "pending_payment"

    second = client.post(url, json={"method": "upi", "reference": "UTR2"}, headers=headers)
    payment_id = second.json()["payment_id"]
    verified = client.post(f"{admin}/payments/{payment_id}/verify")
    assert verified.status_code == 200, verified.text
    assert verified.json()["status"] == "paid"
    assert client.post(f"{admin}/payments/{payment_id}/verify").status_code == 409
    assert _summary(client, registration)["status"] == "confirmed"

    too_much = client.post(
        f"{admin}/payments/{payment_id}/refunds", json={"amount": "501", "reason": "Oops"}
    )
    assert too_much.status_code == 400
    partial = client.post(
        f"{admin}/payments/{payment_id}/refunds", json={"amount": "100", "reason": "Discount"}
    )
    assert partial.json()["status"] == "partially_refunded"
    assert len(_summary(client, registration)["tickets"]) == 1
    reconciled = client.post(f"{admin}/payments/{payment_id}/reconcile")
    assert reconciled.json()["reconciled_at"]
    revenue = client.get(f"/api/v1/organizations/{org_id}/dashboard").json()["revenue"]
    assert float(revenue[0]["amount"]) == 400


def test_payment_after_sell_out_is_waitlisted(client: TestClient) -> None:
    _, event = _paid_event(client, "p4-soldout", quantity=1)
    first = _register(client, event, "one.soldout@example.com")
    second = _register(client, event, "two.soldout@example.com")
    for registration, reference in ((first, "A"), (second, "B")):
        url, headers = _public(registration, "/payments")
        response = client.post(url, json={"method": "upi", "reference": reference}, headers=headers)
        assert response.status_code == 200, response.text
    admin = f"/api/v1/events/{event['id']}"
    for payment in client.get(f"{admin}/payments").json()["payments"]:
        assert client.post(f"{admin}/payments/{payment['id']}/verify").status_code == 200
    statuses = sorted(_summary(client, item)["status"] for item in (first, second))
    assert statuses == ["confirmed", "waitlisted"]
    assert client.get(f"{admin}/payments").json()["issues"]


def test_template_edits_keep_issued_versions(client: TestClient) -> None:
    """TC-016, plus reissue and tenant isolation."""
    _, event = _paid_event(client, "p4-template")
    admin = f"/api/v1/events/{event['id']}"
    registration = _register(client, event, "ravi.template@example.com")
    recorded = client.post(
        f"{admin}/payments",
        json={"registration_id": registration["id"], "method": "cash", "reference": "desk-1"},
    )
    assert recorded.status_code == 200, recorded.text
    ticket = client.get(f"{admin}/tickets").json()[0]
    assert ticket["template_version_number"] == 1

    template = client.get(f"{admin}/ticket-templates").json()[0]
    layout = template["layout"]
    layout["background"] = "#000000"
    saved = client.put(
        f"{admin}/ticket-templates/{template['id']}",
        json={"name": template["name"], "layout": layout},
    )
    assert saved.status_code == 200, saved.text
    assert saved.json()["version_number"] == 2
    unchanged = client.get(f"{admin}/tickets").json()[0]
    assert unchanged["template_version_id"] == ticket["template_version_id"]

    no_qr = {**layout, "elements": [e for e in layout["elements"] if e["type"] != "qr"]}
    assert client.post(f"{admin}/ticket-templates/preview", json=no_qr).status_code == 400
    assert client.post(f"{admin}/ticket-templates/preview", json=layout).content.startswith(b"\x89PNG")

    reissued = client.post(f"{admin}/tickets/{ticket['id']}/reissue")
    assert reissued.status_code == 200, reissued.text
    assert reissued.json()["ticket_code"] != ticket["ticket_code"]
    assert reissued.json()["template_version_number"] == 2
    assert client.get(f"{admin}/tickets/{ticket['id']}/download").status_code == 409

    _planner_session(client, "Other P4", "p4-intruder@example.com")
    for path in ("payments", "payment-settings", "tickets", "ticket-templates"):
        assert client.get(f"{admin}/{path}").status_code in {403, 404}, path
    assert client.get(f"{admin}/tickets/{ticket['id']}/download").status_code in {403, 404}
