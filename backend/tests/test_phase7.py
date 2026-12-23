import io
import uuid
from datetime import timedelta

import pytest
from fastapi.testclient import TestClient
from PIL import Image
from sqlalchemy import func, select

from app.core.database import SessionLocal
from app.core.rls import set_rls_bypass
from app.core.security import derive_token, utcnow
from app.models import FaceMatch, FaceProfile
from app.modules.program import faces
from tests.conftest import login
from tests.test_phase2 import _planner_session
from tests.test_phase5 import PASSWORD, _event, _qr, _walk_in

RED, BLUE, GREEN = (220, 20, 20), (20, 20, 220), (20, 200, 20)


def _picture(colour=RED) -> bytes:
    buffer = io.BytesIO()
    Image.new("RGB", (640, 480), colour).save(buffer, "PNG")
    return buffer.getvalue()


def _file(colour=RED) -> dict:
    return {"file": ("picture.png", _picture(colour), "image/png")}


@pytest.fixture
def fake_faces(monkeypatch):
    """Stand in for the models: each dominant colour is one person, grey has no face."""

    def embed(data: bytes) -> list[list[float]]:
        pixel = Image.open(io.BytesIO(data)).convert("RGB").getpixel((0, 0))
        if max(pixel) - min(pixel) < 40:
            return []
        vector = [0.0, 0.0, 0.0]
        vector[pixel.index(max(pixel))] = 1.0
        return [vector]

    monkeypatch.setattr(faces, "embed", embed)
    monkeypatch.setattr(faces, "available", lambda: True)


def _guest(client: TestClient, api: str, package_id: str, name: str) -> tuple[dict, dict, dict]:
    response = _walk_in(client, api, package_id, name)
    assert response.status_code == 200, response.text
    registration = response.json()
    header = {"X-Registration-Token": derive_token("registration", uuid.UUID(registration["id"]))}
    return registration, registration["participants"][0], header


def _count(model, **where) -> int:
    db = SessionLocal()
    set_rls_bypass(db, True)
    query = select(func.count()).select_from(model)
    for key, value in where.items():
        query = query.where(getattr(model, key) == value)
    total = db.scalar(query)
    db.close()
    return total


def test_program_partners_and_attendance(client: TestClient) -> None:
    _, event, api = _event(client, "p7-program")
    public = f"/api/v1/public/events/{event['slug']}"
    speaker = client.post(f"{api}/speakers", json={"name": "Asha Rao", "published": True}).json()
    hidden = client.post(f"{api}/speakers", json={"name": "Secret Guest"}).json()
    assert client.put(f"{api}/images/speakers/{speaker['id']}", files=_file()).status_code == 200

    start = utcnow() + timedelta(minutes=10)
    body = {
        "title": "Opening keynote",
        "starts_at": start.isoformat(),
        "ends_at": (start + timedelta(hours=1)).isoformat(),
        "capacity": 1,
        "published": True,
        "track_attendance": True,
        "speaker_ids": [speaker["id"], hidden["id"]],
    }
    session = client.post(f"{api}/sessions", json=body)
    assert session.status_code == 200, session.text
    session = session.json()
    assert session["access_point_id"]
    backwards = body | {"ends_at": start.isoformat()}
    assert client.post(f"{api}/sessions", json=backwards).status_code == 422

    # Attendance uses the access engine, so capacity applies.
    _, first, _ = _guest(client, api, event["package_id"], "Early Bird")
    _, second, _ = _guest(client, api, event["package_id"], "Late Comer")
    scan_url = f"{api}/access-points/{session['access_point_id']}/scan"
    results = [
        client.post(
            scan_url, json={"code": _qr(person["ticket_id"]), "idempotency_key": f"s-{index:06}"}
        ).json()["result"]
        for index, person in enumerate((first, second))
    ]
    assert results == ["granted", "capacity_full"]

    client.post(f"{api}/sponsors", json={"name": "Acme", "published": True})
    client.post(f"{api}/sponsors", json={"name": "Draft Co"})
    client.post(f"{api}/sponsors", json={"name": "Guild", "kind": "partner", "published": True})
    bad = client.post(f"{api}/sponsors", json={"name": "X", "website": "javascript:alert(1)"})
    assert bad.status_code == 422

    booth = client.post(
        f"{api}/exhibitors", json={"name": "Robotics", "published": True, "staff_limit": 1}
    ).json()
    passes = f"{api}/exhibitors/{booth['id']}/passes"
    added = client.post(passes, json={"ticket_code": first["ticket_code"]})
    assert added.status_code == 200 and added.json()["staff"][0]["name"] == "Early Bird"
    assert client.post(passes, json={"ticket_code": second["ticket_code"]}).status_code == 409

    data = client.get(public).json()["program"]
    assert [item["name"] for item in data["speakers"]] == ["Asha Rao"]
    assert [item["name"] for item in data["sessions"][0]["speakers"]] == ["Asha Rao"]
    assert [item["name"] for item in data["sponsors"]] == ["Acme"]
    assert [item["name"] for item in data["partners"]] == ["Guild"]
    assert "staff" not in data["exhibitors"][0] and "booth_code" not in data["exhibitors"][0]
    assert client.get(f"{public}/images/speakers/{speaker['id']}").status_code == 200
    assert client.get(f"{public}/images/speakers/{hidden['id']}").status_code == 404
    client.post(f"{public}/booths/{booth['booth_code']}/visit")
    assert client.get(f"{api}/partners").json()["exhibitors"][0]["visits"] == 1

    # Deleting the session keeps the scan history and closes the access point.
    assert client.delete(f"{api}/program-items/sessions/{session['id']}").status_code == 200
    points = client.get(f"{api}/access-points").json()["access_points"]
    assert [item["status"] for item in points] == ["inactive"]


