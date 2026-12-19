from uuid import uuid4

from fastapi.testclient import TestClient
import pytest
from sqlalchemy import delete

from app.db.session import SessionLocal
from app.modules.audit.models import AuditLog
from app.modules.auth.models import User
from app.modules.organizations.models import Organization


@pytest.fixture
def eval_cleanup():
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


def test_evaluations_monitoring_and_security_headers(client: TestClient, eval_cleanup):
    emails, org_ids = eval_cleanup
    email = f"eval-{uuid4().hex[:8]}@omnimind.dev"
    emails.append(email)
    reg = client.post(
        "/api/v1/auth/register",
        json={"email": email, "full_name": "LLMOps User", "password": "StrongPass123"},
    )
    assert reg.headers.get("x-content-type-options") == "nosniff"
    assert reg.headers.get("x-frame-options") == "DENY"

    headers = {"Authorization": f"Bearer {reg.json()['access_token']}"}
    org_id = client.post("/api/v1/organizations", json={"name": "Ops Org"}, headers=headers).json()["id"]
    org_ids.append(org_id)
    ws_id = client.post(
        "/api/v1/workspaces",
        json={"organization_id": org_id, "name": "Ops WS"},
        headers=headers,
    ).json()["id"]

    ev = client.post(
        "/api/v1/evaluations",
        json={
            "workspace_id": ws_id,
            "name": "Smoke Eval",
            "eval_type": "rag",
            "provider": "simulator",
            "model": "omnimind-sim-v1",
            "test_cases": [{"question": "What is OmniMind?", "expected_answer": "Enterprise AI"}],
        },
        headers=headers,
    )
    assert ev.status_code == 201, ev.text
    eval_id = ev.json()["id"]

    mon = client.get(f"/api/v1/monitoring/usage?workspace_id={ws_id}", headers=headers)
    assert mon.status_code == 200
    assert mon.json()["resource_counts"]["evaluations"] == 1

    health = client.get("/api/v1/monitoring/health", headers=headers)
    assert health.status_code == 200
    assert health.json()["status"] == "healthy"

    assert client.delete(f"/api/v1/evaluations/{eval_id}", headers=headers).status_code == 204
