from uuid import UUID

from fastapi import APIRouter, Depends, File, Form, Query, Request, UploadFile, status
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.modules.auth.dependencies import get_current_user
from app.modules.auth.models import User
from app.modules.knowledge import service
from app.modules.knowledge.schemas import (
    DocumentDetailResponse,
    DocumentResponse,
    KnowledgeQueryRequest,
    KnowledgeQueryResponse,
    KnowledgeSearchRequest,
    KnowledgeSearchResponse,
)
from app.modules.rag.embeddings import active_embedding_info

documents_router = APIRouter(prefix="/documents", tags=["Documents"])
knowledge_router = APIRouter(prefix="/knowledge", tags=["Knowledge & RAG"])


@documents_router.post("", response_model=DocumentResponse, status_code=status.HTTP_201_CREATED)
async def upload_document(
    request: Request,
    workspace_id: UUID = Form(...),
    title: str | None = Form(default=None),
    file: UploadFile = File(...),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> DocumentResponse:
    return await service.upload_and_ingest_document(
        db, current_user, workspace_id, file, title, request
    )


@documents_router.get("", response_model=list[DocumentResponse])
def list_documents(
    workspace_id: UUID = Query(...),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[DocumentResponse]:
    return service.list_documents(db, current_user, workspace_id)


@documents_router.get("/{document_id}", response_model=DocumentDetailResponse)
def get_document(
    document_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> DocumentDetailResponse:
    return service.get_document(db, current_user, document_id)


@documents_router.delete("/{document_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_document(
    document_id: UUID,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> None:
    service.delete_document(db, current_user, document_id, request)


@knowledge_router.get("/info")
def get_embedding_info(_: User = Depends(get_current_user)) -> dict:
    return active_embedding_info()


@knowledge_router.post("/search", response_model=KnowledgeSearchResponse)
def search_knowledge(
    payload: KnowledgeSearchRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> KnowledgeSearchResponse:
    return service.search_knowledge(db, current_user, payload)


@knowledge_router.post("/query", response_model=KnowledgeQueryResponse)
async def query_knowledge(
    payload: KnowledgeQueryRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> KnowledgeQueryResponse:
    return await service.query_knowledge_rag(db, current_user, payload, request)
