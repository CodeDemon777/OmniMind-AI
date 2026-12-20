from datetime import datetime, timezone
import time
from typing import Any
from uuid import UUID

from fastapi import HTTPException, Request, status
from sqlalchemy import desc, select
from sqlalchemy.orm import Session, selectinload

from app.modules.audit.service import record_event
from app.modules.auth.dependencies import require_workspace_access
from app.modules.auth.models import User
from app.modules.knowledge import repository as kb_repo
from app.modules.llm.base import ChatMessage, LLMProviderError
from app.modules.llm.service import generate_completion
from app.modules.organizations.models import MemberRole
from app.modules.rag.embeddings import embed_texts
from app.modules.workflows.models import (
    ApprovalRequest,
    Workflow,
    WorkflowEdge,
    WorkflowNode,
    WorkflowRun,
    WorkflowStep,
)
from app.modules.workflows.schemas import (
    ApprovalDecisionRequest,
    ApprovalRequestResponse,
    StartWorkflowRunRequest,
    WorkflowCreateRequest,
    WorkflowDetailResponse,
    WorkflowFromTemplateRequest,
    WorkflowResponse,
    WorkflowRunResponse,
    WorkflowTemplateInfo,
)
from app.modules.workflows.templates import WORKFLOW_TEMPLATES

VALID_NODE_TYPES = {
    "start",
    "kb_search",
    "llm_generate",
    "condition",
    "approval",
    "report_export",
    "end",
}


def list_templates() -> list[WorkflowTemplateInfo]:
    return [WorkflowTemplateInfo(**tpl) for tpl in WORKFLOW_TEMPLATES.values()]


def _persist_workflow(
    db: Session,
    *,
    org_id: UUID,
    ws_id: UUID,
    user_id: UUID,
    name: str,
    description: str | None,
    nodes: list[dict[str, Any]],
    edges: list[dict[str, Any]],
) -> Workflow:
    node_keys = set()
    for n in nodes:
        if n["node_type"] not in VALID_NODE_TYPES:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Invalid node type '{n['node_type']}'.",
            )
        node_keys.add(n["node_key"])
    for e in edges:
        if e["source_key"] not in node_keys or e["target_key"] not in node_keys:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Workflow edge references an unknown node key.",
            )

    wf = Workflow(
        organization_id=org_id,
        workspace_id=ws_id,
        created_by=user_id,
        name=name.strip(),
        description=description,
    )
    db.add(wf)
    db.flush()

    for idx, n in enumerate(nodes):
        db.add(
            WorkflowNode(
                workflow_id=wf.id,
                node_key=n["node_key"],
                node_type=n["node_type"],
                label=n["label"],
                config=n.get("config") or {},
                position_index=n.get("position_index", idx),
            )
        )
    for e in edges:
        db.add(
            WorkflowEdge(
                workflow_id=wf.id,
                source_key=e["source_key"],
                target_key=e["target_key"],
                condition_label=e.get("condition_label"),
            )
        )
    db.flush()
    return wf


def create_workflow(
    db: Session, user: User, payload: WorkflowCreateRequest, request: Request
) -> WorkflowDetailResponse:
    ws, _ = require_workspace_access(db, payload.workspace_id, user, min_role=MemberRole.ANALYST)
    wf = _persist_workflow(
        db,
        org_id=ws.organization_id,
        ws_id=ws.id,
        user_id=user.id,
        name=payload.name,
        description=payload.description,
        nodes=[n.model_dump() for n in payload.nodes],
        edges=[e.model_dump() for e in payload.edges],
    )
    record_event(
        db,
        action="workflow.created",
        resource_type="workflow",
        resource_id=str(wf.id),
        actor_user_id=user.id,
        organization_id=ws.organization_id,
        workspace_id=ws.id,
        details={"name": wf.name},
        request=request,
    )
    db.commit()
    return get_workflow(db, user, wf.id)


