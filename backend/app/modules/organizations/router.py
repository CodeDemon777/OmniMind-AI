from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request, status
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.modules.audit.schemas import AuditLogResponse
from app.modules.audit.service import get_organization_audit_logs
from app.modules.auth.dependencies import get_current_user, require_org_access
from app.modules.auth.models import User
from app.modules.organizations import service
from app.modules.organizations.models import MemberRole
from app.modules.organizations.schemas import (
    OrganizationCreateRequest,
    OrganizationMemberCreateRequest,
    OrganizationMemberResponse,
    OrganizationMemberUpdateRequest,
    OrganizationResponse,
    OrganizationUpdateRequest,
)

router = APIRouter(prefix="/organizations", tags=["Organizations"])


@router.post("", response_model=OrganizationResponse, status_code=status.HTTP_201_CREATED)
def create_organization(
    payload: OrganizationCreateRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> OrganizationResponse:
    return service.create_organization(db, current_user, payload, request)


@router.get("", response_model=list[OrganizationResponse])
def list_organizations(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[OrganizationResponse]:
    return service.list_organizations(db, current_user)


@router.get("/{org_id}", response_model=OrganizationResponse)
def get_organization(
    org_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> OrganizationResponse:
    return service.get_organization(db, current_user, org_id)


@router.patch("/{org_id}", response_model=OrganizationResponse)
def update_organization(
    org_id: UUID,
    payload: OrganizationUpdateRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> OrganizationResponse:
    return service.update_organization(db, current_user, org_id, payload, request)


@router.get("/{org_id}/members", response_model=list[OrganizationMemberResponse])
def list_members(
    org_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[OrganizationMemberResponse]:
    return service.list_members(db, current_user, org_id)


@router.post(
    "/{org_id}/members",
    response_model=OrganizationMemberResponse,
    status_code=status.HTTP_201_CREATED,
)
def add_member(
    org_id: UUID,
    payload: OrganizationMemberCreateRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> OrganizationMemberResponse:
    return service.add_member(db, current_user, org_id, payload, request)


@router.patch("/{org_id}/members/{member_id}", response_model=OrganizationMemberResponse)
def update_member_role(
    org_id: UUID,
    member_id: UUID,
    payload: OrganizationMemberUpdateRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> OrganizationMemberResponse:
    return service.update_member_role(db, current_user, org_id, member_id, payload, request)


@router.delete("/{org_id}/members/{member_id}", status_code=status.HTTP_204_NO_CONTENT)
def remove_member(
    org_id: UUID,
    member_id: UUID,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> None:
    service.remove_member(db, current_user, org_id, member_id, request)


@router.get("/{org_id}/audit-logs", response_model=list[AuditLogResponse])
def list_audit_logs(
    org_id: UUID,
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[AuditLogResponse]:
    require_org_access(db, org_id, current_user, min_role=MemberRole.ORG_ADMIN)
    logs = get_organization_audit_logs(db, org_id, limit=limit, offset=offset)
    return [AuditLogResponse.model_validate(entry) for entry in logs]
