from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class ToolInfoResponse(BaseModel):
    id: str
    name: str
    description: str
    sensitive: bool = False


class AgentCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    workspace_id: UUID
    name: str = Field(..., min_length=2, max_length=160)
    role_type: str = Field(default="research", min_length=1, max_length=64)
    description: str | None = Field(default=None, max_length=500)
    system_instructions: str = Field(default="", max_length=8000)
    provider: str = Field(default="simulator", max_length=64)
    model: str = Field(default="omnimind-sim-v1", max_length=160)
    allowed_tools: list[str] = Field(default_factory=lambda: ["list_documents", "search_knowledge"])
    max_steps: int = Field(default=5, ge=1, le=10)
    require_approval: bool = True


class AgentUpdateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str | None = Field(default=None, min_length=2, max_length=160)
    description: str | None = Field(default=None, max_length=500)
    system_instructions: str | None = Field(default=None, max_length=8000)
    provider: str | None = Field(default=None, max_length=64)
    model: str | None = Field(default=None, max_length=160)
    allowed_tools: list[str] | None = None
    max_steps: int | None = Field(default=None, ge=1, le=10)
    require_approval: bool | None = None
    is_active: bool | None = None


class AgentRunResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    agent_id: UUID
    organization_id: UUID
    workspace_id: UUID
    triggered_by: UUID | None
    task_input: str
    status: str
    steps_executed: int
    execution_logs: list[dict[str, Any]]
    pending_action: dict[str, Any] | None
    final_output: str | None
    error_message: str | None
    latency_ms: int
    approved_by: UUID | None
    approval_note: str | None
    started_at: datetime
    completed_at: datetime | None
    created_at: datetime


class AgentResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    organization_id: UUID
    workspace_id: UUID
    created_by: UUID | None
    name: str
    role_type: str
    description: str | None
    system_instructions: str
    provider: str
    model: str
    allowed_tools: list[str]
    max_steps: int
    require_approval: bool
    is_active: bool
    created_at: datetime
    updated_at: datetime


class AgentDetailResponse(AgentResponse):
    runs: list[AgentRunResponse] = []


class AgentRunCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    task_input: str = Field(..., min_length=1, max_length=4000)


class AgentApprovalRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    approved: bool
    note: str | None = Field(default=None, max_length=500)
