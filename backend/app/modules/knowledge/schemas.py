from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class DocumentChunkPreview(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    chunk_index: int
    page_number: int | None
    content: str
    token_count: int


class IngestionJobResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    status: str
    chunks_created: int
    embedding_provider: str | None
    error_message: str | None
    started_at: datetime | None
    completed_at: datetime | None
    created_at: datetime


class DocumentResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    organization_id: UUID
    workspace_id: UUID
    uploaded_by: UUID | None
    title: str
    filename: str
    content_type: str
    file_size_bytes: int
    status: str
    chunk_count: int
    page_count: int
    embedding_provider: str | None
    embedding_model: str | None
    error_message: str | None
    created_at: datetime
    updated_at: datetime


class DocumentDetailResponse(DocumentResponse):
    ingestion_jobs: list[IngestionJobResponse] = []
    chunks_preview: list[DocumentChunkPreview] = []


class KnowledgeSearchRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    workspace_id: UUID
    query: str = Field(..., min_length=1, max_length=2000)
    top_k: int = Field(default=5, ge=1, le=20)
    document_ids: list[UUID] | None = None


class RetrievedChunk(BaseModel):
    citation_index: int
    chunk_id: UUID
    document_id: UUID
    document_title: str
    filename: str
    chunk_index: int
    page_number: int | None
    content: str
    cosine_similarity: float
    score: float


class KnowledgeSearchResponse(BaseModel):
    workspace_id: UUID
    query: str
    embedding_provider: str
    embedding_model: str
    results: list[RetrievedChunk]


class KnowledgeQueryRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    workspace_id: UUID
    question: str = Field(..., min_length=1, max_length=4000)
    top_k: int = Field(default=5, ge=1, le=12)
    document_ids: list[UUID] | None = None
    provider: str | None = Field(default=None, max_length=64)
    model: str | None = Field(default=None, max_length=160)
    temperature: float = Field(default=0.2, ge=0.0, le=2.0)


class KnowledgeQueryResponse(BaseModel):
    workspace_id: UUID
    question: str
    answer: str
    provider: str
    model: str
    embedding_provider: str
    embedding_model: str
    prompt_tokens: int
    completion_tokens: int
    latency_ms: int
    sources: list[RetrievedChunk]
    verification: dict[str, object] | None = None
