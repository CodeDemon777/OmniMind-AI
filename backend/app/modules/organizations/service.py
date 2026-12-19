import re
from uuid import UUID

from fastapi import HTTPException, Request, status
from sqlalchemy.orm import Session

from app.modules.audit.service import record_event
from app.modules.auth.dependencies import require_org_access
from app.modules.auth.models import User
from app.modules.auth.repository import get_user_by_email
from app.modules.organizations import repository
from app.modules.organizations.models import MemberRole, OrganizationMember
from app.modules.organizations.schemas import (
    OrganizationCreateRequest,
    OrganizationMemberCreateRequest,
    OrganizationMemberResponse,
    OrganizationMemberUpdateRequest,
    OrganizationResponse,
    OrganizationUpdateRequest,
)


def slugify(value: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", value.lower()).strip("-")
    return slug[:80] or "org"


def _to_org_response(org, role: str | None) -> OrganizationResponse:
    return OrganizationResponse(
        id=org.id,
        name=org.name,
        slug=org.slug,
        description=org.description,
        created_by=org.created_by,
        created_at=org.created_at,
        updated_at=org.updated_at,
        role=role,
    )


def create_organization(
    db: Session,
    user: User,
    payload: OrganizationCreateRequest,
    request: Request,
) -> OrganizationResponse:
    base_slug = payload.slug or slugify(payload.name)
    slug = base_slug
    suffix = 1
    while repository.get_org_by_slug(db, slug) is not None:
        suffix += 1
        slug = f"{base_slug[:72]}-{suffix}"

    org = repository.create_organization(
        db,
        name=payload.name,
        slug=slug,
        description=payload.description,
        created_by=user.id,
    )
    repository.add_org_member(
        db,
        organization_id=org.id,
        user_id=user.id,
        role=MemberRole.ORG_ADMIN.value,
    )
    record_event(
        db,
        action="organization.created",
        resource_type="organization",
        resource_id=str(org.id),
        actor_user_id=user.id,
        organization_id=org.id,
        details={"name": org.name, "slug": org.slug},
        request=request,
    )
    db.commit()
    db.refresh(org)
    return _to_org_response(org, MemberRole.ORG_ADMIN.value)


def list_organizations(db: Session, user: User) -> list[OrganizationResponse]:
    rows = (
        repository.list_all_organizations(db)
        if user.is_super_admin
        else repository.list_user_organizations(db, user.id)
    )
    return [_to_org_response(org, role) for org, role in rows]


def get_organization(db: Session, user: User, org_id: UUID) -> OrganizationResponse:
    org, role = require_org_access(db, org_id, user, min_role=MemberRole.VIEWER)
    return _to_org_response(org, role)


def update_organization(
    db: Session,
    user: User,
    org_id: UUID,
    payload: OrganizationUpdateRequest,
    request: Request,
) -> OrganizationResponse:
    org, role = require_org_access(db, org_id, user, min_role=MemberRole.ORG_ADMIN)
    if payload.name is not None:
        org.name = payload.name.strip()
    if payload.description is not None:
        org.description = payload.description
    record_event(
        db,
        action="organization.updated",
        resource_type="organization",
        resource_id=str(org.id),
        actor_user_id=user.id,
        organization_id=org.id,
        request=request,
    )
    db.commit()
    db.refresh(org)
    return _to_org_response(org, role)


def list_members(db: Session, user: User, org_id: UUID) -> list[OrganizationMemberResponse]:
    require_org_access(db, org_id, user, min_role=MemberRole.VIEWER)
    rows = repository.list_org_members(db, org_id)
    return [
        OrganizationMemberResponse(
            id=member.id,
            organization_id=member.organization_id,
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
    org_id: UUID,
    payload: OrganizationMemberCreateRequest,
    request: Request,
) -> OrganizationMemberResponse:
    require_org_access(db, org_id, user, min_role=MemberRole.ORG_ADMIN)
    target = get_user_by_email(db, payload.email)
    if not target:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No user account exists for that email address.",
        )
    if repository.get_org_member_by_user(db, org_id, target.id):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="User is already a member of this organization.",
        )
    member = repository.add_org_member(
        db,
        organization_id=org_id,
        user_id=target.id,
        role=payload.role.value,
    )
    record_event(
        db,
        action="organization.member_added",
        resource_type="organization_member",
        resource_id=str(member.id),
        actor_user_id=user.id,
        organization_id=org_id,
        details={"member_email": target.email, "role": payload.role.value},
        request=request,
    )
    db.commit()
    db.refresh(member)
    return OrganizationMemberResponse(
        id=member.id,
        organization_id=member.organization_id,
        user_id=target.id,
        email=target.email,
        full_name=target.full_name,
        role=member.role,
        joined_at=member.joined_at,
    )


def update_member_role(
    db: Session,
    user: User,
    org_id: UUID,
    member_id: UUID,
    payload: OrganizationMemberUpdateRequest,
    request: Request,
) -> OrganizationMemberResponse:
    require_org_access(db, org_id, user, min_role=MemberRole.ORG_ADMIN)
    member = db.get(OrganizationMember, member_id)
    if not member or member.organization_id != org_id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Member not found.")
    if member.role == MemberRole.ORG_ADMIN.value and payload.role != MemberRole.ORG_ADMIN:
        admin_count = (
            db.query(OrganizationMember)
            .filter(
                OrganizationMember.organization_id == org_id,
                OrganizationMember.role == MemberRole.ORG_ADMIN.value,
            )
            .count()
        )
        if admin_count <= 1:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Cannot demote the last organization admin.",
            )
    member.role = payload.role.value
    target = db.get(User, member.user_id)
    record_event(
        db,
        action="organization.member_role_updated",
        resource_type="organization_member",
        resource_id=str(member.id),
        actor_user_id=user.id,
        organization_id=org_id,
        details={"new_role": member.role},
        request=request,
    )
    db.commit()
    db.refresh(member)
    return OrganizationMemberResponse(
        id=member.id,
        organization_id=member.organization_id,
        user_id=member.user_id,
        email=target.email,
        full_name=target.full_name,
        role=member.role,
        joined_at=member.joined_at,
    )


def remove_member(
    db: Session,
    user: User,
    org_id: UUID,
    member_id: UUID,
    request: Request,
) -> None:
    require_org_access(db, org_id, user, min_role=MemberRole.ORG_ADMIN)
    member = db.get(OrganizationMember, member_id)
    if not member or member.organization_id != org_id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Member not found.")
    if member.role == MemberRole.ORG_ADMIN.value:
        admin_count = (
            db.query(OrganizationMember)
            .filter(
                OrganizationMember.organization_id == org_id,
                OrganizationMember.role == MemberRole.ORG_ADMIN.value,
            )
            .count()
        )
        if admin_count <= 1:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Cannot remove the last organization admin.",
            )
    db.delete(member)
    record_event(
        db,
        action="organization.member_removed",
        resource_type="organization_member",
        resource_id=str(member_id),
        actor_user_id=user.id,
        organization_id=org_id,
        request=request,
    )
    db.commit()
