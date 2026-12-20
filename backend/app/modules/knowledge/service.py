from dataclasses import asdict
from datetime import datetime, timezone
import hashlib
from pathlib import Path
from uuid import UUID, uuid4

from fastapi import HTTPException, Request, UploadFile, status
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.hallucination.detector import verify_response_grounding
from app.modules.audit.service import record_event
from app.rsi.experience_collector import record_experience
from app.optimization.inference_monitor import compute_tokens_per_sec
from app.modules.auth.dependencies import require_workspace_access
from app.modules.auth.models import User
from app.modules.chat import repository as chat_repo
from app.modules.knowledge import repository
from app.modules.knowledge.models import (
    Document,
    DocumentChunk,
    DocumentVersion,
    IngestionJob,
)
from app.modules.knowledge.schemas import (
    DocumentChunkPreview,
    DocumentDetailResponse,
    DocumentResponse,
    IngestionJobResponse,
    KnowledgeQueryRequest,
    KnowledgeQueryResponse,
    KnowledgeSearchRequest,
    KnowledgeSearchResponse,
    RetrievedChunk,
)
from app.modules.llm.base import ChatMessage, LLMProviderError
from app.modules.llm.service import generate_completion
from app.modules.organizations.models import MemberRole
from app.modules.rag.chunking import chunk_pages
from app.modules.rag.embeddings import embed_texts
from app.modules.rag.extraction import extract_text_from_file
from app.modules.rag.reranker import hybrid_rerank_score

settings = get_settings()

ALLOWED_EXTENSIONS = {".pdf", ".docx", ".txt", ".md"}


def _sanitize_filename(filename: str) -> str:
    return Path(filename or "document.txt").name.strip()[:240] or "document.txt"


def _resolve_upload_root() -> Path:
    base = Path(settings.upload_dir)
    if not base.is_absolute():
        base = Path.cwd() / base
    base.mkdir(parents=True, exist_ok=True)
    return base


async def upload_and_ingest_document(
    db: Session,
    user: User,
    workspace_id: UUID,
    file: UploadFile,
    title: str | None,
    request: Request,
) -> DocumentResponse:
    ws, _ = require_workspace_access(db, workspace_id, user, min_role=MemberRole.ANALYST)

    safe_filename = _sanitize_filename(file.filename or "")
    ext = Path(safe_filename).suffix.lower()
    if ext not in ALLOWED_EXTENSIONS:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Unsupported file type '{ext}'. Allowed: PDF, DOCX, TXT, MD.",
        )

    raw_bytes = await file.read()
    max_bytes = settings.max_upload_size_mb * 1024 * 1024
    if not raw_bytes:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Uploaded file is empty.",
        )
    if len(raw_bytes) > max_bytes:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail=f"File exceeds maximum size of {settings.max_upload_size_mb} MB.",
        )

    checksum = hashlib.sha256(raw_bytes).hexdigest()
    doc_id = uuid4()
    storage_dir = _resolve_upload_root() / str(ws.organization_id) / str(ws.id)
    storage_dir.mkdir(parents=True, exist_ok=True)
    stored_path = storage_dir / f"{doc_id}{ext}"
    stored_path.write_bytes(raw_bytes)

    doc_title = (title or Path(safe_filename).stem).strip()[:240] or safe_filename
    document = Document(
        id=doc_id,
        organization_id=ws.organization_id,
        workspace_id=ws.id,
        uploaded_by=user.id,
        title=doc_title,
        filename=safe_filename,
        content_type=file.content_type or "application/octet-stream",
        file_size_bytes=len(raw_bytes),
        sha256_checksum=checksum,
        storage_path=str(stored_path),
        status="processing",
    )
    db.add(document)
    db.flush()

    db.add(
        DocumentVersion(
            document_id=document.id,
            version_number=1,
            filename=safe_filename,
            file_size_bytes=len(raw_bytes),
            sha256_checksum=checksum,
            storage_path=str(stored_path),
            uploaded_by=user.id,
        )
    )

    job = IngestionJob(
        document_id=document.id,
        organization_id=ws.organization_id,
        workspace_id=ws.id,
        status="running",
        started_at=datetime.now(timezone.utc),
    )
    db.add(job)
    db.flush()

    try:
        pages = extract_text_from_file(stored_path, ext)
        chunks = chunk_pages(
            pages,
            chunk_size=settings.rag_chunk_size,
            chunk_overlap=settings.rag_chunk_overlap,
        )
        if not chunks:
            raise ValueError("No readable text content could be extracted from this document.")

        vectors, emb_provider, emb_model = embed_texts([c.content for c in chunks])
        for chunk, vector in zip(chunks, vectors, strict=True):
            db.add(
                DocumentChunk(
                    document_id=document.id,
                    organization_id=ws.organization_id,
                    workspace_id=ws.id,
                    chunk_index=chunk.chunk_index,
                    page_number=chunk.page_number,
                    content=chunk.content,
                    token_count=chunk.token_count,
                    embedding=vector,
                    metadata_json={
                        "filename": safe_filename,
                        "document_title": doc_title,
                        "page_number": chunk.page_number,
                    },
                )
            )

        document.status = "indexed"
        document.chunk_count = len(chunks)
        document.page_count = len(pages)
        document.embedding_provider = emb_provider
        document.embedding_model = emb_model

        job.status = "completed"
        job.chunks_created = len(chunks)
        job.embedding_provider = emb_provider
        job.completed_at = datetime.now(timezone.utc)

        record_event(
            db,
            action="document.uploaded",
            resource_type="document",
            resource_id=str(document.id),
            actor_user_id=user.id,
            organization_id=ws.organization_id,
            workspace_id=ws.id,
            details={
                "filename": safe_filename,
                "chunks": len(chunks),
                "embedding_provider": emb_provider,
            },
            request=request,
        )
        db.commit()
        db.refresh(document)
        return DocumentResponse.model_validate(document)
    except Exception as exc:
        document.status = "failed"
        document.error_message = str(exc)
        job.status = "failed"
        job.error_message = str(exc)
        job.completed_at = datetime.now(timezone.utc)
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Document ingestion failed: {exc}",
        ) from exc


