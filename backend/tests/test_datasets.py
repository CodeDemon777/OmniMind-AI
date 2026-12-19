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
        json={"email": email, "full_name": f"DS {prefix}", "password": "StrongPass123"},
    )
    assert reg.status_code == 201
    headers = {"Authorization": f"Bearer {reg.json()['access_token']}"}
    org = client.post("/api/v1/organizations", json={"name": f"Org {prefix}"}, headers=headers)
    org_id = org.json()["id"]
    ws = client.post(
        "/api/v1/workspaces",
        json={"organization_id": org_id, "name": "Data WS"},
        headers=headers,
    )
    return email, org_id, ws.json()["id"], headers


@pytest.fixture
def ds_cleanup():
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


def test_dataset_upload_profile_clean_export_ask_and_isolation(
    client: TestClient, ds_cleanup
):
    emails, org_ids = ds_cleanup
    email_a, org_a, ws_a, headers_a = _setup_tenant(client, "dsa")
    email_b, org_b, _, headers_b = _setup_tenant(client, "dsb")
    emails.extend([email_a, email_b])
    org_ids.extend([org_a, org_b])

    csv_data = (
        "product,region,units,revenue\n"
        "Alpha,North,10,1000\n"
        "Beta,South,20,2000\n"
        "Alpha,North,10,1000\n"
        "Gamma,East,,1500\n"
        "Delta,West,30,3000\n"
    ).encode("utf-8")

    # Upload & auto-profile
    up = client.post(
        "/api/v1/datasets",
        data={"workspace_id": ws_a, "name": "Sales Sample"},
        files={"file": ("sales.csv", csv_data, "text/csv")},
        headers=headers_a,
    )
    assert up.status_code == 201, up.text
    ds = up.json()
    ds_id = ds["id"]
    assert ds["row_count"] == 5
    assert ds["column_count"] == 4
    assert ds["duplicate_row_count"] == 1
    assert len(ds["profile_json"]["correlations"]) >= 2

    # Cross-tenant isolation
    assert client.get(f"/api/v1/datasets/{ds_id}", headers=headers_b).status_code == 403

    # Clean dataset (drop duplicates + impute missing)
    cleaned = client.post(
        f"/api/v1/datasets/{ds_id}/clean",
        json={"drop_duplicates": True, "fill_missing": "mean_mode"},
        headers=headers_a,
    )
    assert cleaned.status_code == 200
    assert cleaned.json()["row_count"] == 4
    assert cleaned.json()["duplicate_row_count"] == 0
    assert cleaned.json()["has_cleaned_version"] is True

    # Export cleaned CSV
    exp = client.get(f"/api/v1/datasets/{ds_id}/export", headers=headers_a)
    assert exp.status_code == 200
    assert "Alpha,North,10,1000" in exp.text

    # AI dataset insights
    ask = client.post(
        f"/api/v1/datasets/{ds_id}/ask",
        json={"question": "Which column has missing values?", "provider": "simulator"},
        headers=headers_a,
    )
    assert ask.status_code == 200
    assert "Sales Sample" in ask.json()["answer"]

    assert client.delete(f"/api/v1/datasets/{ds_id}", headers=headers_a).status_code == 204
