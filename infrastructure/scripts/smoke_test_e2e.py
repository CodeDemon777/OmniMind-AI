"""
OmniMind AI — Live End-to-End Smoke Test (all 12 milestones via Next.js proxy)
Run with:
  backend\\.venv\\Scripts\\python.exe infrastructure/scripts/smoke_test_e2e.py
"""
from __future__ import annotations

import json
import sys
from uuid import uuid4

import httpx

BASE_URL = "http://localhost:3000/api/v1"


def main() -> int:
    email = f"smoke-{uuid4().hex[:8]}@omnimind.dev"
    results: list[tuple[str, bool, str]] = []

    def record(step: str, ok: bool, detail: str = "") -> None:
        results.append((step, ok, detail))
        badge = "PASS" if ok else "FAIL"
        print(f"[{badge}] {step}" + (f" — {detail}" if detail else ""))
        if not ok:
            raise RuntimeError(f"Step failed: {step} ({detail})")

    with httpx.Client(base_url=BASE_URL, timeout=30.0) as client:
        # 1. Readiness (DB + pgvector + Redis)
        r = client.get("/health/ready")
        record("Phase 1 · Health Ready", r.status_code == 200 and r.json()["status"] == "ready", f"pgvector={r.json()['database']['pgvector_version']}")

        # 2. Register + Org + Workspace
        r = client.post("/auth/register", json={"email": email, "full_name": "Smoke Test", "password": "SmokePassword123"})
        record("Phase 2 · Register (Argon2 + JWT)", r.status_code == 201, email)
        headers = {"Authorization": f"Bearer {r.json()['access_token']}"}

        org = client.post("/organizations", json={"name": "Smoke Org"}, headers=headers)
        record("Phase 2 · Create Organization", org.status_code == 201)
        org_id = org.json()["id"]

        ws = client.post("/workspaces", json={"organization_id": org_id, "name": "Smoke Workspace"}, headers=headers)
        record("Phase 2 · Create Workspace", ws.status_code == 201)
        ws_id = ws.json()["id"]

        # 3. LLM Gateway + Streaming Chat
        provs = client.get("/models/providers", headers=headers)
        record("Phase 3 · List LLM Providers", provs.status_code == 200 and len(provs.json()) >= 4)

        conv = client.post("/chat/conversations", json={"workspace_id": ws_id, "provider": "simulator", "model": "omnimind-sim-v1"}, headers=headers)
        record("Phase 3 · Create Conversation", conv.status_code == 201)
        conv_id = conv.json()["id"]

        with client.stream("POST", f"/chat/conversations/{conv_id}/stream", json={"content": "Hello OmniMind"}, headers=headers) as s:
            body = "".join(s.iter_text())
            record("Phase 3 · SSE Streaming Chat", s.status_code == 200 and "event: done" in body)

        # 4. Knowledge Upload + pgvector Search + RAG Q&A
        doc = client.post(
            "/documents",
            data={"workspace_id": ws_id, "title": "Smoke Policy"},
            files={"file": ("policy.md", b"# Refund Policy\nCustomers receive a full refund within 30 days.", "text/markdown")},
            headers=headers,
        )
        record("Phase 4 · Document Upload & Embed", doc.status_code == 201 and doc.json()["status"] == "indexed")
        doc_id = doc.json()["id"]

        rag = client.post(
            "/knowledge/query",
            json={
                "workspace_id": ws_id,
                "question": "refund window?",
                "provider": "simulator",
                "model": "omnimind-sim-v1",
            },
            headers=headers,
        )
        record(
            "Phase 4 · Cited RAG Q&A + Verification",
            rag.status_code == 200 and len(rag.json()["sources"]) >= 1 and "verification" in rag.json(),
        )

        # 5. Prompt Studio
        pt = client.post(
            "/prompts",
            json={
                "workspace_id": ws_id,
                "name": "Smoke Prompt",
                "system_prompt": "Be concise.",
                "user_template": "Answer: {{q}}",
                "provider": "simulator",
                "model": "omnimind-sim-v1",
                "temperature": 0.2,
                "max_tokens": 256,
            },
            headers=headers,
        )
        record("Phase 5 · Prompt Studio", pt.status_code == 201)
        pt_id = pt.json()["id"]

        # 6. Agent Studio (Human Approval Gate)
        ag = client.post(
            "/agents",
            json={
                "workspace_id": ws_id,
                "name": "Smoke Agent",
                "role_type": "report",
                "provider": "simulator",
                "model": "omnimind-sim-v1",
                "allowed_tools": ["calculate", "draft_report"],
                "require_approval": True,
            },
            headers=headers,
        )
        record("Phase 6 · Create Agent", ag.status_code == 201)
        ag_id = ag.json()["id"]
        arun = client.post(f"/agents/{ag_id}/runs", json={"task_input": "Draft report for 100 + 250"}, headers=headers)
        record("Phase 6 · Agent Approval Pause", arun.status_code == 201 and arun.json()["status"] == "awaiting_approval")

        # 7. Workflow Automation
        wf = client.post("/workflows/from-template", json={"workspace_id": ws_id, "template_id": "enterprise_report_pipeline"}, headers=headers)
        record("Phase 7 · Workflow Template", wf.status_code == 201)
        wf_id = wf.json()["id"]
        wrun = client.post(f"/workflows/{wf_id}/runs", json={"topic": "Smoke Audit"}, headers=headers)
        record("Phase 7 · Workflow Approval Queue", wrun.status_code == 201 and wrun.json()["status"] == "awaiting_approval")

        # 8. Dataset Intelligence
        ds = client.post(
            "/datasets",
            data={"workspace_id": ws_id, "name": "Smoke CSV"},
            files={"file": ("smoke.csv", b"a,b\n1,10\n2,20\n1,10\n", "text/csv")},
            headers=headers,
        )
        record("Phase 8 · Dataset Profiling", ds.status_code == 201 and ds.json()["duplicate_row_count"] == 1)
        ds_id = ds.json()["id"]

        # 9. Multimodal Capabilities
        caps = client.get("/multimodal/capabilities", headers=headers)
        record("Phase 9 · Multimodal Capabilities", caps.status_code == 200)

        # 10. Model Lab Notebooks & Registry
        nbs = client.get("/training/notebooks", headers=headers)
        record("Phase 10 · Model Lab Notebooks", nbs.status_code == 200 and len(nbs.json()) == 3)

        # 11. Evaluations & Monitoring
        ev = client.post(
            "/evaluations",
            json={
                "workspace_id": ws_id,
                "name": "Smoke Eval",
                "eval_type": "rag",
                "provider": "simulator",
                "model": "omnimind-sim-v1",
                "test_cases": [{"question": "refund?", "expected_answer": "30 days"}],
            },
            headers=headers,
        )
        record("Phase 11 · Evaluation Run", ev.status_code == 201)
        mon = client.get(f"/monitoring/usage?workspace_id={ws_id}", headers=headers)
        record("Phase 11 · Monitoring Telemetry", mon.status_code == 200 and mon.json()["total_requests"] >= 2)

        # 12. Security headers & Core Engine Lab
        record(
            "Phase 12 · Security Headers",
            r.headers.get("x-content-type-options") == "nosniff" and r.headers.get("x-frame-options") == "DENY",
        )
        eng = client.post(
            "/engine/harness/run",
            json={
                "workspace_id": ws_id,
                "prompt": "Summarize OmniMind security controls.",
                "provider": "simulator",
                "model": "omnimind-sim-v1",
                "use_semantic_cache": False,
                "enable_cove": True,
            },
            headers=headers,
        )
        record("Core Engine · 5-Layer Harness Run", eng.status_code == 200 and eng.json()["allowed"] is True)
        opt = client.get(f"/engine/optimization/overview?workspace_id={ws_id}", headers=headers)
        record("Core Engine · Optimization Overview", opt.status_code == 200 and "quantization" in opt.json())
        rsi = client.get(f"/engine/rsi/overview?workspace_id={ws_id}", headers=headers)
        record("Core Engine · RSI Overview", rsi.status_code == 200 and "analysis" in rsi.json())
        rashy_st = client.get("/rashy/status", headers=headers)
        record("Extension · Rashy Status (dry-run-only)", rashy_st.status_code == 200 and rashy_st.json()["mode_policy"] == "dry-run-only")
        client.delete(f"/documents/{doc_id}", headers=headers)
        client.delete(f"/datasets/{ds_id}", headers=headers)
        client.delete(f"/prompts/{pt_id}", headers=headers)
        client.delete(f"/agents/{ag_id}", headers=headers)
        client.delete(f"/workflows/{wf_id}", headers=headers)
        client.delete(f"/chat/conversations/{conv_id}", headers=headers)

    print(f"\nAll {len(results)}/{len(results)} end-to-end checks PASSED.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
