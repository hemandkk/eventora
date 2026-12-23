"""Minimal Razorpay adapter. Card data never touches Eventora; checkout runs on Razorpay."""

import hashlib
import hmac

import httpx

from app.core.exceptions import AppError

BASE_URL = "https://api.razorpay.com/v1"


def _request(key_id: str, key_secret: str, method: str, path: str, json: dict | None = None) -> dict:
    try:
        response = httpx.request(
            method, f"{BASE_URL}{path}", auth=(key_id, key_secret), json=json, timeout=15
        )
        response.raise_for_status()
        return response.json()
    except (httpx.HTTPError, ValueError) as exc:
        # The gateway response is deliberately not echoed: it can contain account details.
        raise AppError("gateway_error", "The payment gateway request failed", 502) from exc


def create_order(key_id: str, key_secret: str, *, amount_minor: int, currency: str, receipt: str) -> dict:
    return _request(
        key_id,
        key_secret,
        "POST",
        "/orders",
        {"amount": amount_minor, "currency": currency, "receipt": receipt, "payment_capture": 1},
    )


def fetch_payment(key_id: str, key_secret: str, payment_id: str) -> dict:
    return _request(key_id, key_secret, "GET", f"/payments/{payment_id}")


def fetch_order_payments(key_id: str, key_secret: str, order_id: str) -> list[dict]:
    return _request(key_id, key_secret, "GET", f"/orders/{order_id}/payments").get("items", [])


def create_refund(key_id: str, key_secret: str, payment_id: str, *, amount_minor: int) -> dict:
    return _request(key_id, key_secret, "POST", f"/payments/{payment_id}/refund", {"amount": amount_minor})


def _matches(secret: str, message: bytes, signature: str) -> bool:
    expected = hmac.new(secret.encode(), message, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected.encode(), (signature or "").encode())


def verify_checkout_signature(key_secret: str, order_id: str, payment_id: str, signature: str) -> bool:
    return _matches(key_secret, f"{order_id}|{payment_id}".encode(), signature)


def verify_webhook_signature(webhook_secret: str, body: bytes, signature: str) -> bool:
    return _matches(webhook_secret, body, signature)
