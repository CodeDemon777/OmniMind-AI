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
        json={"email": email, "full_name": f"Prompt {prefix}", "password": "StrongPass123"},
    )
    assert reg.status_code == 201
    headers = {"Authorization": f"Bearer {reg.json()['access_token']}"}
    org = client.post("/api/v1/organizations", json={"name": f"Org {prefix}"}, headers=headers)
    org_id = org.json()["id"]
    ws = client.post(
        "/api/v1/workspaces",
        json={"organization_id": org_id, "name": "Prompts WS"},
        headers=headers,
    )
    return email, org_id, ws.json()["id"], headers


@pytest.fixture
def prompt_cleanup():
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


def test_prompt_templates_versions_compare_score_and_isolation(
    client: TestClient, prompt_cleanup
):
    emails, org_ids = prompt_cleanup
    email_a, org_a, ws_a, headers_a = _setup_tenant(client, "prompta")
    email_b, org_b, _, headers_b = _setup_tenant(client, "promptb")
    emails.extend([email_a, email_b])
    org_ids.extend([org_a, org_b])

    # Create template with v1
    created = client.post(
        "/api/v1/prompts",
        json={
            "workspace_id": ws_a,
            "name": "Enterprise Document Assistant",
            "category": "rag",
            "system_prompt": "You are an enterprise knowledge assistant. Cite sources.",
            "user_template": "Question: {{question}}\n\nContext: {{retrieved_context}}",
            "provider": "simulator",
            "model": "omnimind-sim-v1",
            "temperature": 0.2,
        },
        headers=headers_a,
    )
    assert created.status_code == 201, created.text
    tpl = created.json()
    tpl_id = tpl["id"]
    v1_id = tpl["versions"][0]["id"]
    assert tpl["versions"][0]["variables"] == ["question", "retrieved_context"]

    # Cross-tenant outsider B blocked
    assert client.get(f"/api/v1/prompts/{tpl_id}", headers=headers_b).status_code == 403

    # Publish immutable v2
    v2 = client.post(
        f"/api/v1/prompts/{tpl_id}/versions",
        json={
            "system_prompt": "Answer strictly in bullet points and cite [1].",
            "user_template": "Answer: {{question}}\nSources:\n{{retrieved_context}}",
            "provider": "simulator",
            "model": "omnimind-sim-v1",
            "temperature": 0.1,
            "changelog": "Stricter bullet citation format",
        },
        headers=headers_a,
    )
    assert v2.status_code == 201
    v2_id = v2.json()["id"]
    assert v2.json()["version_number"] == 2

    # Test playground run on v1
    test_run = client.post(
        f"/api/v1/prompts/{tpl_id}/test",
        json={
            "version_id": v1_id,
            "variables": {
                "question": "What is the refund window?",
                "retrieved_context": "Refunds are allowed within 30 days.",
            },
        },
        headers=headers_a,
    )
    assert test_run.status_code == 200
    run_id = test_run.json()["id"]
    assert "What is the refund window?" in test_run.json()["rendered_prompt"]
    assert test_run.json()["status"] == "success"

    # Score test run
    scored = client.patch(
        f"/api/v1/prompts/runs/{run_id}/score",
        json={"eval_score": 4.5, "eval_notes": "Clear and well-grounded"},
        headers=headers_a,
    )
    assert scored.status_code == 200
    assert scored.json()["eval_score"] == 4.5

    # Compare v1 vs v2 side-by-side
    cmp = client.post(
        f"/api/v1/prompts/{tpl_id}/compare",
        json={
            "version_a_id": v1_id,
            "version_b_id": v2_id,
            "variables": {
                "question": "Summarize SLA",
                "retrieved_context": "99.9% uptime guarantee.",
            },
        },
        headers=headers_a,
    )
    assert cmp.status_code == 200
    assert cmp.json()["run_a"]["version_id"] == v1_id
    assert cmp.json()["run_b"]["version_id"] == v2_id

    # Delete template cleanly
    assert client.delete(f"/api/v1/prompts/{tpl_id}", headers=headers_a).status_code == 204
