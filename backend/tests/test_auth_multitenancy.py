from uuid import uuid4

from fastapi.testclient import TestClient
import pytest
from sqlalchemy import delete

from app.core.security import verify_password
from app.db.session import SessionLocal
from app.modules.audit.models import AuditLog
from app.modules.auth.models import User
from app.modules.organizations.models import Organization


def _unique_email(prefix: str) -> str:
    return f"{prefix}-{uuid4().hex[:8]}@omnimind.dev"


@pytest.fixture
def cleanup_registry():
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


def _register(client: TestClient, emails: list[str], prefix: str, password: str = "StrongPass123"):
    email = _unique_email(prefix)
    emails.append(email)
    resp = client.post(
        "/api/v1/auth/register",
        json={"email": email, "full_name": f"Test {prefix}", "password": password},
    )
    return email, resp


def test_register_prevents_role_injection_and_hashes_password(client: TestClient, cleanup_registry):
    emails, _ = cleanup_registry
    email = _unique_email("inject")
    emails.append(email)

    # Extra role field must be rejected
    bad_resp = client.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "full_name": "Attacker",
            "password": "Password123",
            "role": "super_admin",
        },
    )
    assert bad_resp.status_code == 422

    # Valid registration succeeds
    _, resp = _register(client, emails, "hashuser", "SecurePass99")
    assert resp.status_code == 201, resp.text
    data = resp.json()
    assert data["user"]["is_super_admin"] is False
    assert "password_hash" not in data["user"]

    # Confirm Argon2id hash stored in DB (never plaintext)
    with SessionLocal() as db:
        user = db.query(User).filter(User.email == data["user"]["email"]).one()
        assert user.password_hash.startswith("$argon2id$")
        assert user.password_hash != "SecurePass99"
        assert verify_password("SecurePass99", user.password_hash) is True


def test_login_refresh_rotation_reuse_detection_and_logout(client: TestClient, cleanup_registry):
    emails, _ = cleanup_registry
    email, reg = _register(client, emails, "session", "MySecret123")
    assert reg.status_code == 201

    # Wrong password rejected
    bad_login = client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": "WrongPassword1"},
    )
    assert bad_login.status_code == 401

    # Valid login issues fresh tokens
    login = client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": "MySecret123"},
    )
    assert login.status_code == 200
    body = login.json()
    old_refresh = body["refresh_token"]

    # Rotate refresh token
    ref = client.post("/api/v1/auth/refresh", json={"refresh_token": old_refresh})
    assert ref.status_code == 200
    new_refresh = ref.json()["refresh_token"]
    new_access = ref.json()["access_token"]
    assert new_refresh != old_refresh

    # Reusing the old refresh token fails and revokes the family
    reused = client.post("/api/v1/auth/refresh", json={"refresh_token": old_refresh})
    assert reused.status_code == 401

    # New refresh token should now also be revoked because reuse triggered family revocation
    revoked_new = client.post("/api/v1/auth/refresh", json={"refresh_token": new_refresh})
    assert revoked_new.status_code == 401

    # Logout with valid Bearer token succeeds
    logout = client.post(
        "/api/v1/auth/logout",
        headers={"Authorization": f"Bearer {new_access}"},
    )
    assert logout.status_code == 204


def test_cookie_csrf_enforcement(client: TestClient, cleanup_registry):
    emails, org_ids = cleanup_registry
    _, reg = _register(client, emails, "csrfuser", "CsrfPass123")
    assert reg.status_code == 201
    csrf_token = reg.json()["csrf_token"]

    # Create a separate client that holds only cookies (no Bearer header)
    with TestClient(client.app) as cookie_client:
        cookie_client.cookies.set("omnimind_access", reg.json()["access_token"])
        cookie_client.cookies.set("omnimind_csrf", csrf_token)

        # GET works without CSRF header
        me = cookie_client.get("/api/v1/auth/me")
        assert me.status_code == 200

        # Unsafe POST without CSRF header fails with 403
        blocked = cookie_client.post(
            "/api/v1/organizations",
            json={"name": "CSRF Blocked Org"},
        )
        assert blocked.status_code == 403

        # Unsafe POST with matching X-CSRF-Token succeeds
        allowed = cookie_client.post(
            "/api/v1/organizations",
            json={"name": "CSRF Allowed Org"},
            headers={"X-CSRF-Token": csrf_token},
        )
        assert allowed.status_code == 201
        org_ids.append(allowed.json()["id"])


