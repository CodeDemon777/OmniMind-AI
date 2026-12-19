from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.modules.auth.models import User
from app.modules.workspaces.models import Workspace, WorkspaceMember


def get_workspace_by_slug(
    db: Session, organization_id: UUID, slug: str
) -> Workspace | None:
    stmt = select(Workspace).where(
        Workspace.organization_id == organization_id,
        Workspace.slug == slug,
    )
    return db.scalar(stmt)


def create_workspace(
    db: Session,
    *,
    organization_id: UUID,
    name: str,
    slug: str,
    description: str | None,
    created_by: UUID,
) -> Workspace:
    ws = Workspace(
        organization_id=organization_id,
        name=name,
        slug=slug,
        description=description,
        created_by=created_by,
    )
    db.add(ws)
    db.flush()
    return ws


def add_workspace_member(
    db: Session, *, workspace_id: UUID, user_id: UUID, role: str
) -> WorkspaceMember:
    member = WorkspaceMember(workspace_id=workspace_id, user_id=user_id, role=role)
    db.add(member)
    db.flush()
    return member


def list_org_workspaces_for_admin(
    db: Session, organization_id: UUID
) -> list[Workspace]:
    stmt = (
        select(Workspace)
        .where(Workspace.organization_id == organization_id)
        .order_by(Workspace.created_at.desc())
    )
    return list(db.scalars(stmt).all())


def list_org_workspaces_for_user(
    db: Session, organization_id: UUID, user_id: UUID
) -> list[tuple[Workspace, str]]:
    stmt = (
        select(Workspace, WorkspaceMember.role)
        .join(WorkspaceMember, WorkspaceMember.workspace_id == Workspace.id)
        .where(
            Workspace.organization_id == organization_id,
            WorkspaceMember.user_id == user_id,
        )
        .order_by(Workspace.created_at.desc())
    )
    return list(db.execute(stmt).all())


def list_workspace_members(
    db: Session, workspace_id: UUID
) -> list[tuple[WorkspaceMember, User]]:
    stmt = (
        select(WorkspaceMember, User)
        .join(User, User.id == WorkspaceMember.user_id)
        .where(WorkspaceMember.workspace_id == workspace_id)
        .order_by(WorkspaceMember.joined_at.asc())
    )
    return list(db.execute(stmt).all())