def test_face_matching_needs_consent_and_withdrawal_deletes(
    client: TestClient, fake_faces
) -> None:
    """TC-018."""
    _, event, api = _event(client, "p7-faces")
    registration, person, token = _guest(client, api, event["package_id"], "Red Person")
    attendee = f"/api/v1/public/registrations/{registration['id']}"
    shared = client.post(f"{api}/albums", json={"name": "Day one", "visibility": "attendees"}).json()
    draft = client.post(f"{api}/albums", json={"name": "Raw"}).json()

    def upload(album: dict, colour) -> str:
        response = client.post(f"{api}/albums/{album['id']}/photos", files=_file(colour))
        assert response.status_code == 200, response.text
        return response.json()["id"]

    def enrol(colour, confirmed: str = "true"):
        return client.post(
            f"{attendee}/face",
            headers=token,
            data={"participant_id": person["participant_id"], "confirmed": confirmed},
            files=_file(colour),
        )

    def mine() -> list[str]:
        seen = client.get(f"{attendee}/experience", headers=token).json()
        return [item["id"] for item in seen["people"][0]["matches"]]

    before = upload(shared, RED)
    upload(shared, BLUE)
    hidden = upload(draft, RED)
    assert _count(FaceProfile, event_id=event["id"]) == 0
    assert enrol(RED).status_code == 409  # not offered until the organizer turns it on
    on = client.put(f"{api}/face-matching", json={"enabled": True, "retention_days": 7})
    assert on.status_code == 200, on.text
    assert enrol(RED, "false").status_code == 400
    assert enrol((128, 128, 128)).status_code == 400
    assert enrol(RED).status_code == 200

    after = upload(shared, RED)
    assert sorted(mine()) == sorted([before, after])
    # Matches in unshared albums are never shown.
    assert hidden not in mine()
    assert client.get(f"{attendee}/photos/{hidden}", headers=token).status_code == 404
    assert client.get(f"{attendee}/photos/{before}", headers=token).status_code == 200
    full = client.get(f"{attendee}/photos/{before}?size=full", headers=token)
    assert full.status_code == 404  # downloads are off for this album
    assert client.get(f"{attendee}/experience").status_code == 404

    assert client.delete(
        f"{attendee}/face/{person['participant_id']}", headers=token
    ).status_code == 200
    upload(shared, RED)
    assert mine() == []
    assert _count(FaceProfile, event_id=event["id"]) == 0
    assert _count(FaceMatch, event_id=event["id"]) == 0

    # Retention: expired face data is erased.
    assert enrol(RED).status_code == 200
    db = SessionLocal()
    set_rls_bypass(db, True)
    profile = db.scalar(select(FaceProfile).where(FaceProfile.event_id == event["id"]))
    assert "1.0" not in profile.embedding  # stored encrypted
    profile.expires_at = utcnow() - timedelta(seconds=1)
    db.commit()
    db.close()
    assert mine() == []
    assert _count(FaceProfile, event_id=event["id"]) == 0

    # Switching the feature off erases everyone.
    assert enrol(RED).status_code == 200
    client.put(f"{api}/face-matching", json={"enabled": False})
    assert _count(FaceProfile, event_id=event["id"]) == 0
    assert _count(FaceMatch, event_id=event["id"]) == 0


