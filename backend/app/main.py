import uuid
from collections.abc import Callable

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from starlette.middleware.base import BaseHTTPMiddleware

from app.core.config import get_settings
from app.core.database import SessionLocal
from app.core.exceptions import AppError, app_error_handler, unhandled_error_handler
from app.core.logging import configure_logging
from app.core.rls import set_rls_bypass
from app.modules.access_control.router import router as access_router
from app.modules.access_control.router import scanner_router
from app.modules.attendees.router import router as attendees_router
from app.modules.audit.router import router as audit_router
from app.modules.auth.router import router as auth_router
from app.modules.events.router import router as events_router
from app.modules.imports.router import router as imports_router
from app.modules.invitations.router import router as invitations_router
from app.modules.microsites.router import router as microsites_router
from app.modules.onsite.router import router as onsite_router
from app.modules.organizations.router import router as organizations_router
from app.modules.payments.router import router as payments_router
from app.modules.platform.router import router as platform_router
from app.modules.program import faces
from app.modules.program.public_router import router as public_program_router
from app.modules.program.router import router as program_router
from app.modules.registrations.router import router as registrations_router
from app.modules.tickets.router import router as tickets_router
from app.modules.users.router import router as users_router
from app.modules.workspaces.router import router as workspaces_router
from app.seed import run_seed

configure_logging()
settings = get_settings()


class RequestIdMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next: Callable):
        request.state.request_id = request.headers.get("x-request-id", str(uuid.uuid4()))
        response = await call_next(request)
        response.headers["x-request-id"] = request.state.request_id
        return response


def create_app() -> FastAPI:
    app = FastAPI(title="Eventora API", version="0.1.0", docs_url="/docs", openapi_url="/openapi.json")
    app.add_middleware(RequestIdMiddleware)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    app.add_exception_handler(AppError, app_error_handler)
    app.add_exception_handler(Exception, unhandled_error_handler)

    prefix = settings.api_v1_prefix
    app.include_router(auth_router, prefix=prefix)
    app.include_router(users_router, prefix=prefix)
    app.include_router(workspaces_router, prefix=prefix)
    app.include_router(platform_router, prefix=prefix)
    app.include_router(organizations_router, prefix=prefix)
    app.include_router(events_router, prefix=prefix)
    app.include_router(microsites_router, prefix=prefix)
    app.include_router(attendees_router, prefix=prefix)
    app.include_router(registrations_router, prefix=prefix)
    app.include_router(imports_router, prefix=prefix)
    app.include_router(payments_router, prefix=prefix)
    app.include_router(tickets_router, prefix=prefix)
    app.include_router(onsite_router, prefix=prefix)
    app.include_router(access_router, prefix=prefix)
    app.include_router(scanner_router, prefix=prefix)
    app.include_router(program_router, prefix=prefix)
    app.include_router(public_program_router, prefix=prefix)
    app.include_router(invitations_router, prefix=prefix)
    app.include_router(audit_router, prefix=prefix)

    @app.get("/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    @app.on_event("startup")
    def startup() -> None:
        db = SessionLocal()
        try:
            run_seed(db)
            # Retention is also enforced whenever face data is used.
            set_rls_bypass(db, True)
            faces.purge_expired(db)
            db.commit()
        finally:
            db.close()

    return app


app = create_app()