def list_documents(db: Session, user: User, workspace_id: UUID) -> list[DocumentResponse]:
    require_workspace_access(db, workspace_id, user, min_role=MemberRole.VIEWER)
    docs = repository.list_workspace_documents(db, workspace_id)
    return [DocumentResponse.model_validate(d) for d in docs]


def get_document(db: Session, user: User, document_id: UUID) -> DocumentDetailResponse:
    doc = repository.get_document_detail(db, document_id)
    if not doc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found.")
    require_workspace_access(db, doc.workspace_id, user, min_role=MemberRole.VIEWER)
    chunks = repository.get_document_chunks_preview(db, doc.id, limit=12)
    return DocumentDetailResponse(
        **DocumentResponse.model_validate(doc).model_dump(),
        ingestion_jobs=[IngestionJobResponse.model_validate(j) for j in doc.ingestion_jobs],
        chunks_preview=[DocumentChunkPreview.model_validate(c) for c in chunks],
    )


def delete_document(db: Session, user: User, document_id: UUID, request: Request) -> None:
    doc = db.get(Document, document_id)
    if not doc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found.")
    require_workspace_access(db, doc.workspace_id, user, min_role=MemberRole.ANALYST)

    stored_path = Path(doc.storage_path)
    org_id = doc.organization_id
    ws_id = doc.workspace_id
    filename = doc.filename

    db.delete(doc)
    record_event(
        db,
        action="document.deleted",
        resource_type="document",
        resource_id=str(document_id),
        actor_user_id=user.id,
        organization_id=org_id,
        workspace_id=ws_id,
        details={"filename": filename},
        request=request,
    )
    db.commit()

    try:
        if stored_path.exists():
            stored_path.unlink()
    except OSError:
        pass


def search_knowledge(
    db: Session, user: User, payload: KnowledgeSearchRequest
) -> KnowledgeSearchResponse:
    ws, _ = require_workspace_access(
        db, payload.workspace_id, user, min_role=MemberRole.VIEWER
    )
    vectors, emb_provider, emb_model = embed_texts([payload.query])
    query_vec = vectors[0]

    raw_hits = repository.search_workspace_chunks(
        db,
        organization_id=ws.organization_id,
        workspace_id=ws.id,
        query_embedding=query_vec,
        candidate_limit=max(payload.top_k * 4, 20),
        document_ids=payload.document_ids,
    )

    reranked: list[tuple[float, float, DocumentChunk, Document]] = []
    for chunk, doc, cosine_sim in raw_hits:
        cos_val = float(cosine_sim)
        score = hybrid_rerank_score(cos_val, payload.query, chunk.content)
        reranked.append((score, cos_val, chunk, doc))

    reranked.sort(key=lambda item: item[0], reverse=True)
    top_items = reranked[: payload.top_k]

    results = [
        RetrievedChunk(
            citation_index=idx,
            chunk_id=chunk.id,
            document_id=doc.id,
            document_title=doc.title,
            filename=doc.filename,
            chunk_index=chunk.chunk_index,
            page_number=chunk.page_number,
            content=chunk.content,
            cosine_similarity=round(cos_val, 4),
            score=score,
        )
        for idx, (score, cos_val, chunk, doc) in enumerate(top_items, start=1)
    ]

    return KnowledgeSearchResponse(
        workspace_id=ws.id,
        query=payload.query,
        embedding_provider=emb_provider,
        embedding_model=emb_model,
        results=results,
    )