def test_multitenancy_rbac_api_keys_and_audit_logs(client: TestClient, cleanup_registry):
    emails, org_ids = cleanup_registry
    _, reg_a = _register(client, emails, "admina", "AdminPass123")
    email_b, reg_b = _register(client, emails, "userb", "ViewerPass123")
    headers_a = {"Authorization": f"Bearer {reg_a.json()['access_token']}"}
    headers_b = {"Authorization": f"Bearer {reg_b.json()['access_token']}"}

    # User A creates organization and workspace
    org_resp = client.post(
        "/api/v1/organizations",
        json={"name": "Acme AI Lab", "description": "Primary tenant"},
        headers=headers_a,
    )
    assert org_resp.status_code == 201
    org_id = org_resp.json()["id"]
    org_ids.append(org_id)
    assert org_resp.json()["role"] == "org_admin"

    ws_resp = client.post(
        "/api/v1/workspaces",
        json={"organization_id": org_id, "name": "Research"},
        headers=headers_a,
    )
    assert ws_resp.status_code == 201
    ws_id = ws_resp.json()["id"]

    # User B (not a member) is isolated
    assert client.get(f"/api/v1/organizations/{org_id}", headers=headers_b).status_code == 403
    assert client.get(f"/api/v1/workspaces/{ws_id}", headers=headers_b).status_code == 403
    assert (
        client.get(f"/api/v1/organizations/{org_id}/audit-logs", headers=headers_b).status_code
        == 403
    )

    # Admin A adds User B as viewer
    add_member = client.post(
        f"/api/v1/organizations/{org_id}/members",
        json={"email": email_b, "role": "viewer"},
        headers=headers_a,
    )
    assert add_member.status_code == 201

    # Viewer B can read org but cannot create workspace or view audit logs
    assert client.get(f"/api/v1/organizations/{org_id}", headers=headers_b).status_code == 200
    assert (
        client.post(
            "/api/v1/workspaces",
            json={"organization_id": org_id, "name": "Unauthorized WS"},
            headers=headers_b,
        ).status_code
        == 403
    )
    assert (
        client.get(f"/api/v1/organizations/{org_id}/audit-logs", headers=headers_b).status_code
        == 403
    )

    # Admin A cannot demote/remove self as last admin
    members = client.get(f"/api/v1/organizations/{org_id}/members", headers=headers_a).json()
    admin_member_id = next(m["id"] for m in members if m["role"] == "org_admin")
    assert (
        client.patch(
            f"/api/v1/organizations/{org_id}/members/{admin_member_id}",
            json={"role": "viewer"},
            headers=headers_a,
        ).status_code
        == 400
    )
    assert (
        client.delete(
            f"/api/v1/organizations/{org_id}/members/{admin_member_id}",
            headers=headers_a,
        ).status_code
        == 400
    )

    # API key creation returns raw key once; listing omits raw key and hash
    key_create = client.post(
        "/api/v1/auth/api-keys",
        json={"organization_id": org_id, "name": "CI Pipeline"},
        headers=headers_a,
    )
    assert key_create.status_code == 201
    raw_key = key_create.json()["raw_key"]
    key_id = key_create.json()["id"]
    assert raw_key.startswith("om_")

    keys_list = client.get("/api/v1/auth/api-keys", headers=headers_a).json()
    assert len(keys_list) == 1
    assert "raw_key" not in keys_list[0]
    assert "key_hash" not in keys_list[0]

    assert client.delete(f"/api/v1/auth/api-keys/{key_id}", headers=headers_a).status_code == 204

    # Audit logs recorded key events
    logs = client.get(f"/api/v1/organizations/{org_id}/audit-logs", headers=headers_a).json()
    actions = {log["action"] for log in logs}
    assert {
        "organization.created",
        "workspace.created",
        "organization.member_added",
        "api_key.created",
        "api_key.revoked",
    }.issubset(actions)