def create_from_template(
    db: Session, user: User, payload: WorkflowFromTemplateRequest, request: Request
) -> WorkflowDetailResponse:
    tpl = WORKFLOW_TEMPLATES.get(payload.template_id)
    if not tpl:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Template not found.")
    ws, _ = require_workspace_access(db, payload.workspace_id, user, min_role=MemberRole.ANALYST)
    wf = _persist_workflow(
        db,
        org_id=ws.organization_id,
        ws_id=ws.id,
        user_id=user.id,
        name=payload.name or tpl["name"],
        description=tpl["description"],
        nodes=tpl["nodes"],
        edges=tpl["edges"],
    )
    record_event(
        db,
        action="workflow.created_from_template",
        resource_type="workflow",
        resource_id=str(wf.id),
        actor_user_id=user.id,
        organization_id=ws.organization_id,
        workspace_id=ws.id,
        details={"template_id": payload.template_id},
        request=request,
    )
    db.commit()
    return get_workflow(db, user, wf.id)


def list_workflows(db: Session, user: User, workspace_id: UUID) -> list[WorkflowResponse]:
    require_workspace_access(db, workspace_id, user, min_role=MemberRole.VIEWER)
    stmt = (
        select(Workflow)
        .where(Workflow.workspace_id == workspace_id)
        .order_by(desc(Workflow.updated_at))
    )
    return [WorkflowResponse.model_validate(w) for w in db.scalars(stmt).all()]


def get_workflow(db: Session, user: User, workflow_id: UUID) -> WorkflowDetailResponse:
    stmt = (
        select(Workflow)
        .options(
            selectinload(Workflow.nodes),
            selectinload(Workflow.edges),
            selectinload(Workflow.runs).selectinload(WorkflowRun.steps),
        )
        .where(Workflow.id == workflow_id)
    )
    wf = db.scalar(stmt)
    if not wf:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Workflow not found.")
    require_workspace_access(db, wf.workspace_id, user, min_role=MemberRole.VIEWER)
    return WorkflowDetailResponse.model_validate(wf)


def delete_workflow(db: Session, user: User, workflow_id: UUID) -> None:
    wf = db.get(Workflow, workflow_id)
    if not wf:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Workflow not found.")
    require_workspace_access(db, wf.workspace_id, user, min_role=MemberRole.ANALYST)
    db.delete(wf)
    db.commit()


def _next_node_key(edges: list[WorkflowEdge], source_key: str, cond_result: str | None = None) -> str | None:
    candidates = [e for e in edges if e.source_key == source_key]
    if not candidates:
        return None
    if cond_result is not None:
        for e in candidates:
            if e.condition_label == cond_result:
                return e.target_key
    return candidates[0].target_key


