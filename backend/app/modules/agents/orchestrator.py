from datetime import datetime, timezone
import time
from typing import Any
from uuid import UUID

from sqlalchemy.orm import Session

from app.modules.agents.tools import TOOL_REGISTRY, execute_tool, extract_math_expression
from app.modules.llm.base import ChatMessage, LLMProviderError
from app.modules.llm.service import generate_completion


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _plan_steps(task_input: str, allowed_tools: list[str], max_steps: int) -> list[str]:
    """Deterministic LangGraph-style planner selecting only allowlisted tools within max_steps."""
    lower = task_input.lower()
    planned: list[str] = []

    if "list_documents" in allowed_tools and any(k in lower for k in ("document", "file", "list", "knowledge", "report", "policy")):
        planned.append("list_documents")
    if "search_knowledge" in allowed_tools and any(k in lower for k in ("search", "find", "what", "how", "policy", "refund", "report", "analyze", "summary", "summarize", "explain")):
        planned.append("search_knowledge")
    if "calculate" in allowed_tools and extract_math_expression(task_input):
        planned.append("calculate")
    if "summarize_context" in allowed_tools and (planned or "summarize" in lower or "summary" in lower):
        planned.append("summarize_context")
    if "draft_report" in allowed_tools and any(k in lower for k in ("report", "draft", "executive", "proposal", "export")):
        planned.append("draft_report")

    if not planned and "search_knowledge" in allowed_tools:
        planned.append("search_knowledge")

    # Enforce strict step ceiling (reserve 1 step for synthesis)
    limit = max(1, max_steps - 1) if max_steps > 1 else 1
    return planned[:limit]


async def run_agent_graph(
    *,
    db: Session,
    organization_id: UUID,
    workspace_id: UUID,
    agent_name: str,
    system_instructions: str,
    provider: str,
    model: str,
    allowed_tools: list[str],
    max_steps: int,
    require_approval: bool,
    task_input: str,
    resume_from_logs: list[dict[str, Any]] | None = None,
    approved_action: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """
    Execute an agent workflow using an explicit state-graph lifecycle:
      plan -> tool_permission_check -> execute_tool / approval_gate -> synthesize -> complete
    """
    start = time.perf_counter()
    logs: list[dict[str, Any]] = list(resume_from_logs or [])
    observations: list[str] = [
        str(entry.get("output", {}).get("summary", ""))
        for entry in logs
        if entry.get("node") == "tool_execution" and entry.get("output", {}).get("summary")
    ]
    steps_executed = sum(1 for entry in logs if entry.get("node") in ("plan", "tool_execution", "synthesize"))

    if approved_action:
        # Resume after human approval of a sensitive tool
        tool_id = str(approved_action["tool_id"])
        logs.append(
            {
                "node": "approval_gate",
                "status": "approved",
                "detail": f"Human approved execution of sensitive tool '{tool_id}'.",
                "timestamp": _now_iso(),
            }
        )
        result = execute_tool(
            tool_id,
            db=db,
            organization_id=organization_id,
            workspace_id=workspace_id,
            task_input=task_input,
            context_observations=observations,
        )
        observations.append(result.get("summary", ""))
        steps_executed += 1
        logs.append(
            {
                "node": "tool_execution",
                "tool": tool_id,
                "status": "completed",
                "output": result,
                "timestamp": _now_iso(),
            }
        )
    else:
        planned_tools = _plan_steps(task_input, allowed_tools, max_steps)
        steps_executed += 1
        logs.append(
            {
                "node": "plan",
                "status": "completed",
                "planned_tools": planned_tools,
                "detail": f"Agent '{agent_name}' planned {len(planned_tools)} tool step(s).",
                "timestamp": _now_iso(),
            }
        )

        for tool_id in planned_tools:
            if steps_executed >= max_steps:
                logs.append(
                    {
                        "node": "guardrail",
                        "status": "max_steps_reached",
                        "detail": f"Stopped before '{tool_id}' due to max_steps={max_steps}.",
                        "timestamp": _now_iso(),
                    }
                )
                break

            tool_def = TOOL_REGISTRY.get(tool_id)
            if not tool_def or tool_id not in allowed_tools:
                logs.append(
                    {
                        "node": "tool_permission_check",
                        "tool": tool_id,
                        "status": "denied",
                        "detail": f"Tool '{tool_id}' is not in the agent allowlist.",
                        "timestamp": _now_iso(),
                    }
                )
                continue

            if tool_def.sensitive and require_approval:
                logs.append(
                    {
                        "node": "approval_gate",
                        "tool": tool_id,
                        "status": "awaiting_approval",
                        "detail": f"Paused for human approval before running sensitive tool '{tool_def.name}'.",
                        "timestamp": _now_iso(),
                    }
                )
                return {
                    "status": "awaiting_approval",
                    "steps_executed": steps_executed,
                    "execution_logs": logs,
                    "pending_action": {
                        "tool_id": tool_id,
                        "tool_name": tool_def.name,
                        "reason": tool_def.description,
                    },
                    "final_output": None,
                    "error_message": None,
                    "latency_ms": max(1, int((time.perf_counter() - start) * 1000)),
                }

            result = execute_tool(
                tool_id,
                db=db,
                organization_id=organization_id,
                workspace_id=workspace_id,
                task_input=task_input,
                context_observations=observations,
            )
            observations.append(result.get("summary", ""))
            steps_executed += 1
            logs.append(
                {
                    "node": "tool_execution",
                    "tool": tool_id,
                    "status": "completed",
                    "output": result,
                    "timestamp": _now_iso(),
                }
            )

    # Synthesize final answer via LLM Gateway
    obs_text = "\n".join(f"- {obs}" for obs in observations if obs) or "No tool observations collected."
    synth_prompt = (
        f"Agent Role: {agent_name}\n"
        f"Task: {task_input}\n\n"
        f"Tool Observations:\n{obs_text}\n\n"
        "Provide a clear, concise final response based on these observations."
    )
    sys_msg = system_instructions.strip() or f"You are {agent_name}, an enterprise AI agent."
    try:
        llm_res = await generate_completion(
            provider,
            model,
            [
                ChatMessage(role="system", content=sys_msg),
                ChatMessage(role="user", content=synth_prompt),
            ],
            temperature=0.2,
            max_tokens=1024,
        )
        if llm_res.provider == "simulator":
            final_output = (
                f"**{agent_name}** completed {steps_executed} step(s).\n\n"
                f"**Observations:**\n{obs_text}\n\n"
                f"*Synthesized with Local Dev Simulator (`{llm_res.model}`).*"
            )
        else:
            final_output = llm_res.content
        logs.append(
            {
                "node": "synthesize",
                "status": "completed",
                "provider": llm_res.provider,
                "model": llm_res.model,
                "timestamp": _now_iso(),
            }
        )
        steps_executed += 1
        return {
            "status": "completed",
            "steps_executed": steps_executed,
            "execution_logs": logs,
            "pending_action": None,
            "final_output": final_output,
            "error_message": None,
            "latency_ms": max(1, int((time.perf_counter() - start) * 1000)),
        }
    except LLMProviderError as exc:
        logs.append(
            {
                "node": "synthesize",
                "status": "error",
                "detail": str(exc),
                "timestamp": _now_iso(),
            }
        )
        return {
            "status": "failed",
            "steps_executed": steps_executed,
            "execution_logs": logs,
            "pending_action": None,
            "final_output": None,
            "error_message": str(exc),
            "latency_ms": max(1, int((time.perf_counter() - start) * 1000)),
        }
