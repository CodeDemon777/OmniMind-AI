from uuid import uuid4

from fastapi.testclient import TestClient
import pytest
from sqlalchemy import delete

from app.db.session import SessionLocal
from app.modules.audit.models import AuditLog
from app.modules.auth.models import User
from app.modules.organizations.models import Organization


@pytest.fixture
def train_cleanup():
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


def test_training_jobs_and_model_registry(client: TestClient, train_cleanup):
    emails, org_ids = train_cleanup
    email = f"ml-{uuid4().hex[:8]}@omnimind.dev"
    emails.append(email)
    reg = client.post(
        "/api/v1/auth/register",
        json={"email": email, "full_name": "ML Engineer", "password": "StrongPass123"},
    )
    headers = {"Authorization": f"Bearer {reg.json()['access_token']}"}
    org_id = client.post("/api/v1/organizations", json={"name": "ML Org"}, headers=headers).json()["id"]
    org_ids.append(org_id)
    ws_id = client.post(
        "/api/v1/workspaces",
        json={"organization_id": org_id, "name": "Model Lab WS"},
        headers=headers,
    ).json()["id"]

    nbs = client.get("/api/v1/training/notebooks", headers=headers)
    assert nbs.status_code == 200
    assert len(nbs.json()) == 3

    job = client.post(
        "/api/v1/training/jobs",
        json={
            "workspace_id": ws_id,
            "name": "DistilBERT SST-2 Run 1",
            "task_type": "classification",
            "base_model": "distilbert-base-uncased",
            "dataset_name": "glue/sst2",
            "environment": "colab",
            "hyperparameters": {"lr": 2e-5, "epochs": 2},
        },
        headers=headers,
    )
    assert job.status_code == 201
    job_id = job.json()["id"]

    updated = client.patch(
        f"/api/v1/training/jobs/{job_id}",
        json={"status": "completed", "metrics_json": {"note": "awaiting notebook run"}},
        headers=headers,
    )
    assert updated.status_code == 200
    assert updated.json()["status"] == "completed"

    model = client.post(
        "/api/v1/training/models",
        json={
            "workspace_id": ws_id,
            "training_job_id": job_id,
            "name": "omnimind-sentiment",
            "version": "1.0.0",
            "base_model": "distilbert-base-uncased",
            "task_type": "classification",
            "license_name": "Apache-2.0",
        },
        headers=headers,
    )
    assert model.status_code == 201
    model_id = model.json()["id"]

    assert len(client.get(f"/api/v1/training/models?workspace_id={ws_id}", headers=headers).json()) == 1
    assert client.delete(f"/api/v1/training/models/{model_id}", headers=headers).status_code == 204
    assert client.delete(f"/api/v1/training/jobs/{job_id}", headers=headers).status_code == 204
