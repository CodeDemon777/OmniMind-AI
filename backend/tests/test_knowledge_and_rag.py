import io
from uuid import uuid4

import docx
from fastapi.testclient import TestClient
import pytest
from sqlalchemy import delete

from app.db.session import SessionLocal
from app.modules.audit.models import AuditLog
from app.modules.auth.models import User
from app.modules.organizations.models import Organization


def _setup_tenant(client: TestClient, prefix: str):
    email = f"{prefix}-{uuid4().hex[:8]}@omnimind.dev"
    reg = client.post(
        "/api/v1/auth/register",
        json={"email": email, "full_name": f"RAG {prefix}", "password": "StrongPass123"},
    )
    assert reg.status_code == 201, reg.text
    headers = {"Authorization": f"Bearer {reg.json()['access_token']}"}
    org = client.post("/api/v1/organizations", json={"name": f"RAG Org {prefix}"}, headers=headers)
    assert org.status_code == 201
    org_id = org.json()["id"]
    ws = client.post(
        "/api/v1/workspaces",
        json={"organization_id": org_id, "name": "KB Workspace"},
        headers=headers,
    )
    assert ws.status_code == 201
    return email, org_id, ws.json()["id"], headers


def _make_docx_bytes(text: str) -> bytes:
    buf = io.BytesIO()
    d = docx.Document()
    d.add_paragraph(text)
    d.save(buf)
    buf.seek(0)
    return buf.read()


@pytest.fixture
def rag_cleanup():
    emails: list[str] = []
    org_ids: list[str] = []
    yield emails, org_ids
    with SessionLocal() as db:
        if org_ids:
            db.execute(delete(AuditLog).where(AuditLog.organization_id.in_(org_ids)))
            db.execute(delete(Organization).where(Organization.id.in_(org_ids)))
        if emails:
            users = db.query(User).filter(User.email.in_(emails)).all()
            user_ids = [u.id for u in users]
            if user_ids:
                db.execute(delete(AuditLog).where(AuditLog.actor_user_id.in_(user_ids)))
            db.execute(delete(User).where(User.email.in_(emails)))
        db.commit()


def test_document_upload_search_rag_and_isolation(client: TestClient, rag_cleanup):
    emails, org_ids = rag_cleanup
    email_a, org_a, ws_a, headers_a = _setup_tenant(client, "raga")
    email_b, org_b, ws_b, headers_b = _setup_tenant(client, "ragb")
    emails.extend([email_a, email_b])
    org_ids.extend([org_a, org_b])

    # Unsupported extension rejected
    bad_upload = client.post(
        "/api/v1/documents",
        data={"workspace_id": ws_a},
        files={"file": ("malware.exe", b"MZ...", "application/octet-stream")},
        headers=headers_a,
    )
    assert bad_upload.status_code == 400

    # Upload markdown policy doc into Workspace A
    md_content = (
        "# Enterprise Refund Policy\n\n"
        "Customers may request a full refund within 30 days of purchase. "
        "Annual enterprise contracts require approval from the Finance Director "
        "and refunds are processed back to the original payment method within 7 business days."
    ).encode("utf-8")
    up_md = client.post(
        "/api/v1/documents",
        data={"workspace_id": ws_a, "title": "Refund Policy"},
        files={"file": ("refund_policy.md", md_content, "text/markdown")},
        headers=headers_a,
    )
    assert up_md.status_code == 201, up_md.text
    doc_md = up_md.json()
    assert doc_md["status"] == "indexed"
    assert doc_md["chunk_count"] >= 1

    # Upload DOCX doc into Workspace A
    docx_bytes = _make_docx_bytes(
        "OmniMind Security Standard requires Argon2id password hashing, "
        "short-lived JWT access tokens, and PostgreSQL tenant isolation."
    )
    up_docx = client.post(
        "/api/v1/documents",
        data={"workspace_id": ws_a, "title": "Security Standard"},
        files={
            "file": (
                "security.docx",
                docx_bytes,
                "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            )
        },
        headers=headers_a,
    )
    assert up_docx.status_code == 201, up_docx.text

    # Document detail returns ingestion jobs & chunk preview
    detail = client.get(f"/api/v1/documents/{doc_md['id']}", headers=headers_a)
    assert detail.status_code == 200
    assert len(detail.json()["ingestion_jobs"]) == 1
    assert detail.json()["ingestion_jobs"][0]["status"] == "completed"
    assert len(detail.json()["chunks_preview"]) >= 1

    # Tenant isolation: B cannot read A's docs or search A's workspace
    assert client.get(f"/api/v1/documents/{doc_md['id']}", headers=headers_b).status_code == 403
    assert (
        client.post(
            "/api/v1/knowledge/search",
            json={"workspace_id": ws_a, "query": "refund"},
            headers=headers_b,
        ).status_code
        == 403
    )
    # Searching B's own empty workspace never leaks A's chunks
    b_search = client.post(
        "/api/v1/knowledge/search",
        json={"workspace_id": ws_b, "query": "refund within 30 days"},
        headers=headers_b,
    )
    assert b_search.status_code == 200
    assert b_search.json()["results"] == []

    # Semantic search in A ranks Refund Policy #1
    search = client.post(
        "/api/v1/knowledge/search",
        json={"workspace_id": ws_a, "query": "How many days for a full refund?"},
        headers=headers_a,
    )
    assert search.status_code == 200
    hits = search.json()["results"]
    assert len(hits) >= 1
    assert hits[0]["filename"] == "refund_policy.md"

    # Full RAG query returns cited answer and sources
    rag = client.post(
        "/api/v1/knowledge/query",
        json={
            "workspace_id": ws_a,
            "question": "How long do refunds take to process?",
            "provider": "simulator",
            "model": "omnimind-sim-v1",
        },
        headers=headers_a,
    )
    assert rag.status_code == 200, rag.text
    rag_body = rag.json()
    assert len(rag_body["sources"]) >= 1
    assert "refund_policy.md" in rag_body["answer"]

    # Viewer RBAC check: add B to org A & ws A as viewer -> cannot upload/delete
    assert (
        client.post(
            f"/api/v1/organizations/{org_a}/members",
            json={"email": email_b, "role": "viewer"},
            headers=headers_a,
        ).status_code
        == 201
    )
    assert (
        client.post(
            f"/api/v1/workspaces/{ws_a}/members",
            json={"email": email_b, "role": "viewer"},
            headers=headers_a,
        ).status_code
        == 201
    )
    assert (
        client.post(
            "/api/v1/documents",
            data={"workspace_id": ws_a},
            files={"file": ("blocked.txt", b"no access", "text/plain")},
            headers=headers_b,
        ).status_code
        == 403
    )
    assert client.delete(f"/api/v1/documents/{doc_md['id']}", headers=headers_b).status_code == 403

    # Admin A can delete document cleanly
    assert client.delete(f"/api/v1/documents/{doc_md['id']}", headers=headers_a).status_code == 204
    assert client.delete(f"/api/v1/documents/{up_docx.json()['id']}", headers=headers_a).status_code == 204
