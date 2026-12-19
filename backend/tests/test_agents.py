from uuid import uuid4

from fastapi.testclient import TestClient
import pytest
from sqlalchemy import delete

from app.db.session import SessionLocal
from app.modules.agents.tools import safe_calculate
from app.modules.audit.models import AuditLog
from app.modules.auth.models import User
from app.modules.organizations.models import Organization


def _setup_tenant(client: TestClient, prefix: str):
    email = f"{prefix}-{uuid4().hex[:8]}@omnimind.dev"
    reg = client.post(
        "/api/v1/auth/register",
        json={"email": email, "full_name": f"Agent {prefix}", "password": "StrongPass123"},
    )
    assert reg.status_code == 201
    headers = {"Authorization": f"Bearer {reg.json()['access_token']}"}
    org = client.post("/api/v1/organizations", json={"name": f"Org {prefix}"}, headers=headers)
    org_id = org.json()["id"]
    ws = client.post(
        "/api/v1/workspaces",
        json={"organization_id": org_id, "name": "Agents WS"},
        headers=headers,
    )
    return email, org_id, ws.json()["id"], headers


@pytest.fixture
def agent_cleanup():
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


def test_safe_calculate_blocks_arbitrary_code():
    assert safe_calculate("125 * 4 + 50") == "550"
    with pytest.raises(ValueError):
        safe_calculate("__import__('os').system('echo pwned')")


def test_agent_lifecycle_approval_gate_and_isolation(client: TestClient, agent_cleanup):
    emails, org_ids = agent_cleanup
    email_a, org_a, ws_a, headers_a = _setup_tenant(client, "agenta")
    email_b, org_b, _, headers_b = _setup_tenant(client, "agentb")
    emails.extend([email_a, email_b])
    org_ids.extend([org_a, org_b])

    # Tool registry lists safe allowlisted tools
    tools_resp = client.get("/api/v1/agents/tools", headers=headers_a)
    assert tools_resp.status_code == 200
    tool_ids = {t["id"] for t in tools_resp.json()}
    assert {"list_documents", "search_knowledge", "calculate", "summarize_context", "draft_report"}.issubset(tool_ids)

    # Disallowed tool rejected
    bad_agent = client.post(
        "/api/v1/agents",
        json={
            "workspace_id": ws_a,
            "name": "Unsafe Agent",
            "allowed_tools": ["shell_exec"],
        },
        headers=headers_a,
    )
    assert bad_agent.status_code == 400

    # Create valid Research + Report Agent with human approval gate enabled
    created = client.post(
        "/api/v1/agents",
        json={
            "workspace_id": ws_a,
            "name": "Executive Report Agent",
            "role_type": "report",
            "system_instructions": "Compile concise executive findings.",
            "provider": "simulator",
            "model": "omnimind-sim-v1",
            "allowed_tools": ["calculate", "summarize_context", "draft_report"],
            "max_steps": 6,
            "require_approval": True,
        },
        headers=headers_a,
    )
    assert created.status_code == 201, created.text
    agent_id = created.json()["id"]

    # Outsider B cannot read/run A's agent
    assert client.get(f"/api/v1/agents/{agent_id}", headers=headers_b).status_code == 403

    # Non-sensitive task completes immediately using safe AST calculator
    calc_run = client.post(
        f"/api/v1/agents/{agent_id}/runs",
        json={"task_input": "Compute 250 * 4 + 100 and summarize"},
        headers=headers_a,
    )
    assert calc_run.status_code == 201, calc_run.text
    assert calc_run.json()["status"] == "completed"
    assert "1100" in (calc_run.json()["final_output"] or "")

    # Sensitive task triggers human approval gate
    report_run = client.post(
        f"/api/v1/agents/{agent_id}/runs",
        json={"task_input": "Draft an executive report for Q4 revenue 500 + 250"},
        headers=headers_a,
    )
    assert report_run.status_code == 201, report_run.text
    run_id = report_run.json()["id"]
    assert report_run.json()["status"] == "awaiting_approval"
    assert report_run.json()["pending_action"]["tool_id"] == "draft_report"

    # Outsider B cannot approve A's paused run
    assert (
        client.post(
            f"/api/v1/agents/runs/{run_id}/approve",
            json={"approved": True},
            headers=headers_b,
        ).status_code
        == 403
    )

    # Authorized user approves and run finishes completed
    approved = client.post(
        f"/api/v1/agents/runs/{run_id}/approve",
        json={"approved": True, "note": "Looks good to draft"},
        headers=headers_a,
    )
    assert approved.status_code == 200, approved.text
    assert approved.json()["status"] == "completed"
    assert "Executive Report Draft" in (approved.json()["final_output"] or "")

    # Clean delete
    assert client.delete(f"/api/v1/agents/{agent_id}", headers=headers_a).status_code == 204
