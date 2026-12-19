from uuid import UUID

from fastapi import APIRouter, Depends, Query
from sqlalchemy import case, desc, func, select
from sqlalchemy.orm import Session

from app.db.redis_client import check_redis
from app.db.session import check_database, get_db
from app.modules.agents.models import Agent
from app.modules.auth.dependencies import get_current_user, require_workspace_access
from app.modules.auth.models import User
from app.modules.chat.models import LLMUsageLog
from app.modules.datasets.models import Dataset
from app.modules.evaluations.models import EvaluationRun
from app.modules.knowledge.models import Document
from app.modules.organizations.models import MemberRole
from app.modules.prompts.models import PromptTemplate
from app.modules.training.models import RegisteredModel
from app.modules.workflows.models import Workflow

router = APIRouter(prefix="/monitoring", tags=["Monitoring & LLMOps"])


@router.get("/usage")
def get_monitoring_usage(
    workspace_id: UUID = Query(...),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    require_workspace_access(db, workspace_id, current_user, min_role=MemberRole.VIEWER)

    agg = db.execute(
        select(
            func.count(LLMUsageLog.id).label("total_requests"),
            func.coalesce(func.sum(case((LLMUsageLog.status == "success", 1), else_=0)), 0).label("success_count"),
            func.coalesce(func.sum(case((LLMUsageLog.status != "success", 1), else_=0)), 0).label("error_count"),
            func.coalesce(func.sum(LLMUsageLog.total_tokens), 0).label("total_tokens"),
            func.coalesce(func.avg(LLMUsageLog.latency_ms), 0.0).label("avg_latency_ms"),
        ).where(LLMUsageLog.workspace_id == workspace_id)
    ).one()

    by_provider_rows = db.execute(
        select(
            LLMUsageLog.provider,
            func.count(LLMUsageLog.id).label("requests"),
            func.coalesce(func.sum(LLMUsageLog.total_tokens), 0).label("tokens"),
            func.coalesce(func.avg(LLMUsageLog.latency_ms), 0.0).label("avg_latency_ms"),
        )
        .where(LLMUsageLog.workspace_id == workspace_id)
        .group_by(LLMUsageLog.provider)
    ).all()

    recent_rows = db.scalars(
        select(LLMUsageLog)
        .where(LLMUsageLog.workspace_id == workspace_id)
        .order_by(desc(LLMUsageLog.created_at))
        .limit(20)
    ).all()

    total_req = int(agg.total_requests or 0)
    err_count = int(agg.error_count or 0)

    return {
        "workspace_id": str(workspace_id),
        "total_requests": total_req,
        "success_count": int(agg.success_count or 0),
        "error_count": err_count,
        "error_rate": round((err_count / total_req) if total_req else 0.0, 4),
        "total_tokens": int(agg.total_tokens or 0),
        "avg_latency_ms": round(float(agg.avg_latency_ms or 0.0), 1),
        "by_provider": [
            {
                "provider": r.provider,
                "requests": int(r.requests),
                "tokens": int(r.tokens),
                "avg_latency_ms": round(float(r.avg_latency_ms or 0.0), 1),
            }
            for r in by_provider_rows
        ],
        "recent_logs": [
            {
                "id": str(l.id),
                "provider": l.provider,
                "model": l.model,
                "total_tokens": l.total_tokens,
                "latency_ms": l.latency_ms,
                "status": l.status,
                "error_message": l.error_message,
                "created_at": l.created_at.isoformat(),
            }
            for l in recent_rows
        ],
        "resource_counts": {
            "documents": db.scalar(select(func.count(Document.id)).where(Document.workspace_id == workspace_id)) or 0,
            "prompts": db.scalar(select(func.count(PromptTemplate.id)).where(PromptTemplate.workspace_id == workspace_id)) or 0,
            "agents": db.scalar(select(func.count(Agent.id)).where(Agent.workspace_id == workspace_id)) or 0,
            "workflows": db.scalar(select(func.count(Workflow.id)).where(Workflow.workspace_id == workspace_id)) or 0,
            "datasets": db.scalar(select(func.count(Dataset.id)).where(Dataset.workspace_id == workspace_id)) or 0,
            "models": db.scalar(select(func.count(RegisteredModel.id)).where(RegisteredModel.workspace_id == workspace_id)) or 0,
            "evaluations": db.scalar(select(func.count(EvaluationRun.id)).where(EvaluationRun.workspace_id == workspace_id)) or 0,
        },
    }


@router.get("/health")
def get_monitoring_health(_: User = Depends(get_current_user)) -> dict:
    db_status = check_database()
    redis_status = check_redis()
    return {
        "status": "healthy" if db_status["connected"] and db_status["pgvector_enabled"] and redis_status["connected"] else "degraded",
        "database": db_status,
        "redis": redis_status,
    }