async def query_knowledge_rag(
    db: Session, user: User, payload: KnowledgeQueryRequest, request: Request
) -> KnowledgeQueryResponse:
    ws, _ = require_workspace_access(
        db, payload.workspace_id, user, min_role=MemberRole.VIEWER
    )
    search_resp = search_knowledge(
        db,
        user,
        KnowledgeSearchRequest(
            workspace_id=payload.workspace_id,
            query=payload.question,
            top_k=payload.top_k,
            document_ids=payload.document_ids,
        ),
    )

    provider = payload.provider or settings.default_llm_provider
    model = payload.model or settings.default_llm_model

    if not search_resp.results:
        return KnowledgeQueryResponse(
            workspace_id=ws.id,
            question=payload.question,
            answer=(
                "No indexed documents were found in this workspace to answer your question. "
                "Upload PDF, DOCX, TXT, or MD files in Knowledge & RAG first."
            ),
            provider=provider,
            model=model,
            embedding_provider=search_resp.embedding_provider,
            embedding_model=search_resp.embedding_model,
            prompt_tokens=0,
            completion_tokens=0,
            latency_ms=0,
            sources=[],
        )

    context_blocks = [
        f"[{src.citation_index}] Source: {src.filename}"
        + (f" (page {src.page_number})" if src.page_number else "")
        + f"\n{src.content}"
        for src in search_resp.results
    ]
    system_prompt = (
        "You are OmniMind AI's enterprise knowledge assistant. "
        "Answer ONLY using the provided document context. "
        "Cite supporting facts inline using bracketed numbers like [1] or [2]. "
        "If the context does not contain the answer, clearly state that it is unavailable."
    )
    user_prompt = (
        "Retrieved Document Context:\n\n"
        + "\n\n---\n\n".join(context_blocks)
        + f"\n\nQuestion: {payload.question}"
    )

    try:
        llm_result = await generate_completion(
            provider,
            model,
            [
                ChatMessage(role="system", content=system_prompt),
                ChatMessage(role="user", content=user_prompt),
            ],
            temperature=payload.temperature,
            max_tokens=1024,
        )
    except LLMProviderError as exc:
        chat_repo.record_usage(
            db,
            organization_id=ws.organization_id,
            workspace_id=ws.id,
            user_id=user.id,
            conversation_id=None,
            provider=provider,
            model=model,
            prompt_tokens=0,
            completion_tokens=0,
            latency_ms=0,
            status="error",
            error_message=str(exc),
        )
        db.commit()
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc

    # Append explicit citation footer when simulator is active so citations remain clearly inspectable
    answer = llm_result.content
    if llm_result.provider == "simulator":
        top = search_resp.results[0]
        citations = ", ".join(
            f"[{s.citation_index}] {s.filename}" + (f" p.{s.page_number}" if s.page_number else "")
            for s in search_resp.results
        )
        answer = (
            f"Based on the retrieved workspace documents ({citations}), the most relevant "
            f"excerpt is from **[{top.citation_index}] {top.filename}** "
            f"(score {top.score:.2f}):\n\n> {top.content[:420]}"
            f"{'…' if len(top.content) > 420 else ''}\n\n"
            f"*Note: Generated using the Local Dev Simulator (`{llm_result.model}`). "
            "Switch to Ollama, Hugging Face, or an OpenAI-compatible provider for full LLM synthesis.*"
        )

    chat_repo.record_usage(
        db,
        organization_id=ws.organization_id,
        workspace_id=ws.id,
        user_id=user.id,
        conversation_id=None,
        provider=llm_result.provider,
        model=llm_result.model,
        prompt_tokens=llm_result.prompt_tokens,
        completion_tokens=llm_result.completion_tokens,
        latency_ms=llm_result.latency_ms,
        status="success",
    )
    record_event(
        db,
        action="knowledge.queried",
        resource_type="workspace",
        resource_id=str(ws.id),
        actor_user_id=user.id,
        organization_id=ws.organization_id,
        workspace_id=ws.id,
        details={"sources_count": len(search_resp.results), "provider": llm_result.provider},
        request=request,
    )
    db.commit()

    # Run Layer 2 lexical grounding & citation ID validation on every RAG answer
    ver = verify_response_grounding(
        answer,
        [{"citation_index": s.citation_index, "content": s.content} for s in search_resp.results],
    )
    verification_payload = {
        "risk_level": ver.risk_level,
        "total_claims": ver.total_claims,
        "supported_claims": ver.supported_claims,
        "unsupported_claims": ver.unsupported_claims,
        "unsupported_ratio": ver.unsupported_ratio,
        "notes": ver.notes,
        "citations": asdict(ver.citation_report),
    }
    try:
        record_experience(
            workspace_id=str(ws.id),
            prompt=payload.question,
            response_text=answer,
            task_type="rag_grounded",
            provider=llm_result.provider,
            model=llm_result.model,
            prompt_version="knowledge-rag-default",
            latency_ms=llm_result.latency_ms,
            tokens_per_sec=compute_tokens_per_sec(llm_result.completion_tokens, llm_result.latency_ms),
            verification_risk=ver.risk_level,
            unsupported_ratio=ver.unsupported_ratio,
            invalid_citations=len(ver.citation_report.invalid_ids),
        )
    except Exception:
        pass

    return KnowledgeQueryResponse(
        workspace_id=ws.id,
        question=payload.question,
        answer=answer,
        provider=llm_result.provider,
        model=llm_result.model,
        embedding_provider=search_resp.embedding_provider,
        embedding_model=search_resp.embedding_model,
        prompt_tokens=llm_result.prompt_tokens,
        completion_tokens=llm_result.completion_tokens,
        latency_ms=llm_result.latency_ms,
        sources=search_resp.results,
        verification=verification_payload,
    )
