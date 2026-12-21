from uuid import UUID

from fastapi import APIRouter, Depends, Query

from app.core.deps import AuthContext, get_current_auth, require_csrf
from app.modules.attendees import service
from app.modules.attendees.schemas import (
    AttendeeCreate,
    AttendeePublic,
    AttendeeUpdate,
    ConsentPublic,
    ConsentUpdate,
    MatchDecision,
    MatchPublic,
    MergeRequest,
    NoteCreate,
    NotePublic,
)
from app.modules.rbac.service import require_event_permission

router = APIRouter(tags=["attendees"])


@router.get("/events/{event_id}/attendees", response_model=list[AttendeePublic])
def list_attendees(
    event_id: UUID,
    q: str | None = Query(default=None),
    auth: AuthContext = Depends(get_current_auth),
) -> list[dict]:
    event = require_event_permission(auth.db, auth.user_id, event_id, "attendee.view")
    return service.list_attendees(auth.db, event, q)


@router.post("/events/{event_id}/attendees", response_model=AttendeePublic, dependencies=[Depends(require_csrf)])
def create_attendee(event_id: UUID, payload: AttendeeCreate, auth: AuthContext = Depends(get_current_auth)) -> dict:
    event = require_event_permission(auth.db, auth.user_id, event_id, "attendee.create")
    attendee, _reused = service.create_attendee_record(auth.db, event, payload, actor=auth.user)
    return service.serialize_attendee(auth.db, attendee)


@router.get("/events/{event_id}/attendees/export")
def export_attendees(event_id: UUID, auth: AuthContext = Depends(get_current_auth)) -> dict:
    event = require_event_permission(auth.db, auth.user_id, event_id, "attendee.export")
    return {"items": service.export_attendees(auth.db, event)}


@router.get("/events/{event_id}/attendees/matches", response_model=list[MatchPublic])
def list_matches(event_id: UUID, auth: AuthContext = Depends(get_current_auth)) -> list[dict]:
    event = require_event_permission(auth.db, auth.user_id, event_id, "attendee.merge")
    return service.list_matches(auth.db, event)


@router.post(
    "/events/{event_id}/attendees/matches/{match_id}",
    dependencies=[Depends(require_csrf)],
)
def decide_match(
    event_id: UUID, match_id: UUID, payload: MatchDecision, auth: AuthContext = Depends(get_current_auth)
) -> dict:
    event = require_event_permission(auth.db, auth.user_id, event_id, "attendee.merge")
    return service.decide_match(auth.db, event, match_id, payload.action, auth.user, payload.reason)


@router.post("/events/{event_id}/attendees/merge", dependencies=[Depends(require_csrf)])
def merge_attendees(event_id: UUID, payload: MergeRequest, auth: AuthContext = Depends(get_current_auth)) -> dict:
    event = require_event_permission(auth.db, auth.user_id, event_id, "attendee.merge")
    return service.merge_attendees(
        auth.db, event, payload.source_attendee_id, payload.target_attendee_id, auth.user, payload.reason
    )


@router.get("/events/{event_id}/attendees/{attendee_id}")
def get_attendee(event_id: UUID, attendee_id: UUID, auth: AuthContext = Depends(get_current_auth)) -> dict:
    event = require_event_permission(auth.db, auth.user_id, event_id, "attendee.view")
    attendee = service.get_attendee(auth.db, event, attendee_id)
    return service.attendee_detail(auth.db, event, attendee)


@router.patch(
    "/events/{event_id}/attendees/{attendee_id}",
    response_model=AttendeePublic,
    dependencies=[Depends(require_csrf)],
)
def update_attendee(
    event_id: UUID, attendee_id: UUID, payload: AttendeeUpdate, auth: AuthContext = Depends(get_current_auth)
) -> dict:
    event = require_event_permission(auth.db, auth.user_id, event_id, "attendee.update")
    attendee = service.get_attendee(auth.db, event, attendee_id)
    return service.update_attendee(auth.db, event, attendee, payload, auth.user)


@router.post(
    "/events/{event_id}/attendees/{attendee_id}/notes",
    response_model=NotePublic,
    dependencies=[Depends(require_csrf)],
)
def add_note(
    event_id: UUID, attendee_id: UUID, payload: NoteCreate, auth: AuthContext = Depends(get_current_auth)
) -> dict:
    event = require_event_permission(auth.db, auth.user_id, event_id, "attendee.update")
    attendee = service.get_attendee(auth.db, event, attendee_id)
    return service.add_note(auth.db, event, attendee, payload.body, auth.user)


@router.post(
    "/events/{event_id}/attendees/{attendee_id}/consents",
    response_model=ConsentPublic,
    dependencies=[Depends(require_csrf)],
)
def update_consent(
    event_id: UUID, attendee_id: UUID, payload: ConsentUpdate, auth: AuthContext = Depends(get_current_auth)
) -> dict:
    event = require_event_permission(auth.db, auth.user_id, event_id, "attendee.update")
    attendee = service.get_attendee(auth.db, event, attendee_id)
    return service.upsert_consent(auth.db, event, attendee, payload, auth.user)
