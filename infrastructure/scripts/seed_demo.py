r"""
OmniMind AI — Idempotent Demo Organization Seeder
Populates a complete demo organization ("OmniMind Demo Corp") for manual testing
across Auth/RBAC, AI Chat, Knowledge & RAG (pgvector + nomic-embed-text),
Prompt Studio, Agent Studio, Workflows, Dataset Intelligence, and Model Lab.

Run from project root:
  .\backend\.venv\Scripts\python.exe infrastructure/scripts/seed_demo.py
"""
from __future__ import annotations

import hashlib
from pathlib import Path
import sys
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[2]
BACKEND_DIR = ROOT / "backend"
sys.path.insert(0, str(BACKEND_DIR))

from sqlalchemy import select  # noqa: E402

from app.core.security import hash_password  # noqa: E402
from app.db.base import (  # noqa: E402
    Agent,
    Conversation,
    Dataset,
    Document,
    DocumentChunk,
    DocumentVersion,
    IngestionJob,
    Organization,
    OrganizationMember,
    PromptTemplate,
    PromptVersion,
    RegisteredModel,
    TrainingJob,
    User,
    Workflow,
    WorkflowEdge,
    WorkflowNode,
    Workspace,
    WorkspaceMember,
)
from app.db.session import SessionLocal  # noqa: E402
from app.modules.audit.repository import create_audit_log  # noqa: E402
from app.modules.datasets.profiler import profile_dataset  # noqa: E402
from app.modules.organizations.models import MemberRole  # noqa: E402
from app.modules.rag.chunking import chunk_pages  # noqa: E402
from app.modules.rag.embeddings import embed_texts  # noqa: E402
from app.modules.rag.extraction import ExtractedPage  # noqa: E402
from app.modules.workflows.templates import WORKFLOW_TEMPLATES  # noqa: E402

ORG_SLUG = "omnimind-demo-corp"
ORG_NAME = "OmniMind Demo Corp"

DEMO_USERS = [
    ("demo@omnimind.dev", "Demo Admin", "DemoPass123", MemberRole.ORG_ADMIN.value),
    ("analyst@omnimind.dev", "Demo Analyst", "AnalystPass123", MemberRole.ANALYST.value),
    ("viewer@omnimind.dev", "Demo Viewer", "ViewerPass123", MemberRole.VIEWER.value),
]

DEMO_DOCS = [
    (
        "Enterprise Refund & Billing Policy",
        "refund_policy.md",
        """# Enterprise Refund & Billing Policy

Customers on monthly or annual plans may request a full refund within 30 calendar days of initial purchase.
After 30 days, annual enterprise contracts require written approval from the Finance Director.
Approved refunds are processed back to the original payment method within 7 business days.
Enterprise SLA guarantees 99.9% API uptime; service credits apply automatically if monthly uptime drops below 99.5%.
For billing inquiries, contact finance-ops@omnimind-demo.example.""",
    ),
    (
        "OmniMind AI Security & Local Architecture",
        "security_architecture.md",
        """# OmniMind AI Security & Local Architecture

OmniMind AI uses a modular-monolith architecture built with Next.js 15, FastAPI, PostgreSQL 16 with pgvector, and Redis.
Passwords are hashed with Argon2id. Sessions use short-lived JWT access tokens and rotating SHA-256-hashed refresh tokens with reuse-detection family revocation.
Cookie-authenticated unsafe requests require a matching double-submit X-CSRF-Token header.
Every document, chunk, prompt, agent, workflow, and dataset is scoped strictly by organization_id and workspace_id.
Local inference uses Ollama running Qwen3 4B (Q4_K_M, Apache-2.0, num_ctx=4096) and nomic-embed-text embeddings.""",
    ),
]

DEMO_CSV = """product,region,quarter,units,revenue,discount_pct
OmniChat Pro,North,Q4,120,24000,5
OmniRAG Core,South,Q4,85,29750,10
Agent Studio,East,Q4,40,32000,0
OmniChat Pro,North,Q4,120,24000,5
Workflow Engine,West,Q4,,18500,8
OmniRAG Core,North,Q4,95,33250,5
Agent Studio,South,Q4,55,44000,12
Dataset Intel,East,Q4,70,21000,0
Workflow Engine,North,Q4,60,22200,5
OmniChat Pro,West,Q4,140,28000,10
"""


def get_or_create_user(db, email: str, full_name: str, password: str) -> User:
    user = db.scalar(select(User).where(User.email == email.lower()))
    if user:
        return user
    user = User(
        email=email.lower(),
        full_name=full_name,
        password_hash=hash_password(password),
        is_active=True,
    )
    db.add(user)
    db.flush()
    return user