async def _execute_from_node(
    db: Session,
    wf: Workflow,
    run: WorkflowRun,
    start_key: str,
    skip_approval_key: str | None = None,
) -> None:
    node_map = {n.node_key: n for n in wf.nodes}
    edges = list(wf.edges)
    ctx = dict(run.context_state or {})
    topic = str(run.input_payload.get("topic", ""))
    provider = str(run.input_payload.get("provider") or "simulator")
    model = str(run.input_payload.get("model") or "omnimind-sim-v1")

    current_key: str | None = start_key
    max_hops = 20
    hops = 0

    while current_key and hops < max_hops:
        hops += 1
        node = node_map.get(current_key)
        if not node:
            break
        run.current_node_key = node.node_key
        step_start = time.perf_counter()
        cond_label: str | None = None

        if node.node_type == "start":
            output = {"topic": topic}
            status_val = "completed"

        elif node.node_type == "kb_search":
            top_k = int(node.config.get("top_k", 3))
            vecs, emb_prov, _ = embed_texts([topic])
            hits = kb_repo.search_workspace_chunks(
                db,
                organization_id=wf.organization_id,
                workspace_id=wf.workspace_id,
                query_embedding=vecs[0],
                candidate_limit=top_k,
            )
            sources = [
                {"filename": doc.filename, "excerpt": ch.content[:240]}
                for ch, doc, _ in hits
            ]
            ctx["sources"] = sources
            output = {"sources_found": len(sources), "embedding_provider": emb_prov}
            status_val = "completed"

        elif node.node_type == "llm_generate":
            sources = ctx.get("sources", [])
            src_summary = "\n".join(f"- {s['filename']}: {s['excerpt']}" for s in sources) or "No workspace documents matched."
            p = str(node.config.get("provider") or provider)
            m = str(node.config.get("model") or model)
            try:
                llm_res = await generate_completion(
                    p,
                    m,
                    [
                        ChatMessage(
                            role="system",
                            content="Generate concise, structured enterprise findings from the provided context (under 200 words).",
                        ),
                        ChatMessage(role="user", content=f"Topic: {topic}\n\nSources:\n{src_summary}"),
                    ],
                    temperature=0.2,
                    max_tokens=int(node.config.get("max_tokens", 768)),
                )
                draft = (
                    f"**Findings for:** {topic}\n\n{src_summary}"
                    if llm_res.provider == "simulator"
                    else llm_res.content
                )
                ctx["findings"] = draft
                output = {"provider": llm_res.provider, "model": llm_res.model, "preview": draft[:220]}
                status_val = "completed"
            except LLMProviderError as exc:
                run.status = "failed"
                run.error_message = str(exc)
                run.completed_at = datetime.now(timezone.utc)
                db.add(
                    WorkflowStep(
                        run_id=run.id,
                        node_key=node.node_key,
                        node_type=node.node_type,
                        label=node.label,
                        status="failed",
                        output_data={"error": str(exc)},
                        latency_ms=max(1, int((time.perf_counter() - step_start) * 1000)),
                    )
                )
                return

        elif node.node_type == "condition":
            has_sources = bool(ctx.get("sources"))
            cond_label = "true" if has_sources else "false"
            output = {"check": node.config.get("check", "has_sources"), "result": has_sources}
            status_val = "completed"

        elif node.node_type == "approval":
            if skip_approval_key != node.node_key:
                run.context_state = ctx
                run.status = "awaiting_approval"
                db.add(
                    WorkflowStep(
                        run_id=run.id,
                        node_key=node.node_key,
                        node_type=node.node_type,
                        label=node.label,
                        status="awaiting_approval",
                        output_data={"message": "Paused in workspace approval queue."},
                        latency_ms=max(1, int((time.perf_counter() - step_start) * 1000)),
                    )
                )
                db.add(
                    ApprovalRequest(
                        workflow_run_id=run.id,
                        organization_id=wf.organization_id,
                        workspace_id=wf.workspace_id,
                        node_key=node.node_key,
                        title=str(node.config.get("title") or f"Approve: {wf.name}"),
                        summary=str(ctx.get("findings") or f"Topic: {topic}")[:600],
                        status="pending",
                    )
                )
                return
            output = {"message": "Approval verified; resuming workflow."}
            status_val = "approved"

        elif node.node_type == "report_export":
            findings = str(ctx.get("findings") or "No findings generated.")
            report = f"# Executive Workflow Report: {topic}\n\n{findings}\n\n*Exported as Markdown via OmniMind Workflow Engine.*"
            ctx["report"] = report
            run.final_output = report
            output = {"format": node.config.get("format", "markdown"), "length": len(report)}
            status_val = "completed"

        elif node.node_type == "end":
            if not run.final_output:
                run.final_output = str(ctx.get("report") or ctx.get("findings") or "Workflow completed.")
            run.status = "completed"
            run.completed_at = datetime.now(timezone.utc)
            output = {"message": "Workflow completed successfully."}
            status_val = "completed"
            db.add(
                WorkflowStep(
                    run_id=run.id,
                    node_key=node.node_key,
                    node_type=node.node_type,
                    label=node.label,
                    status=status_val,
                    output_data=output,
                    latency_ms=max(1, int((time.perf_counter() - step_start) * 1000)),
                )
            )
            run.context_state = ctx
            return
        else:
            output = {}
            status_val = "skipped"

        db.add(
            WorkflowStep(
                run_id=run.id,
                node_key=node.node_key,
                node_type=node.node_type,
                label=node.label,
                status=status_val,
                output_data=output,
                latency_ms=max(1, int((time.perf_counter() - step_start) * 1000)),
            )
        )
        run.context_state = ctx
        current_key = _next_node_key(edges, node.node_key, cond_result=cond_label)

    run.status = "completed"
    run.completed_at = datetime.now(timezone.utc)


