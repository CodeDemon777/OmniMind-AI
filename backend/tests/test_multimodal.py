import struct
from uuid import uuid4

from fastapi.testclient import TestClient
import pytest
from sqlalchemy import delete

from app.db.session import SessionLocal
from app.modules.audit.models import AuditLog
from app.modules.auth.models import User
from app.modules.organizations.models import Organization


def _minimal_png(width: int = 32, height: int = 16) -> bytes:
    ihdr_data = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    return b"\x89PNG\r\n\x1a\n" + struct.pack(">I", 13) + b"IHDR" + ihdr_data + b"\x00\x00\x00\x00"


@pytest.fixture
def mm_cleanup():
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


def test_multimodal_capabilities_image_and_graceful_fallbacks(client: TestClient, mm_cleanup):
    emails, org_ids = mm_cleanup
    email = f"mm-{uuid4().hex[:8]}@omnimind.dev"
    emails.append(email)
    reg = client.post(
        "/api/v1/auth/register",
        json={"email": email, "full_name": "MM Tester", "password": "StrongPass123"},
    )
    headers = {"Authorization": f"Bearer {reg.json()['access_token']}"}
    org_id = client.post("/api/v1/organizations", json={"name": "MM Org"}, headers=headers).json()["id"]
    org_ids.append(org_id)
    ws_id = client.post(
        "/api/v1/workspaces",
        json={"organization_id": org_id, "name": "MM WS"},
        headers=headers,
    ).json()["id"]

    caps = client.get("/api/v1/multimodal/capabilities", headers=headers)
    assert caps.status_code == 200
    assert any(c["id"] == "image_inspector" and c["available"] for c in caps.json())

    # Inspect PNG dimensions cleanly without external binaries
    img_resp = client.post(
        "/api/v1/multimodal/image/inspect",
        data={"workspace_id": ws_id, "run_ocr": "true"},
        files={"file": ("sample.png", _minimal_png(64, 48), "image/png")},
        headers=headers,
    )
    assert img_resp.status_code == 201, img_resp.text
    meta = img_resp.json()["result_json"]
    assert meta["format"] == "PNG"
    assert meta["width"] == 64
    assert meta["height"] == 48

    # Audio STT & TTS degrade gracefully when optional engines are absent
    stt = client.post(
        "/api/v1/multimodal/audio/transcribe",
        data={"workspace_id": ws_id},
        files={"file": ("clip.wav", b"RIFF0000WAVE", "audio/wav")},
        headers=headers,
    )
    assert stt.status_code == 201
    assert stt.json()["status"] in ("engine_unavailable", "completed")

    tts = client.post(
        "/api/v1/multimodal/tts",
        json={"workspace_id": ws_id, "text": "Hello OmniMind"},
        headers=headers,
    )
    assert tts.status_code == 201
    assert tts.json()["status"] in ("engine_unavailable", "completed")

    jobs = client.get(f"/api/v1/multimodal/jobs?workspace_id={ws_id}", headers=headers)
    assert jobs.status_code == 200
    assert len(jobs.json()) == 3
