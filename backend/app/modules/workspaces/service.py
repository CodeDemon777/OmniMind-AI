import re
from uuid import UUID

from fastapi import HTTPException, Request, status
from sqlalchemy.orm import Session

from app.modules.audit.service import record_event
from app.modules.auth.dependencies import (
    get_org_membership,
    get_workspace_membership,
    require_org_access,
    require_workspace_access,
)
from app.modules.auth.models import User
from app.modules.auth.repository import get_user_by_email
from app.modules.organizations.models import MemberRole
from app.modules.workspaces import repository
from app.modules.workspaces.models import WorkspaceMember
from app.modules.workspaces.schemas import (
    WorkspaceCreateRequest,
    WorkspaceMemberCreateRequest,
    WorkspaceMemberResponse,
    WorkspaceResponse,
    WorkspaceUpdateRequest,
)


def _slugify(value: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", value.lower()).strip("-")
    return slug[:80] or "workspace"


def _to_ws_response(ws, role: str | None) -> WorkspaceResponse:
    return WorkspaceResponse(
        id=ws.id,
        organization_id=ws.organization_id,
        name=ws.name,
        slug=ws.slug,
        description=ws.description,
        created_by=ws.created_by,
        created_at=ws.created_at,
        updated_at=ws.updated_at,
        role=role,
    )


def create_workspace(
    db: Session,
    user: User,
    payload: WorkspaceCreateRequest,
    request: Request,
) -> WorkspaceResponse:
    require_org_access(db, payload.organization_id, user, min_role=MemberRole.ORG_ADMIN)

    base_slug = payload.slug or _slugify(payload.name)
    slug = base_slug
    suffix = 1
    while repository.get_workspace_by_slug(db, payload.organization_id, slug) is not None:
        suffix += 1
        slug = f"{base_slug[:72]}-{suffix}"

    ws = repository.create_workspace(
        db,
        organization_id=payload.organization_id,
        name=payload.name,
        slug=slug,
        description=payload.description,
        created_by=user.id,
    )
    repository.add_workspace_member(
        db,
        workspace_id=ws.id,
        user_id=user.id,
        role=MemberRole.ORG_ADMIN.value,
    )
    record_event(
        db,
        action="workspace.created",
        resource_type="workspace",
        resource_id=str(ws.id),
        actor_user_id=user.id,
        organization_id=ws.organization_id,
        workspace_id=ws.id,
        details={"name": ws.name, "slug": ws.slug},
        request=request,
    )
    db.commit()
    db.refresh(ws)
    return _to_ws_response(ws, MemberRole.ORG_ADMIN.value)


def list_workspaces(
    db: Session, user: User, organization_id: UUID
) -> list[WorkspaceResponse]:
    _, org_role = require_org_access(db, organization_id, user, min_role=MemberRole.VIEWER)
    if user.is_super_admin or org_role == MemberRole.ORG_ADMIN.value:
        workspaces = repository.list_org_workspaces_for_admin(db, organization_id)
        return [_to_ws_response(ws, org_role) for ws in workspaces]
    rows = repository.list_org_workspaces_for_user(db, organization_id, user.id)
    return [_to_ws_response(ws, role) for ws, role in rows]


def get_workspace(db: Session, user: User, workspace_id: UUID) -> WorkspaceResponse:
    ws, role = require_workspace_access(db, workspace_id, user, min_role=MemberRole.VIEWER)
    return _to_ws_response(ws, role)


def update_workspace(
    db: Session,
    user: User,
    workspace_id: UUID,
    payload: WorkspaceUpdateRequest,
    request: Request,
) -> WorkspaceResponse:
    ws, role = require_workspace_access(db, workspace_id, user, min_role=MemberRole.ORG_ADMIN)
    if payload.name is not None:
        ws.name = payload.name.strip()
    if payload.description is not None:
        ws.description = payload.description
    record_event(
        db,
        action="workspace.updated",
        resource_type="workspace",
        resource_id=str(ws.id),
        actor_user_id=user.id,
        organization_id=ws.organization_id,
        workspace_id=ws.id,
        request=request,
    )
    db.commit()
    db.refresh(ws)
    return _to_ws_response(ws, role)


def list_members(
    db: Session, user: User, workspace_id: UUID
) -> list[WorkspaceMemberResponse]:
    require_workspace_access(db, workspace_id, user, min_role=MemberRole.VIEWER)
    rows = repository.list_workspace_members(db, workspace_id)
    return [
        WorkspaceMemberResponse(
            id=member.id,
            workspace_id=member.workspace_id,
            user_id=member.user_id,
            email=member_user.email,
            full_name=member_user.full_name,
            role=member.role,
            joined_at=member.joined_at,
        )
        for member, member_user in rows
    ]


def add_member(
    db: Session,
    user: User,
    workspace_id: UUID,
    payload: WorkspaceMemberCreateRequest,
    request: Request,
) -> WorkspaceMemberResponse:
    ws, _ = require_workspace_access(db, workspace_id, user, min_role=MemberRole.ORG_ADMIN)
    target = get_user_by_email(db, payload.email)
    if not target:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No user account exists for that email address.",
        )
    if not get_org_membership(db, ws.organization_id, target.id):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="User must be added to the organization before joining this workspace.",
        )
    if get_workspace_membership(db, workspace_id, target.id):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="User is already a member of this workspace.",
        )
    member = repository.add_workspace_member(
        db,
        workspace_id=workspace_id,
        user_id=target.id,
        role=payload.role.value,
    )
    record_event(
        db,
        action="workspace.member_added",
        resource_type="workspace_member",
        resource_id=str(member.id),
        actor_user_id=user.id,
        organization_id=ws.organization_id,
        workspace_id=ws.id,
        details={"member_email": target.email, "role": payload.role.value},
        request=request,
    )
    db.commit()
    db.refresh(member)
    return WorkspaceMemberResponse(
        id=member.id,
        workspace_id=member.workspace_id,
        user_id=target.id,
        email=target.email,
        full_name=target.full_name,
        role=member.role,
        joined_at=member.joined_at,
    )


def remove_member(
    db: Session,
    user: User,
    workspace_id: UUID,
    member_id: UUID,
    request: Request,
) -> None:
    ws, _ = require_workspace_access(db, workspace_id, user, min_role=MemberRole.ORG_ADMIN)
    member = db.get(WorkspaceMember, member_id)
    if not member or member.workspace_id != workspace_id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Member not found.")
    db.delete(member)
    record_event(
        db,
        action="workspace.member_removed",
        resource_type="workspace_member",
        resource_id=str(member_id),
        actor_user_id=user.id,
        organization_id=ws.organization_id,
        workspace_id=ws.id,
        request=request,
    )
    db.commit()
