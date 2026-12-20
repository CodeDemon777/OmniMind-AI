"""Integration tests for /api/v1/engine/* auth, RBAC, and end-to-end contracts."""

from __future__ import annotations

from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete

from app.core.engine_store import get_engine_conn
from app.db.session import SessionLocal
from app.modules.audit.models import AuditLog
from app.modules.auth.models import User
from app.modules.organizations.models import Organization


@pytest.fixture
def engine_api_cleanup(monkeypatch, tmp_path):
    temp_db = tmp_path / "engine_api_test.db"
    monkeypatch.setenv("OMNIMIND_ENGINE_DB_PATH", str(temp_db))

    emails: list[str] = []
    org_ids: list[str] = []
    yield emails, org_ids, temp_db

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


def test_engine_api_requires_auth_and_enforces_rbac(client: TestClient, engine_api_cleanup):
    emails, org_ids, temp_db = engine_api_cleanup
    assert client.get("/api/v1/engine/optimization/overview").status_code == 401
    assert client.get("/api/v1/engine/rsi/overview").status_code == 401

    admin_email = f"eng-admin-{uuid4().hex[:8]}@omnimind.dev"
    viewer_email = f"eng-viewer-{uuid4().hex[:8]}@omnimind.dev"
    emails.extend([admin_email, viewer_email])

    admin_tok = client.post(
        "/api/v1/auth/register",
        json={"email": admin_email, "full_name": "Engine Admin", "password": "StrongPass123"},
    ).json()["access_token"]
    viewer_tok = client.post(
        "/api/v1/auth/register",
        json={"email": viewer_email, "full_name": "Engine Viewer", "password": "StrongPass123"},
    ).json()["access_token"]

    admin_h = {"Authorization": f"Bearer {admin_tok}"}
    viewer_h = {"Authorization": f"Bearer {viewer_tok}"}

    org_id = client.post("/api/v1/organizations", json={"name": "Engine Org"}, headers=admin_h).json()["id"]
    org_ids.append(org_id)
    ws_id = client.post(
        "/api/v1/workspaces",
        json={"organization_id": org_id, "name": "Engine WS"},
        headers=admin_h,
    ).json()["id"]

    # Invite viewer as read-only role at org + workspace level
    client.post(
        f"/api/v1/organizations/{org_id}/members",
        json={"email": viewer_email, "role": "viewer"},
        headers=admin_h,
    )
    ws_add = client.post(
        f"/api/v1/workspaces/{ws_id}/members",
        json={"email": viewer_email, "role": "viewer"},
        headers=admin_h,
    )
    assert ws_add.status_code == 201, ws_add.text

    # Viewer can read optimization & run harness, but cannot mutate cache/RSI/benchmarks
    assert client.get(f"/api/v1/engine/optimization/overview?workspace_id={ws_id}", headers=viewer_h).status_code == 200
    assert client.delete(f"/api/v1/engine/optimization/cache?workspace_id={ws_id}", headers=viewer_h).status_code == 403
    assert client.post(
        "/api/v1/engine/rsi/prompts/evolve",
        json={"workspace_id": ws_id, "task_type": "factual_qa"},
        headers=viewer_h,
    ).status_code == 403
    assert client.post(
        "/api/v1/engine/rsi/benchmarks/run",
        json={"workspace_id": ws_id, "suite_name": "factual", "configuration": "harness", "provider": "simulator"},
        headers=viewer_h,
    ).status_code == 403

    # Admin full lifecycle via API (using isolated temp SQLite via OMNIMIND_ENGINE_DB_PATH)
    run1 = client.post(
        "/api/v1/engine/harness/run",
        json={
            "workspace_id": ws_id,
            "prompt": "Summarize OmniMind architecture cleanly.",
            "provider": "simulator",
            "model": "omnimind-sim-v1",
            "enable_cove": True,
        },
        headers=admin_h,
    )
    assert run1.status_code == 200, run1.text
    r1 = run1.json()
    assert r1["allowed"] is True and r1["cache_hit"] is False
    exp_id = r1["experience_id"]

    # Feedback endpoint
    fb = client.post(
        f"/api/v1/engine/rsi/experiences/{exp_id}/feedback",
        json={"score": 5},
        headers=admin_h,
    )
    assert fb.status_code == 200 and fb.json()["score"] == 5

    # Repeat -> semantic cache HIT
    run2 = client.post(
        "/api/v1/engine/harness/run",
        json={
            "workspace_id": ws_id,
            "prompt": "Summarize OmniMind architecture cleanly.",
            "provider": "simulator",
            "model": "omnimind-sim-v1",
        },
        headers=admin_h,
    )
    assert run2.status_code == 200 and run2.json()["cache_hit"] is True

    # Purge cache
    purged = client.delete(f"/api/v1/engine/optimization/cache?workspace_id={ws_id}", headers=admin_h)
    assert purged.status_code == 200 and purged.json()["cleared"] >= 1

    # Evolve -> Promote -> Rollback
    ev = client.post(
        "/api/v1/engine/rsi/prompts/evolve",
        json={"workspace_id": ws_id, "task_type": "summarization"},
        headers=admin_h,
    )
    assert ev.status_code == 200
    cand_id = ev.json()["candidate"]["version_id"]
    assert client.post(f"/api/v1/engine/rsi/prompts/{cand_id}/promote?workspace_id={ws_id}", headers=admin_h).status_code == 200
    rb = client.post(f"/api/v1/engine/rsi/prompts/summarization/rollback?workspace_id={ws_id}", headers=admin_h)
    assert rb.status_code == 200 and rb.json()["version_id"] == "summarization-v1-base"

    # Benchmark endpoint
    bm = client.post(
        "/api/v1/engine/rsi/benchmarks/run",
        json={
            "workspace_id": ws_id,
            "suite_name": "factual",
            "configuration": "harness_verified",
            "provider": "simulator",
            "model": "omnimind-sim-v1",
            "max_questions": 2,
        },
        headers=admin_h,
    )
    assert bm.status_code == 200 and bm.json()["total_questions"] == 2
    assert get_engine_conn(temp_db) is not None
