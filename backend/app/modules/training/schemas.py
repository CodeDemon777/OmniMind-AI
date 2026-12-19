from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class TrainingJobCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    workspace_id: UUID
    name: str = Field(..., min_length=2, max_length=160)
    task_type: str = Field(default="lora_finetune", max_length=64)
    base_model: str = Field(..., min_length=2, max_length=160)
    dataset_name: str = Field(default="", max_length=160)
    environment: str = Field(default="colab", pattern="^(colab|kaggle|local)$")
    hyperparameters: dict[str, Any] = Field(default_factory=dict)
    notes: str | None = None


class TrainingJobUpdateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: str | None = Field(default=None, pattern="^(planned|running|completed|failed)$")
    metrics_json: dict[str, Any] | None = None
    artifact_path: str | None = None
    notes: str | None = None


class TrainingJobResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    organization_id: UUID
    workspace_id: UUID
    name: str
    task_type: str
    base_model: str
    dataset_name: str
    environment: str
    hyperparameters: dict[str, Any]
    metrics_json: dict[str, Any]
    status: str
    artifact_path: str | None
    notes: str | None
    created_at: datetime
    updated_at: datetime


class RegisteredModelCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    workspace_id: UUID
    training_job_id: UUID | None = None
    name: str = Field(..., min_length=2, max_length=160)
    version: str = Field(default="1.0.0", max_length=48)
    base_model: str = Field(..., min_length=2, max_length=160)
    task_type: str = Field(default="classification", max_length=64)
    provider_hint: str = Field(default="huggingface", max_length=64)
    artifact_uri: str | None = None
    license_name: str = Field(default="Verify Before Commercial Use", max_length=80)
    metrics_json: dict[str, Any] = Field(default_factory=dict)
    model_card_md: str = ""


class RegisteredModelResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    organization_id: UUID
    workspace_id: UUID
    training_job_id: UUID | None
    name: str
    version: str
    base_model: str
    task_type: str
    provider_hint: str
    artifact_uri: str | None
    license_name: str
    metrics_json: dict[str, Any]
    model_card_md: str
    is_active: bool
    created_at: datetime
