from typing import Any
from uuid import UUID

from fastapi import Request
from sqlalchemy.orm import Session

from app.modules.audit.models import AuditLog
from app.modules.audit.repository import create_audit_log, list_org_audit_logs


def extract_request_meta(request: Request | None) -> tuple[str | None, str | None]:
    if request is None:
        return None, None
    ip = request.client.host if request.client else None
    ua = request.headers.get("user-agent")
    return ip, ua


def record_event(
    db: Session,
    *,
    action: str,
    resource_type: str,
    resource_id: str | None = None,
    actor_user_id: UUID | None = None,
    organization_id: UUID | None = None,
    workspace_id: UUID | None = None,
    details: dict[str, Any] | None = None,
    request: Request | None = None,
) -> AuditLog:
    ip, ua = extract_request_meta(request)
    return create_audit_log(
        db,
        action=action,
        resource_type=resource_type,
        resource_id=resource_id,
        actor_user_id=actor_user_id,
        organization_id=organization_id,
        workspace_id=workspace_id,
        details=details,
        ip_address=ip,
        user_agent=ua,
    )


def get_organization_audit_logs(
    db: Session, organization_id: UUID, limit: int = 50, offset: int = 0
) -> list[AuditLog]:
    return list_org_audit_logs(db, organization_id, limit=limit, offset=offset)
