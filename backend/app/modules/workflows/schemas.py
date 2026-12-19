from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class WorkflowNodeSchema(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    node_key: str = Field(..., min_length=1, max_length=80)
    node_type: str = Field(..., min_length=1, max_length=48)
    label: str = Field(..., min_length=1, max_length=160)
    config: dict[str, Any] = Field(default_factory=dict)
    position_index: int = 0


class WorkflowEdgeSchema(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    source_key: str = Field(..., min_length=1, max_length=80)
    target_key: str = Field(..., min_length=1, max_length=80)
    condition_label: str | None = None


class WorkflowTemplateInfo(BaseModel):
    id: str
    name: str
    description: str
    nodes: list[WorkflowNodeSchema]
    edges: list[WorkflowEdgeSchema]


class WorkflowCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    workspace_id: UUID
    name: str = Field(..., min_length=2, max_length=160)
    description: str | None = Field(default=None, max_length=500)
    nodes: list[WorkflowNodeSchema]
    edges: list[WorkflowEdgeSchema]


class WorkflowFromTemplateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    workspace_id: UUID
    template_id: str
    name: str | None = Field(default=None, max_length=160)


class WorkflowStepResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    node_key: str
    node_type: str
    label: str
    status: str
    output_data: dict[str, Any]
    latency_ms: int
    created_at: datetime


class WorkflowRunResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    workflow_id: UUID
    organization_id: UUID
    workspace_id: UUID
    input_payload: dict[str, Any]
    current_node_key: str | None
    status: str
    retry_count: int
    final_output: str | None
    error_message: str | None
    started_at: datetime
    completed_at: datetime | None
    created_at: datetime
    steps: list[WorkflowStepResponse] = []


class WorkflowResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    organization_id: UUID
    workspace_id: UUID
    name: str
    description: str | None
    status: str
    created_at: datetime
    updated_at: datetime


class WorkflowDetailResponse(WorkflowResponse):
    nodes: list[WorkflowNodeSchema] = []
    edges: list[WorkflowEdgeSchema] = []
    runs: list[WorkflowRunResponse] = []


class StartWorkflowRunRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    topic: str = Field(..., min_length=1, max_length=2000)
    provider: str | None = None
    model: str | None = None


class ApprovalRequestResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    workflow_run_id: UUID
    organization_id: UUID
    workspace_id: UUID
    node_key: str
    title: str
    summary: str
    status: str
    decided_by: UUID | None
    decision_note: str | None
    decided_at: datetime | None
    created_at: datetime


class ApprovalDecisionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    approved: bool
    note: str | None = Field(default=None, max_length=500)
