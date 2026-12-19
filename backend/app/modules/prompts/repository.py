from uuid import UUID

from sqlalchemy import desc, select
from sqlalchemy.orm import Session, selectinload

from app.modules.prompts.models import PromptTemplate, PromptTestRun, PromptVersion


def list_workspace_templates(db: Session, workspace_id: UUID) -> list[PromptTemplate]:
    stmt = (
        select(PromptTemplate)
        .where(PromptTemplate.workspace_id == workspace_id)
        .order_by(desc(PromptTemplate.updated_at))
    )
    return list(db.scalars(stmt).all())


def get_template_detail(db: Session, template_id: UUID) -> PromptTemplate | None:
    stmt = (
        select(PromptTemplate)
        .options(
            selectinload(PromptTemplate.versions),
            selectinload(PromptTemplate.test_runs),
        )
        .where(PromptTemplate.id == template_id)
    )
    return db.scalar(stmt)


def get_version_by_id(db: Session, version_id: UUID) -> PromptVersion | None:
    return db.get(PromptVersion, version_id)


def get_latest_version(db: Session, template_id: UUID) -> PromptVersion | None:
    stmt = (
        select(PromptVersion)
        .where(PromptVersion.template_id == template_id)
        .order_by(desc(PromptVersion.version_number))
        .limit(1)
    )
    return db.scalar(stmt)


def get_test_run(db: Session, run_id: UUID) -> PromptTestRun | None:
    return db.get(PromptTestRun, run_id)
