from uuid import UUID

from sqlalchemy import desc, select
from sqlalchemy.orm import Session, selectinload

from app.modules.knowledge.models import Document, DocumentChunk, IngestionJob


def list_workspace_documents(db: Session, workspace_id: UUID) -> list[Document]:
    stmt = (
        select(Document)
        .where(Document.workspace_id == workspace_id)
        .order_by(desc(Document.created_at))
    )
    return list(db.scalars(stmt).all())


def get_document_detail(db: Session, document_id: UUID) -> Document | None:
    stmt = (
        select(Document)
        .options(selectinload(Document.ingestion_jobs))
        .where(Document.id == document_id)
    )
    return db.scalar(stmt)


def get_document_chunks_preview(
    db: Session, document_id: UUID, limit: int = 10
) -> list[DocumentChunk]:
    stmt = (
        select(DocumentChunk)
        .where(DocumentChunk.document_id == document_id)
        .order_by(DocumentChunk.chunk_index.asc())
        .limit(limit)
    )
    return list(db.scalars(stmt).all())


def search_workspace_chunks(
    db: Session,
    *,
    organization_id: UUID,
    workspace_id: UUID,
    query_embedding: list[float],
    candidate_limit: int = 20,
    document_ids: list[UUID] | None = None,
) -> list[tuple[DocumentChunk, Document, float]]:
    """
    Tenant-isolated pgvector cosine search.
    ALWAYS filters by organization_id and workspace_id before ranking.
    """
    distance_expr = DocumentChunk.embedding.cosine_distance(query_embedding)
    similarity_expr = (1.0 - distance_expr).label("cosine_similarity")

    stmt = (
        select(DocumentChunk, Document, similarity_expr)
        .join(Document, Document.id == DocumentChunk.document_id)
        .where(
            DocumentChunk.organization_id == organization_id,
            DocumentChunk.workspace_id == workspace_id,
            Document.status == "indexed",
        )
    )
    if document_ids:
        stmt = stmt.where(DocumentChunk.document_id.in_(document_ids))

    stmt = stmt.order_by(distance_expr.asc()).limit(candidate_limit)
    return list(db.execute(stmt).all())


def list_ingestion_jobs(db: Session, document_id: UUID) -> list[IngestionJob]:
    stmt = (
        select(IngestionJob)
        .where(IngestionJob.document_id == document_id)
        .order_by(desc(IngestionJob.created_at))
    )
    return list(db.scalars(stmt).all())