async def start_run(
    db: Session,
    user: User,
    workflow_id: UUID,
    payload: StartWorkflowRunRequest,
) -> WorkflowRunResponse:
    stmt = (
        select(Workflow)
        .options(selectinload(Workflow.nodes), selectinload(Workflow.edges))
        .where(Workflow.id == workflow_id)
    )
    wf = db.scalar(stmt)
    if not wf:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Workflow not found.")
    require_workspace_access(db, wf.workspace_id, user, min_role=MemberRole.ANALYST)

    start_node = next((n for n in wf.nodes if n.node_type == "start"), wf.nodes[0] if wf.nodes else None)
    if not start_node:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Workflow has no nodes.")

    run = WorkflowRun(
        workflow_id=wf.id,
        organization_id=wf.organization_id,
        workspace_id=wf.workspace_id,
        triggered_by=user.id,
        input_payload=payload.model_dump(exclude_none=True),
        context_state={},
        status="running",
    )
    db.add(run)
    db.flush()

    await _execute_from_node(db, wf, run, start_node.node_key)
    db.commit()
    return get_run(db, user, run.id)


def get_run(db: Session, user: User, run_id: UUID) -> WorkflowRunResponse:
    stmt = (
        select(WorkflowRun)
        .options(selectinload(WorkflowRun.steps))
        .where(WorkflowRun.id == run_id)
    )
    run = db.scalar(stmt)
    if not run:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Workflow run not found.")
    require_workspace_access(db, run.workspace_id, user, min_role=MemberRole.VIEWER)
    return WorkflowRunResponse.model_validate(run)


def list_approvals(
    db: Session, user: User, workspace_id: UUID
) -> list[ApprovalRequestResponse]:
    require_workspace_access(db, workspace_id, user, min_role=MemberRole.VIEWER)
    stmt = (
        select(ApprovalRequest)
        .where(ApprovalRequest.workspace_id == workspace_id)
        .order_by(desc(ApprovalRequest.created_at))
    )
    return [ApprovalRequestResponse.model_validate(a) for a in db.scalars(stmt).all()]


async def decide_approval(
    db: Session,
    user: User,
    approval_id: UUID,
    payload: ApprovalDecisionRequest,
) -> ApprovalRequestResponse:
    approval = db.get(ApprovalRequest, approval_id)
    if not approval:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Approval request not found.")
    require_workspace_access(db, approval.workspace_id, user, min_role=MemberRole.ANALYST)
    if approval.status != "pending":
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Approval already decided.")

    approval.status = "approved" if payload.approved else "rejected"
    approval.decided_by = user.id
    approval.decision_note = payload.note
    approval.decided_at = datetime.now(timezone.utc)

    run = db.get(WorkflowRun, approval.workflow_run_id)
    if run:
        if not payload.approved:
            run.status = "rejected"
            run.completed_at = datetime.now(timezone.utc)
        else:
            stmt = (
                select(Workflow)
                .options(selectinload(Workflow.nodes), selectinload(Workflow.edges))
                .where(Workflow.id == run.workflow_id)
            )
            wf = db.scalar(stmt)
            if wf:
                next_key = _next_node_key(list(wf.edges), approval.node_key)
                if next_key:
                    await _execute_from_node(db, wf, run, next_key, skip_approval_key=approval.node_key)
                else:
                    run.status = "completed"
                    run.completed_at = datetime.now(timezone.utc)

    db.commit()
    db.refresh(approval)
    return ApprovalRequestResponse.model_validate(approval)
