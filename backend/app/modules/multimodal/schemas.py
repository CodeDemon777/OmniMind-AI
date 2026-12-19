from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class CapabilityItem(BaseModel):
    id: str
    modality: str
    name: str
    available: bool
    engine: str
    detail: str


class MultimodalJobResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    organization_id: UUID
    workspace_id: UUID
    modality: str
    engine: str
    filename: str | None
    status: str
    result_json: dict[str, Any]
    output_text: str | None
    created_at: datetime


class TTSRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    workspace_id: UUID
    text: str = Field(..., min_length=1, max_length=2000)
