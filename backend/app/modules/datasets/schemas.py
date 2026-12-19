from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class DatasetResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    organization_id: UUID
    workspace_id: UUID
    name: str
    filename: str
    file_type: str
    file_size_bytes: int
    row_count: int
    column_count: int
    duplicate_row_count: int
    has_cleaned_version: bool = False
    status: str
    created_at: datetime
    updated_at: datetime


class DatasetDetailResponse(DatasetResponse):
    profile_json: dict[str, Any] = {}


class CleanDatasetRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    drop_duplicates: bool = True
    fill_missing: str = Field(default="mean_mode", pattern="^(none|mean_mode|drop_rows)$")


class AskDatasetRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    question: str = Field(..., min_length=1, max_length=2000)
    provider: str | None = None
    model: str | None = None


class AskDatasetResponse(BaseModel):
    dataset_id: UUID
    question: str
    answer: str
    provider: str
    model: str
    latency_ms: int
