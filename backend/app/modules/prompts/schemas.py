from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class PromptCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    workspace_id: UUID
    name: str = Field(..., min_length=2, max_length=160)
    description: str | None = Field(default=None, max_length=500)
    category: str = Field(default="general", min_length=1, max_length=64)
    system_prompt: str = Field(default="", max_length=8000)
    user_template: str = Field(..., min_length=1, max_length=16000)
    provider: str = Field(default="simulator", max_length=64)
    model: str = Field(default="omnimind-sim-v1", max_length=160)
    temperature: float = Field(default=0.7, ge=0.0, le=2.0)
    max_tokens: int = Field(default=1024, ge=1, le=4096)
    changelog: str | None = Field(default="Initial version", max_length=300)


class PromptVersionCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    system_prompt: str = Field(default="", max_length=8000)
    user_template: str = Field(..., min_length=1, max_length=16000)
    provider: str = Field(default="simulator", max_length=64)
    model: str = Field(default="omnimind-sim-v1", max_length=160)
    temperature: float = Field(default=0.7, ge=0.0, le=2.0)
    max_tokens: int = Field(default=1024, ge=1, le=4096)
    changelog: str | None = Field(default=None, max_length=300)


class PromptVersionResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    template_id: UUID
    version_number: int
    system_prompt: str
    user_template: str
    variables: list[str]
    provider: str
    model: str
    temperature: float
    max_tokens: int
    changelog: str | None
    created_by: UUID | None
    created_at: datetime


class PromptTestRunResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    template_id: UUID
    version_id: UUID
    executed_by: UUID | None
    variables_input: dict[str, Any]
    rendered_prompt: str
    output_text: str
    provider: str
    model: str
    prompt_tokens: int
    completion_tokens: int
    latency_ms: int
    status: str
    error_message: str | None
    eval_score: float | None
    eval_notes: str | None
    created_at: datetime


class PromptTemplateResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    organization_id: UUID
    workspace_id: UUID
    created_by: UUID | None
    name: str
    description: str | None
    category: str
    latest_version: int
    created_at: datetime
    updated_at: datetime


class PromptTemplateDetailResponse(PromptTemplateResponse):
    versions: list[PromptVersionResponse] = []
    test_runs: list[PromptTestRunResponse] = []


class PromptTestRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    version_id: UUID | None = None
    variables: dict[str, str] = Field(default_factory=dict)
    provider: str | None = Field(default=None, max_length=64)
    model: str | None = Field(default=None, max_length=160)


class PromptCompareRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    version_a_id: UUID
    version_b_id: UUID
    variables: dict[str, str] = Field(default_factory=dict)


class PromptCompareResponse(BaseModel):
    template_id: UUID
    variables: dict[str, str]
    run_a: PromptTestRunResponse
    run_b: PromptTestRunResponse


class ScoreTestRunRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    eval_score: float = Field(..., ge=0.0, le=5.0)
    eval_notes: str | None = Field(default=None, max_length=1000)
