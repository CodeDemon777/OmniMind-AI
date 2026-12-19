import secrets
from uuid import UUID

from fastapi import Depends, HTTPException, Request, status
import jwt
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.security import decode_token
from app.db.session import get_db
from app.modules.auth.models import User
from app.modules.auth.repository import get_user_by_id
from app.modules.organizations.models import MemberRole, Organization, OrganizationMember
from app.modules.workspaces.models import Workspace, WorkspaceMember

settings = get_settings()

ROLE_RANK: dict[str, int] = {
    MemberRole.VIEWER.value: 1,
    MemberRole.ANALYST.value: 2,
    MemberRole.ORG_ADMIN.value: 3,
}

SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}


def verify_csrf_if_cookie_auth(request: Request) -> None:
    """Enforce double-submit CSRF check on unsafe methods using cookie auth."""
    if request.method in SAFE_METHODS:
        return
    csrf_cookie = request.cookies.get(settings.csrf_cookie_name)
    csrf_header = request.headers.get(settings.csrf_header_name)
    if not csrf_cookie or not csrf_header or not secrets.compare_digest(csrf_cookie, csrf_header):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="CSRF validation failed. Include a matching X-CSRF-Token header.",
        )


def _extract_access_token(request: Request) -> tuple[str | None, bool]:
    """Return (token, used_cookie)."""
    auth_header = request.headers.get("Authorization")
    if auth_header and auth_header.lower().startswith("bearer "):
        return auth_header[7:].strip(), False
    cookie_token = request.cookies.get(settings.access_cookie_name)
    if cookie_token:
        return cookie_token, True
    return None, False


def get_current_user(request: Request, db: Session = Depends(get_db)) -> User:
    token, used_cookie = _extract_access_token(request)
    if not token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    if used_cookie:
        verify_csrf_if_cookie_auth(request)

    try:
        payload = decode_token(token, expected_type="access")
        user_id = UUID(str(payload.get("sub")))
    except (jwt.InvalidTokenError, ValueError, TypeError):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired access token.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    user = get_user_by_id(db, user_id)
    if not user or not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User account not found or disabled.",
        )
    return user


def require_super_admin(current_user: User = Depends(get_current_user)) -> User:
    if not current_user.is_super_admin:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Super admin privileges required.",
        )
    return current_user


def get_org_membership(
    db: Session, organization_id: UUID, user_id: UUID
) -> OrganizationMember | None:
    return (
        db.query(OrganizationMember)
        .filter(
            OrganizationMember.organization_id == organization_id,
            OrganizationMember.user_id == user_id,
        )
        .first()
    )


def require_org_access(
    db: Session,
    organization_id: UUID,
    user: User,
    min_role: MemberRole = MemberRole.VIEWER,
) -> tuple[Organization, str]:
    org = db.get(Organization, organization_id)
    if not org:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Organization not found.",
        )
    if user.is_super_admin:
        return org, "super_admin"

    membership = get_org_membership(db, organization_id, user.id)
    if not membership:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You are not a member of this organization.",
        )
    if ROLE_RANK.get(membership.role, 0) < ROLE_RANK[min_role.value]:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"Requires organization role '{min_role.value}' or higher.",
        )
    return org, membership.role


def get_workspace_membership(
    db: Session, workspace_id: UUID, user_id: UUID
) -> WorkspaceMember | None:
    return (
        db.query(WorkspaceMember)
        .filter(
            WorkspaceMember.workspace_id == workspace_id,
            WorkspaceMember.user_id == user_id,
        )
        .first()
    )


def require_workspace_access(
    db: Session,
    workspace_id: UUID,
    user: User,
    min_role: MemberRole = MemberRole.VIEWER,
) -> tuple[Workspace, str]:
    workspace = db.get(Workspace, workspace_id)
    if not workspace:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Workspace not found.",
        )
    if user.is_super_admin:
        return workspace, "super_admin"

    org_membership = get_org_membership(db, workspace.organization_id, user.id)
    if org_membership and org_membership.role == MemberRole.ORG_ADMIN.value:
        return workspace, org_membership.role

    ws_membership = get_workspace_membership(db, workspace_id, user.id)
    if not ws_membership:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You do not have access to this workspace.",
        )
    if ROLE_RANK.get(ws_membership.role, 0) < ROLE_RANK[min_role.value]:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"Requires workspace role '{min_role.value}' or higher.",
        )
    return workspace, ws_membership.role
