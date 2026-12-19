"""Aggregate ORM metadata import for Alembic migrations."""

from app.db.session import Base
from app.modules.agents.models import Agent, AgentRun
from app.modules.audit.models import AuditLog
from app.modules.auth.models import APIKey, RefreshToken, User
from app.modules.chat.models import Conversation, LLMUsageLog, Message
from app.modules.datasets.models import Dataset
from app.modules.evaluations.models import EvaluationRun
from app.modules.knowledge.models import (
    Document,
    DocumentChunk,
    DocumentPermission,
    DocumentVersion,
    IngestionJob,
    MessageSource,
)
from app.modules.multimodal.models import MultimodalJob
from app.modules.organizations.models import Organization, OrganizationMember
from app.modules.prompts.models import PromptTemplate, PromptTestRun, PromptVersion
from app.modules.training.models import RegisteredModel, TrainingJob
from app.modules.workflows.models import (
    ApprovalRequest,
    Workflow,
    WorkflowEdge,
    WorkflowNode,
    WorkflowRun,
    WorkflowStep,
)
from app.modules.workspaces.models import Workspace, WorkspaceMember

__all__ = [
    "Base",
    "User",
    "RefreshToken",
    "APIKey",
    "Organization",
    "OrganizationMember",
    "Workspace",
    "WorkspaceMember",
    "AuditLog",
    "Conversation",
    "Message",
    "LLMUsageLog",
    "Document",
    "DocumentVersion",
    "DocumentChunk",
    "IngestionJob",
    "DocumentPermission",
    "MessageSource",
    "PromptTemplate",
    "PromptVersion",
    "PromptTestRun",
    "Agent",
    "AgentRun",
    "Workflow",
    "WorkflowNode",
    "WorkflowEdge",
    "WorkflowRun",
    "WorkflowStep",
    "ApprovalRequest",
    "Dataset",
    "MultimodalJob",
    "TrainingJob",
    "RegisteredModel",
    "EvaluationRun",
]
