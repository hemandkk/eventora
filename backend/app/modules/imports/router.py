from uuid import UUID

from fastapi import APIRouter, Depends, File, Header, UploadFile
from fastapi.responses import PlainTextResponse

from app.core.deps import AuthContext, get_current_auth, require_csrf
from app.core.exceptions import AppError
from app.modules.imports import service
from app.modules.imports.schemas import ImportJobPublic, ImportMappingUpdate
from app.modules.rbac.service import require_event_permission

router = APIRouter(tags=["imports"])


@router.get("/events/{event_id}/imports", response_model=list[ImportJobPublic])
def list_imports(event_id: UUID, auth: AuthContext = Depends(get_current_auth)) -> list[dict]:
    event = require_event_permission(auth.db, auth.user_id, event_id, "import.view")
    return service.list_jobs(auth.db, event)


@router.post("/events/{event_id}/imports", response_model=ImportJobPublic, dependencies=[Depends(require_csrf)])
async def upload_import(
    event_id: UUID,
    auth: AuthContext = Depends(get_current_auth),
    file: UploadFile = File(...),
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
) -> dict:
    event = require_event_permission(auth.db, auth.user_id, event_id, "import.manage")
    content = await file.read()
    if len(content) > service.MAX_IMPORT_BYTES:
        raise AppError("file_too_large", "Import files must be 5 MB or smaller", 400)
    return service.create_job(auth.db, event, auth.user, file.filename or "import.csv", content, idempotency_key)


@router.get("/events/{event_id}/imports/{job_id}")
def preview_import(event_id: UUID, job_id: UUID, auth: AuthContext = Depends(get_current_auth)) -> dict:
    event = require_event_permission(auth.db, auth.user_id, event_id, "import.view")
    return service.preview_job(auth.db, event, job_id)


@router.patch(
    "/events/{event_id}/imports/{job_id}",
    response_model=ImportJobPublic,
    dependencies=[Depends(require_csrf)],
)
def map_import(
    event_id: UUID, job_id: UUID, payload: ImportMappingUpdate, auth: AuthContext = Depends(get_current_auth)
) -> dict:
    event = require_event_permission(auth.db, auth.user_id, event_id, "import.manage")
    return service.update_mapping(auth.db, event, job_id, payload.column_mapping, payload.package_id)


@router.post(
    "/events/{event_id}/imports/{job_id}/run",
    response_model=ImportJobPublic,
    dependencies=[Depends(require_csrf)],
)
def run_import(event_id: UUID, job_id: UUID, auth: AuthContext = Depends(get_current_auth)) -> dict:
    event = require_event_permission(auth.db, auth.user_id, event_id, "import.manage")
    return service.run_import(auth.db, event, job_id, auth.user)


@router.get("/events/{event_id}/imports/{job_id}/invalid")
def invalid_rows(event_id: UUID, job_id: UUID, auth: AuthContext = Depends(get_current_auth)) -> PlainTextResponse:
    event = require_event_permission(auth.db, auth.user_id, event_id, "import.view")
    content = service.invalid_rows_csv(auth.db, event, job_id)
    return PlainTextResponse(content, media_type="text/csv")
