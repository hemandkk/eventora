from uuid import UUID

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select

from app.core.deps import AuthContext, get_current_auth, platform_permission
from app.models import AuditLog
from app.modules.rbac.service import require_organization_permission

router = APIRouter(tags=["audit"])


def _page(db, stmt, count_stmt, page: int, page_size: int) -> dict:
    total = db.scalar(count_stmt) or 0
    items = list(db.scalars(stmt.order_by(AuditLog.created_at.desc()).offset((page - 1) * page_size).limit(page_size)))
    return {
        "items": [
            {
                "id": str(item.id),
                "action": item.action,
                "resource_type": item.resource_type,
                "resource_id": item.resource_id,
                "organization_id": str(item.organization_id) if item.organization_id else None,
                "event_id": str(item.event_id) if item.event_id else None,
                "actor_user_id": str(item.actor_user_id) if item.actor_user_id else None,
                "created_at": item.created_at.isoformat(),
                "metadata": item.metadata_json,
            }
            for item in items
        ],
        "total": total,
        "page": page,
        "page_size": page_size,
    }


@router.get("/platform/audit-logs")
def platform_audit(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    auth: AuthContext = Depends(platform_permission("platform.audit.view")),
) -> dict:
    stmt = select(AuditLog)
    count_stmt = select(func.count()).select_from(AuditLog)
    return _page(auth.db, stmt, count_stmt, page, page_size)


@router.get("/organizations/{org_id}/audit-logs")
def organization_audit(
    org_id: UUID,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    auth: AuthContext = Depends(get_current_auth),
) -> dict:
    require_organization_permission(auth.db, auth.user_id, org_id, "organization.audit.view")
    stmt = select(AuditLog).where(AuditLog.organization_id == org_id)
    count_stmt = select(func.count()).select_from(AuditLog).where(AuditLog.organization_id == org_id)
    return _page(auth.db, stmt, count_stmt, page, page_size)