def test_certificates_and_feedback(client: TestClient) -> None:
    _, event, api = _event(client, "p7-after")
    registration, person, token = _guest(client, api, event["package_id"], "Meera Iyer")
    attendee = f"/api/v1/public/registrations/{registration['id']}"
    certificate = f"{attendee}/certificates/{person['participant_id']}"
    settings = {"title": "Certificate", "body": "{{name}} attended {{event}}.", "released": False}
    assert client.put(f"{api}/certificates", json=settings).status_code == 200
    assert client.get(certificate, headers=token).status_code == 409
    client.put(f"{api}/certificates", json=settings | {"released": True})
    assert client.get(certificate, headers=token).status_code == 409  # not checked in
    client.post(
        f"{api}/check-ins/scan",
        json={"code": person["ticket_code"], "idempotency_key": "p7-in-01", "station": "Gate"},
    )
    issued = client.get(certificate, headers=token)
    assert issued.status_code == 200 and issued.content.startswith(b"%PDF")
    serial = issued.headers["content-disposition"].split('"')[1].removesuffix(".pdf")
    assert client.get(certificate, headers=token).headers["content-disposition"].count(serial) == 1
    assert client.get(f"/api/v1/public/certificates/{serial}").json()["name"] == "Meera Iyer"
    assert client.get("/api/v1/public/certificates/NOPE").status_code == 404

    questions = [
        {"id": "score", "label": "Rate the event", "type": "rating", "required": True},
        {"id": "note", "label": "Anything else?", "type": "text"},
    ]
    form = client.post(
        f"{api}/feedback-forms", json={"title": "Event feedback", "questions": questions}
    ).json()
    url = f"{attendee}/feedback/{form['id']}"
    body = {"participant_id": person["participant_id"], "answers": {"score": 4}}
    assert client.post(url, json=body, headers=token).status_code == 409  # closed
    client.put(
        f"{api}/feedback-forms/{form['id']}",
        json={"title": "Event feedback", "questions": questions, "status": "open"},
    )
    assert client.post(url, json=body | {"answers": {"score": 9}}, headers=token).status_code == 400
    assert client.post(url, json=body, headers=token).status_code == 200
    # Answering again replaces the first answer.
    again = body | {"answers": {"score": 2, "note": "Long queues"}}
    assert client.post(url, json=again, headers=token).status_code == 200
    summary = client.get(f"{api}/feedback-forms").json()[0]
    assert summary["responses"] == 1 and summary["results"][0]["average"] == 2
    assert summary["results"][1]["comments"] == ["Long queues"]
    changed = client.put(
        f"{api}/feedback-forms/{form['id']}",
        json={"title": "Event feedback", "questions": questions[:1], "status": "open"},
    )
    assert changed.status_code == 409


def test_photographer_limits_and_tenant_isolation(client: TestClient) -> None:
    _planner_session(client, "Lens Person", "p7-lens@example.com")
    client.post("/api/v1/auth/logout")
    client.cookies.clear()
    _, _event_row, api = _event(client, "p7-roles")
    album = client.post(f"{api}/albums", json={"name": "Stage"}).json()
    owners = client.post(f"{api}/albums/{album['id']}/photos", files=_file()).json()
    speaker = client.post(f"{api}/speakers", json={"name": "Private", "published": True}).json()
    added = client.post(
        f"{api}/members", json={"email": "p7-lens@example.com", "role_code": "photographer"}
    )
    assert added.status_code == 200, added.text
    client.post("/api/v1/auth/logout")
    client.cookies.clear()
    login(client, "p7-lens@example.com", PASSWORD)

    own = client.post(f"{api}/albums/{album['id']}/photos", files=_file(BLUE))
    assert own.status_code == 200, own.text
    assert client.delete(f"{api}/photos/{owners['id']}").status_code == 403
    assert client.delete(f"{api}/photos/{own.json()['id']}").status_code == 200
    assert client.post(f"{api}/albums", json={"name": "Mine"}).status_code == 403
    assert client.put(f"{api}/face-matching", json={"enabled": False}).status_code == 403
    assert client.post(f"{api}/speakers", json={"name": "No"}).status_code == 403

    # Another organization's event is out of reach, even by item id.
    client.post("/api/v1/auth/logout")
    client.cookies.clear()
    _, other_event, other_api = _event(client, "p7-other")
    assert client.get(f"{api}/program").status_code == 403
    assert client.get(f"{api}/albums").status_code == 403
    assert client.get(f"{other_api}/photos/{owners['id']}").status_code == 404
    assert client.put(
        f"{other_api}/speakers/{speaker['id']}", json={"name": "Taken"}
    ).status_code == 404
    public = f"/api/v1/public/events/{other_event['slug']}"
    assert client.get(f"{public}/images/speakers/{speaker['id']}").status_code == 404
    assert client.get(f"{public}/photos/{owners['id']}").status_code == 404
