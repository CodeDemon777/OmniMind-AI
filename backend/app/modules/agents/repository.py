from uuid import UUID

from sqlalchemy import desc, select
from sqlalchemy.orm import Session, selectinload

from app.modules.agents.models import Agent, AgentRun


def list_workspace_agents(db: Session, workspace_id: UUID) -> list[Agent]:
    stmt = (
        select(Agent)
        .where(Agent.workspace_id == workspace_id)
        .order_by(desc(Agent.updated_at))
    )
    return list(db.scalars(stmt).all())


def get_agent_detail(db: Session, agent_id: UUID) -> Agent | None:
    stmt = (
        select(Agent)
        .options(selectinload(Agent.runs))
        .where(Agent.id == agent_id)
    )
    return db.scalar(stmt)


def get_run(db: Session, run_id: UUID) -> AgentRun | None:
    return db.get(AgentRun, run_id)
