from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field

from app.core.deps import AuthContext, get_current_auth, require_csrf
from app.modules.auth.schemas import UserPublic
from app.modules.rbac.service import (
    user_event_permissions,
    user_organization_permissions,
    user_platform_permissions,
)

router = APIRouter(prefix="/users", tags=["users"])


class ProfileUpdate(BaseModel):
    full_name: str | None = Field(default=None, min_length=2, max_length=200)
    phone: str | None = None


@router.patch("/me", response_model=UserPublic, dependencies=[Depends(require_csrf)])
def update_me(payload: ProfileUpdate, auth: AuthContext = Depends(get_current_auth)) -> UserPublic:
    if payload.full_name is not None:
        auth.user.full_name = payload.full_name
    if payload.phone is not None:
        auth.user.phone = payload.phone
    auth.db.flush()
    return UserPublic.model_validate(auth.user)


@router.get("/me/permissions")
def my_permissions(auth: AuthContext = Depends(get_current_auth)) -> dict:
    workspace = auth.session.get("workspace") or {}
    permissions: set[str] = set(user_platform_permissions(auth.db, auth.user_id))
    if workspace.get("type") == "organization":
        from uuid import UUID

        permissions |= user_organization_permissions(auth.db, auth.user_id, UUID(workspace["id"]))
    if workspace.get("type") == "event":
        from uuid import UUID

        from app.models import Event

        event = auth.db.get(Event, UUID(workspace["id"]))
        if event:
            permissions |= user_event_permissions(auth.db, auth.user_id, event.organization_id, event.id)
    return {"permissions": sorted(permissions), "workspace": workspace}
