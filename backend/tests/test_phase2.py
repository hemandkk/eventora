from fastapi.testclient import TestClient

from tests.conftest import login
from tests.test_phase1 import _accept_invite, _create_planner


def _planner_session(client: TestClient, name: str, email: str) -> str:
    login(client, "admin@eventora.com", "ChangeMeNow!23")
    planner = _create_planner(client, name, email, "Owner")
    org_id = planner["organization"]["id"]
    token = planner["owner_invitation_token"]
    client.post("/api/v1/auth/logout")
    _accept_invite(client, token, "Owner", "Password123!")
    login(client, email, "Password123!")
    return org_id


def test_event_wizard_publish_and_public_site(client: TestClient) -> None:
    org_id = _planner_session(client, "Northstar Phase2", "phase2-owner@example.com")
    created = client.post(
        f"/api/v1/organizations/{org_id}/events",
        json={
            "title": "Harbor Leadership Forum",
            "slug": "harbor-leadership-forum",
            "description": "A published summit microsite.",
            "venue": "Grand Ballroom",
            "location": "Kochi",
            "visibility": "public",
            "theme_code": "harbor",
            "category": "conference",
        },
    )
    assert created.status_code == 200, created.text
    event = created.json()
    event_id = event["id"]
    assert event["slug"] == "harbor-leadership-forum"
    assert event["status"] == "draft"

    unpublished = client.get("/api/v1/public/events/harbor-leadership-forum")
    assert unpublished.status_code == 404

    branding = client.get(f"/api/v1/events/{event_id}/branding")
    assert branding.status_code == 200
    assert branding.json()["theme_code"] == "harbor"

    microsite = client.get(f"/api/v1/events/{event_id}/microsite")
    assert microsite.status_code == 200
    home = microsite.json()[0]
    sections = home["sections"]
    sections[1]["content"] = {"title": "About this event", "body": "Independent event branding."}
    updated = client.put(
        f"/api/v1/events/{event_id}/microsite/pages/{home['id']}/sections",
        json={"sections": sections},
    )
    assert updated.status_code == 200, updated.text

    seo = client.patch(
        f"/api/v1/events/{event_id}/microsite/pages/{home['id']}",
        json={"seo_title": "Harbor Leadership Forum", "seo_description": "Join the forum.", "robots_index": True},
    )
    assert seo.status_code == 200, seo.text

    published = client.post(f"/api/v1/events/{event_id}/publish")
    assert published.status_code == 200, published.text
    assert published.json()["status"] == "published"

    public = client.get("/api/v1/public/events/harbor-leadership-forum")
    assert public.status_code == 200, public.text
    payload = public.json()
    assert payload["event"]["title"] == "Harbor Leadership Forum"
    assert payload["seo"]["title"] == "Harbor Leadership Forum"
    assert payload["branding"]["theme_code"] == "harbor"
    about = next(section for section in payload["page"]["sections"] if section["section_type"] == "about")
    assert about["content"]["body"] == "Independent event branding."
    assert "members" not in payload
    assert "email" not in payload["event"]


def test_phase2_tenant_isolation_for_branding_and_microsite(client: TestClient) -> None:
    login(client, "admin@eventora.com", "ChangeMeNow!23")
    planner_a = _create_planner(client, "Planner Phase2 A", "p2a@example.com", "Owner A")
    planner_b = _create_planner(client, "Planner Phase2 B", "p2b@example.com", "Owner B")
    org_a = planner_a["organization"]["id"]
    org_b = planner_b["organization"]["id"]
    client.post("/api/v1/auth/logout")
    _accept_invite(client, planner_a["owner_invitation_token"], "Owner A", "Password123!")
    _accept_invite(client, planner_b["owner_invitation_token"], "Owner B", "Password123!")

    login(client, "p2a@example.com", "Password123!")
    event_a = client.post(f"/api/v1/organizations/{org_a}/events", json={"title": "Event Alpha"}).json()
    client.post("/api/v1/auth/logout")
    login(client, "p2b@example.com", "Password123!")
    denied_branding = client.get(f"/api/v1/events/{event_a['id']}/branding")
    assert denied_branding.status_code in {403, 404}
    denied_update = client.patch(
        f"/api/v1/events/{event_a['id']}/branding",
        json={"primary_color": "#000000"},
    )
    assert denied_update.status_code in {403, 404}
    denied_site = client.get(f"/api/v1/events/{event_a['id']}/microsite")
    assert denied_site.status_code in {403, 404}

    event_b = client.post(f"/api/v1/organizations/{org_b}/events", json={"title": "Event Beta"})
    assert event_b.status_code == 200


def test_duplicate_event_slug_rejected(client: TestClient) -> None:
    org_id = _planner_session(client, "Slug Planner", "slug-owner@example.com")
    first = client.post(
        f"/api/v1/organizations/{org_id}/events",
        json={"title": "First Event", "slug": "shared-slug"},
    )
    assert first.status_code == 200, first.text
    second = client.post(
        f"/api/v1/organizations/{org_id}/events",
        json={"title": "Second Event", "slug": "shared-slug"},
    )
    assert second.status_code == 409
