from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.modules.auth.models import User
from app.modules.organizations.models import Organization, OrganizationMember


def get_org_by_id(db: Session, org_id: UUID) -> Organization | None:
    return db.get(Organization, org_id)


def get_org_by_slug(db: Session, slug: str) -> Organization | None:
    return db.scalar(select(Organization).where(Organization.slug == slug))


def create_organization(
    db: Session,
    *,
    name: str,
    slug: str,
    description: str | None,
    created_by: UUID,
) -> Organization:
    org = Organization(name=name, slug=slug, description=description, created_by=created_by)
    db.add(org)
    db.flush()
    return org


def add_org_member(
    db: Session, *, organization_id: UUID, user_id: UUID, role: str
) -> OrganizationMember:
    member = OrganizationMember(organization_id=organization_id, user_id=user_id, role=role)
    db.add(member)
    db.flush()
    return member


def list_user_organizations(db: Session, user_id: UUID) -> list[tuple[Organization, str]]:
    stmt = (
        select(Organization, OrganizationMember.role)
        .join(OrganizationMember, OrganizationMember.organization_id == Organization.id)
        .where(OrganizationMember.user_id == user_id)
        .order_by(Organization.created_at.desc())
    )
    return list(db.execute(stmt).all())


def list_all_organizations(db: Session) -> list[tuple[Organization, str]]:
    stmt = select(Organization).order_by(Organization.created_at.desc())
    return [(org, "super_admin") for org in db.scalars(stmt).all()]


def list_org_members(db: Session, organization_id: UUID) -> list[tuple[OrganizationMember, User]]:
    stmt = (
        select(OrganizationMember, User)
        .join(User, User.id == OrganizationMember.user_id)
        .where(OrganizationMember.organization_id == organization_id)
        .order_by(OrganizationMember.joined_at.asc())
    )
    return list(db.execute(stmt).all())


def get_org_member_by_user(
    db: Session, organization_id: UUID, user_id: UUID
) -> OrganizationMember | None:
    stmt = select(OrganizationMember).where(
        OrganizationMember.organization_id == organization_id,
        OrganizationMember.user_id == user_id,
    )
    return db.scalar(stmt)
