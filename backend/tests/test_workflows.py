from uuid import uuid4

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
        json={"email": email, "full_name": f"WF {prefix}", "password": "StrongPass123"},
    )
    assert reg.status_code == 201
    headers = {"Authorization": f"Bearer {reg.json()['access_token']}"}
    org = client.post("/api/v1/organizations", json={"name": f"Org {prefix}"}, headers=headers)
    org_id = org.json()["id"]
    ws = client.post(
        "/api/v1/workspaces",
        json={"organization_id": org_id, "name": "WF WS"},
        headers=headers,
    )
    return email, org_id, ws.json()["id"], headers


@pytest.fixture
def wf_cleanup():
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


def test_workflow_template_approval_queue_and_isolation(client: TestClient, wf_cleanup):
    emails, org_ids = wf_cleanup
    email_a, org_a, ws_a, headers_a = _setup_tenant(client, "wfa")
    email_b, org_b, _, headers_b = _setup_tenant(client, "wfb")
    emails.extend([email_a, email_b])
    org_ids.extend([org_a, org_b])

    # Templates listed
    tpls = client.get("/api/v1/workflows/templates", headers=headers_a)
    assert tpls.status_code == 200
    assert any(t["id"] == "enterprise_report_pipeline" for t in tpls.json())

    # Instantiate Enterprise Report Pipeline
    wf = client.post(
        "/api/v1/workflows/from-template",
        json={"workspace_id": ws_a, "template_id": "enterprise_report_pipeline"},
        headers=headers_a,
    )
    assert wf.status_code == 201, wf.text
    wf_id = wf.json()["id"]
    assert len(wf.json()["nodes"]) == 7

    # Cross-tenant outsider B blocked
    assert client.get(f"/api/v1/workflows/{wf_id}", headers=headers_b).status_code == 403

    # Run pauses at human approval gate
    run = client.post(
        f"/api/v1/workflows/{wf_id}/runs",
        json={"topic": "Q4 Refund Policy Audit"},
        headers=headers_a,
    )
    assert run.status_code == 201, run.text
    run_id = run.json()["id"]
    assert run.json()["status"] == "awaiting_approval"

    # Approval queue contains pending request
    approvals = client.get(f"/api/v1/workflows/approvals?workspace_id={ws_a}", headers=headers_a)
    assert approvals.status_code == 200
    assert len(approvals.json()) == 1
    approval_id = approvals.json()[0]["id"]
    assert approvals.json()[0]["status"] == "pending"

    # Outsider B blocked from approving
    assert (
        client.post(
            f"/api/v1/workflows/approvals/{approval_id}/decide",
            json={"approved": True},
            headers=headers_b,
        ).status_code
        == 403
    )

    # Approve and verify workflow resumes through report_export -> end
    decided = client.post(
        f"/api/v1/workflows/approvals/{approval_id}/decide",
        json={"approved": True, "note": "Approved for export"},
        headers=headers_a,
    )
    assert decided.status_code == 200
    assert decided.json()["status"] == "approved"

    final_run = client.get(f"/api/v1/workflows/runs/{run_id}", headers=headers_a)
    assert final_run.status_code == 200
    assert final_run.json()["status"] == "completed"
    assert "Executive Workflow Report" in (final_run.json()["final_output"] or "")

    assert client.delete(f"/api/v1/workflows/{wf_id}", headers=headers_a).status_code == 204