def ensure_org_member(db, org_id, user_id, role: str) -> None:
    existing = db.scalar(
        select(OrganizationMember).where(
            OrganizationMember.organization_id == org_id,
            OrganizationMember.user_id == user_id,
        )
    )
    if not existing:
        db.add(OrganizationMember(organization_id=org_id, user_id=user_id, role=role))
        db.flush()


def ensure_ws_member(db, ws_id, user_id, role: str) -> None:
    existing = db.scalar(
        select(WorkspaceMember).where(
            WorkspaceMember.workspace_id == ws_id,
            WorkspaceMember.user_id == user_id,
        )
    )
    if not existing:
        db.add(WorkspaceMember(workspace_id=ws_id, user_id=user_id, role=role))
        db.flush()


def get_or_create_workspace(db, org_id, slug: str, name: str, description: str, owner_id) -> Workspace:
    ws = db.scalar(
        select(Workspace).where(Workspace.organization_id == org_id, Workspace.slug == slug)
    )
    if ws:
        return ws
    ws = Workspace(
        organization_id=org_id,
        name=name,
        slug=slug,
        description=description,
        created_by=owner_id,
    )
    db.add(ws)
    db.flush()
    return ws


def main() -> None:
    uploads_root = BACKEND_DIR / "data" / "uploads"
    datasets_root = BACKEND_DIR / "data" / "datasets"

    with SessionLocal() as db:
        # 1. Users
        demo_accounts: list[tuple[User, str]] = []
        for email, full_name, password, role in DEMO_USERS:
            user = get_or_create_user(db, email, full_name, password)
            demo_accounts.append((user, role))
        admin_user = demo_accounts[0][0]

        # Attach any existing non-smoke user as org_admin for immediate manual testing
        existing_users = list(
            db.scalars(
                select(User).where(
                    ~User.email.like("smoke-%@omnimind.dev"),
                    ~User.email.in_([u[0] for u in DEMO_USERS]),
                )
            ).all()
        )

        # 2. Organization
        org = db.scalar(select(Organization).where(Organization.slug == ORG_SLUG))
        if not org:
            org = Organization(
                name=ORG_NAME,
                slug=ORG_SLUG,
                description="Pre-populated demo organization for manually testing RAG, chat, prompts, agents, workflows, datasets, and Model Lab.",
                created_by=admin_user.id,
            )
            db.add(org)
            db.flush()
            create_audit_log(
                db,
                action="organization.created",
                resource_type="organization",
                resource_id=str(org.id),
                actor_user_id=admin_user.id,
                organization_id=org.id,
                details={"name": org.name, "seeded": True},
            )

        for user, role in demo_accounts:
            ensure_org_member(db, org.id, user.id, role)
        for user in existing_users:
            ensure_org_member(db, org.id, user.id, MemberRole.ORG_ADMIN.value)

        # 3. Workspaces
        ws_lab = get_or_create_workspace(
            db,
            org.id,
            "enterprise-ai-lab",
            "Enterprise AI Lab",
            "Main sandbox workspace with indexed docs, prompts, agents, workflows, dataset, and model registry entries.",
            admin_user.id,
        )
        ws_ops = get_or_create_workspace(
            db,
            org.id,
            "customer-operations",
            "Customer Operations",
            "Secondary workspace for testing multi-workspace isolation.",
            admin_user.id,
        )
        for ws in (ws_lab, ws_ops):
            for user, role in demo_accounts:
                ensure_ws_member(db, ws.id, user.id, role)
            for user in existing_users:
                ensure_ws_member(db, ws.id, user.id, MemberRole.ORG_ADMIN.value)

        # 4. Knowledge & RAG Documents (uses Ollama nomic-embed-text automatically!)
        for title, filename, content in DEMO_DOCS:
            exists = db.scalar(
                select(Document).where(
                    Document.workspace_id == ws_lab.id, Document.filename == filename
                )
            )
            if exists:
                continue
            raw_bytes = content.encode("utf-8")
            doc_id = uuid4()
            doc_dir = uploads_root / str(org.id) / str(ws_lab.id)
            doc_dir.mkdir(parents=True, exist_ok=True)
            stored_path = doc_dir / f"{doc_id}.md"
            stored_path.write_bytes(raw_bytes)
            checksum = hashlib.sha256(raw_bytes).hexdigest()

            chunks = chunk_pages([ExtractedPage(page_number=1, text=content)], chunk_size=700, chunk_overlap=100)
            vectors, emb_provider, emb_model = embed_texts([c.content for c in chunks])

            doc = Document(
                id=doc_id,
                organization_id=org.id,
                workspace_id=ws_lab.id,
                uploaded_by=admin_user.id,
                title=title,
                filename=filename,
                content_type="text/markdown",
                file_size_bytes=len(raw_bytes),
                sha256_checksum=checksum,
                storage_path=str(stored_path),
                status="indexed",
                chunk_count=len(chunks),
                page_count=1,
                embedding_provider=emb_provider,
                embedding_model=emb_model,
            )
            db.add(doc)
            db.flush()
            db.add(
                DocumentVersion(
                    document_id=doc.id,
                    version_number=1,
                    filename=filename,
                    file_size_bytes=len(raw_bytes),
                    sha256_checksum=checksum,
                    storage_path=str(stored_path),
                    uploaded_by=admin_user.id,
                )
            )
            for ch, vec in zip(chunks, vectors, strict=True):
                db.add(
                    DocumentChunk(
                        document_id=doc.id,
                        organization_id=org.id,
                        workspace_id=ws_lab.id,
                        chunk_index=ch.chunk_index,
                        page_number=ch.page_number,
                        content=ch.content,
                        token_count=ch.token_count,
                        embedding=vec,
                        metadata_json={"filename": filename, "document_title": title, "page_number": 1},
                    )
                )
            db.add(
                IngestionJob(
                    document_id=doc.id,
                    organization_id=org.id,
                    workspace_id=ws_lab.id,
                    status="completed",
                    chunks_created=len(chunks),
                    embedding_provider=emb_provider,
                )
            )
            print(f"[SEEDED DOC] {filename} ({len(chunks)} chunks via {emb_provider}/{emb_model})")

        # 5. Prompt Studio Templates
        if not db.scalar(select(PromptTemplate).where(PromptTemplate.workspace_id == ws_lab.id, PromptTemplate.name == "Enterprise Document Assistant")):
            pt = PromptTemplate(
                organization_id=org.id,
                workspace_id=ws_lab.id,
                created_by=admin_user.id,
                name="Enterprise Document Assistant",
                description="Grounded Q&A prompt template requiring inline citations.",
                category="rag",
                latest_version=2,
            )
            db.add(pt)
            db.flush()
            db.add(
                PromptVersion(
                    template_id=pt.id,
                    version_number=1,
                    system_prompt="You are an enterprise knowledge assistant. Use only the provided context.",
                    user_template="Question: {{question}}\n\nContext: {{retrieved_context}}",
                    variables=["question", "retrieved_context"],
                    provider="ollama",
                    model="qwen3:4b",
                    temperature=0.2,
                    max_tokens=1024,
                    changelog="Initial version",
                    created_by=admin_user.id,
                )
            )
            db.add(
                PromptVersion(
                    template_id=pt.id,
                    version_number=2,
                    system_prompt="You are OmniMind AI. Answer concisely in bullet points using ONLY the provided context and cite sources as [1], [2].",
                    user_template="Question: {{question}}\n\nRetrieved Context:\n{{retrieved_context}}",
                    variables=["question", "retrieved_context"],
                    provider="ollama",
                    model="qwen3:4b",
                    temperature=0.1,
                    max_tokens=1024,
                    changelog="Enforced concise bullet citations",
                    created_by=admin_user.id,
                )
            )
            print("[SEEDED PROMPT] Enterprise Document Assistant (v1, v2)")

        # 6. Agents
        for a_name, role_type, tools, req_appr, instr in [
            (
                "Policy Research Agent",
                "research",
                ["list_documents", "search_knowledge", "summarize_context"],
                False,
                "Search indexed workspace documents and provide concise policy summaries.",
            ),
            (
                "Executive Report Agent",
                "report",
                ["list_documents", "search_knowledge", "calculate", "summarize_context", "draft_report"],
                True,
                "Analyze workspace knowledge and calculations, then pause for human approval before drafting reports.",
            ),
        ]:
            if not db.scalar(select(Agent).where(Agent.workspace_id == ws_lab.id, Agent.name == a_name)):
                db.add(
                    Agent(
                        organization_id=org.id,
                        workspace_id=ws_lab.id,
                        created_by=admin_user.id,
                        name=a_name,
                        role_type=role_type,
                        description=instr,
                        system_instructions=instr,
                        provider="ollama",
                        model="qwen3:4b",
                        allowed_tools=tools,
                        max_steps=6,
                        require_approval=req_appr,
                    )
                )
                print(f"[SEEDED AGENT] {a_name}")

        # 7. Workflows
        for tpl_id in ("enterprise_report_pipeline", "knowledge_qa_review"):
            tpl = WORKFLOW_TEMPLATES[tpl_id]
            if not db.scalar(select(Workflow).where(Workflow.workspace_id == ws_lab.id, Workflow.name == tpl["name"])):
                wf = Workflow(
                    organization_id=org.id,
                    workspace_id=ws_lab.id,
                    created_by=admin_user.id,
                    name=tpl["name"],
                    description=tpl["description"],
                )
                db.add(wf)
                db.flush()
                for n in tpl["nodes"]:
                    db.add(
                        WorkflowNode(
                            workflow_id=wf.id,
                            node_key=n["node_key"],
                            node_type=n["node_type"],
                            label=n["label"],
                            config={**n.get("config", {}), **({"provider": "ollama", "model": "qwen3:4b"} if n["node_type"] == "llm_generate" else {})},
                            position_index=n["position_index"],
                        )
                    )
                for e in tpl["edges"]:
                    db.add(
                        WorkflowEdge(
                            workflow_id=wf.id,
                            source_key=e["source_key"],
                            target_key=e["target_key"],
                            condition_label=e.get("condition_label"),
                        )
                    )
                print(f"[SEEDED WORKFLOW] {tpl['name']}")

        # 8. Dataset Intelligence CSV
        if not db.scalar(select(Dataset).where(Dataset.workspace_id == ws_lab.id, Dataset.filename == "q4_sales_demo.csv")):
            ds_id = uuid4()
            ds_dir = datasets_root / str(org.id) / str(ws_lab.id)
            ds_dir.mkdir(parents=True, exist_ok=True)
            ds_path = ds_dir / f"{ds_id}.csv"
            ds_path.write_text(DEMO_CSV, encoding="utf-8")
            profile = profile_dataset(ds_path, ".csv")
            db.add(
                Dataset(
                    id=ds_id,
                    organization_id=org.id,
                    workspace_id=ws_lab.id,
                    uploaded_by=admin_user.id,
                    name="Q4 Enterprise Sales Demo",
                    filename="q4_sales_demo.csv",
                    file_type=".csv",
                    file_size_bytes=len(DEMO_CSV.encode("utf-8")),
                    storage_path=str(ds_path),
                    row_count=profile["row_count"],
                    column_count=profile["column_count"],
                    duplicate_row_count=profile["duplicate_row_count"],
                    profile_json=profile,
                    status="ready",
                )
            )
            print(f"[SEEDED DATASET] q4_sales_demo.csv ({profile['row_count']} rows, {profile['duplicate_row_count']} duplicate)")

        # 9. Model Lab
        if not db.scalar(select(TrainingJob).where(TrainingJob.workspace_id == ws_lab.id, TrainingJob.name == "Qwen3 4B QLoRA Adaptation")):
            db.add(
                TrainingJob(
                    organization_id=org.id,
                    workspace_id=ws_lab.id,
                    created_by=admin_user.id,
                    name="Qwen3 4B QLoRA Adaptation",
                    task_type="qlora_finetune",
                    base_model="Qwen/Qwen2.5-0.5B-Instruct",
                    dataset_name="yahma/alpaca-cleaned",
                    environment="kaggle",
                    hyperparameters={"r": 8, "lora_alpha": 16, "epochs": 1, "lr": 2e-4},
                    status="planned",
                    notes="Run ai/notebooks/kaggle/02_lora_instruction_finetuning.ipynb on Kaggle T4.",
                )
            )
        if not db.scalar(select(RegisteredModel).where(RegisteredModel.workspace_id == ws_lab.id, RegisteredModel.name == "qwen3-4b-local")):
            db.add(
                RegisteredModel(
                    organization_id=org.id,
                    workspace_id=ws_lab.id,
                    name="qwen3-4b-local",
                    version="Q4_K_M",
                    base_model="Qwen/Qwen3-4B",
                    task_type="instruction_chat",
                    provider_hint="ollama",
                    artifact_uri="ollama://qwen3:4b",
                    license_name="Apache-2.0",
                    metrics_json={"quantization": "Q4_K_M", "size_gb": 2.5, "num_ctx": 4096},
                    model_card_md="Verified local Ollama model running CPU-first with num_ctx=4096.",
                )
            )
            print("[SEEDED MODEL LAB] qwen3-4b-local (Q4_K_M, Apache-2.0)")

        # 10. Starter conversation for existing user (and demo admin)
        for starter_owner in [admin_user, *existing_users]:
            if not db.scalar(select(Conversation).where(Conversation.workspace_id == ws_lab.id, Conversation.user_id == starter_owner.id)):
                db.add(
                    Conversation(
                        organization_id=org.id,
                        workspace_id=ws_lab.id,
                        user_id=starter_owner.id,
                        title="Welcome — Test Qwen3 4B",
                        provider="ollama",
                        model="qwen3:4b",
                        system_prompt="You are OmniMind AI running locally on Qwen3 4B (Q4_K_M). Be concise and helpful.",
                    )
                )

        db.commit()
        print("\n=== DEMO SEED COMPLETE ===")
        print(f"Organization : {ORG_NAME} ({ORG_SLUG})")
        print(f"Workspaces   : {ws_lab.name}, {ws_ops.name}")
        print("Existing users attached as org_admin:", [u.email for u in existing_users])
        print("Demo logins:")
        for email, _, password, role in DEMO_USERS:
            print(f"  {role:<10} {email:<25} / {password}")


if __name__ == "__main__":
    main()
