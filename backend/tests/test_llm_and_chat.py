import json
from uuid import uuid4

from fastapi.testclient import TestClient
import pytest
from sqlalchemy import delete

from app.db.session import SessionLocal
from app.modules.audit.models import AuditLog
from app.modules.auth.models import User
from app.modules.organizations.models import Organization


def _setup_user_and_workspace(client: TestClient, prefix: str):
    email = f"{prefix}-{uuid4().hex[:8]}@omnimind.dev"
    reg = client.post(
        "/api/v1/auth/register",
        json={"email": email, "full_name": f"Chat {prefix}", "password": "StrongPass123"},
    )
    assert reg.status_code == 201, reg.text
    headers = {"Authorization": f"Bearer {reg.json()['access_token']}"}
    org = client.post(
        "/api/v1/organizations",
        json={"name": f"Org {prefix}"},
        headers=headers,
    )
    assert org.status_code == 201, org.text
    org_id = org.json()["id"]
    ws = client.post(
        "/api/v1/workspaces",
        json={"organization_id": org_id, "name": "Chat Workspace"},
        headers=headers,
    )
    assert ws.status_code == 201, ws.text
    return email, org_id, ws.json()["id"], headers


@pytest.fixture
def chat_cleanup():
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


def test_list_providers_and_models(client: TestClient, chat_cleanup):
    emails, org_ids = chat_cleanup
    email, org_id, _, headers = _setup_user_and_workspace(client, "models")
    emails.append(email)
    org_ids.append(org_id)

    providers_resp = client.get("/api/v1/models/providers", headers=headers)
    assert providers_resp.status_code == 200
    providers = {p["id"]: p for p in providers_resp.json()}
    assert {"ollama", "huggingface", "openai_compatible", "simulator"}.issubset(
        providers.keys()
    )
    assert providers["simulator"]["available"] is True
    assert providers["simulator"]["is_simulator"] is True

    models_resp = client.get("/api/v1/models", headers=headers)
    assert models_resp.status_code == 200
    assert any(m["id"] == "omnimind-sim-v1" for m in models_resp.json())


def test_chat_crud_streaming_usage_and_isolation(client: TestClient, chat_cleanup):
    emails, org_ids = chat_cleanup
    email_a, org_a, ws_a, headers_a = _setup_user_and_workspace(client, "chata")
    email_b, org_b, _, headers_b = _setup_user_and_workspace(client, "chatb")
    emails.extend([email_a, email_b])
    org_ids.extend([org_a, org_b])

    # Create conversation in Workspace A
    create_resp = client.post(
        "/api/v1/chat/conversations",
        json={
            "workspace_id": ws_a,
            "provider": "simulator",
            "model": "omnimind-sim-v1",
            "system_prompt": "You are a concise enterprise assistant.",
        },
        headers=headers_a,
    )
    assert create_resp.status_code == 201
    conv_id = create_resp.json()["id"]

    # Outsider B cannot access A's conversation or usage
    assert client.get(f"/api/v1/chat/conversations/{conv_id}", headers=headers_b).status_code == 403
    assert (
        client.get(f"/api/v1/chat/usage?workspace_id={ws_a}", headers=headers_b).status_code == 403
    )

    # Non-streaming message completion
    msg_resp = client.post(
        f"/api/v1/chat/conversations/{conv_id}/messages",
        json={"content": "Explain modular monolith architecture briefly."},
        headers=headers_a,
    )
    assert msg_resp.status_code == 200, msg_resp.text
    msg_data = msg_resp.json()
    assert msg_data["user_message"]["role"] == "user"
    assert msg_data["assistant_message"]["role"] == "assistant"
    assert "Local Simulator" in msg_data["assistant_message"]["content"]

    # SSE streaming message completion
    with client.stream(
        "POST",
        f"/api/v1/chat/conversations/{conv_id}/stream",
        json={"content": "Now summarize streaming SSE."},
        headers=headers_a,
    ) as stream_resp:
        assert stream_resp.status_code == 200
        assert "text/event-stream" in stream_resp.headers["content-type"]
        events: list[tuple[str, dict]] = []
        current_event = None
        for line in stream_resp.iter_lines():
            if line.startswith("event: "):
                current_event = line[7:].strip()
            elif line.startswith("data: ") and current_event:
                events.append((current_event, json.loads(line[6:])))
                current_event = None

    event_names = [e[0] for e in events]
    assert event_names[0] == "meta"
    assert "delta" in event_names
    assert event_names[-1] == "done"

    # Unconfigured provider fails gracefully (503) and logs error usage
    err_resp = client.post(
        f"/api/v1/chat/conversations/{conv_id}/messages",
        json={"content": "Try HF", "provider": "huggingface", "model": "Qwen/Qwen2.5-7B-Instruct"},
        headers=headers_a,
    )
    assert err_resp.status_code == 503

    # Verify history persisted (3 user + 2 assistant + 1 error assistant = 6 messages)
    detail = client.get(f"/api/v1/chat/conversations/{conv_id}", headers=headers_a)
    assert detail.status_code == 200
    assert detail.json()["title"] != "New Conversation"
    assert len(detail.json()["messages"]) == 6

    # Verify workspace usage summary
    usage = client.get(f"/api/v1/chat/usage?workspace_id={ws_a}", headers=headers_a)
    assert usage.status_code == 200
    summary = usage.json()
    assert summary["total_requests"] == 3
    assert summary["successful_requests"] == 2
    assert summary["error_requests"] == 1
    assert summary["total_tokens"] > 0

    # Delete conversation
    assert (
        client.delete(f"/api/v1/chat/conversations/{conv_id}", headers=headers_a).status_code
        == 204
    )
    assert client.get(f"/api/v1/chat/conversations/{conv_id}", headers=headers_a).status_code == 404
