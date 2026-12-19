import ast
from dataclasses import dataclass
import operator
import re
from typing import Any
from uuid import UUID

from sqlalchemy.orm import Session

from app.modules.knowledge import repository as kb_repo
from app.modules.rag.embeddings import embed_texts
from app.modules.rag.reranker import hybrid_rerank_score

_SAFE_OPS = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.FloorDiv: operator.floordiv,
    ast.Mod: operator.mod,
    ast.Pow: operator.pow,
    ast.USub: operator.neg,
    ast.UAdd: operator.pos,
}


def safe_calculate(expression: str) -> str:
    """Safely evaluate simple arithmetic expressions using Python AST (no eval)."""
    cleaned = expression.strip()
    if len(cleaned) > 120:
        raise ValueError("Expression too long.")

    def _eval(node: ast.AST) -> float:
        if isinstance(node, ast.Expression):
            return _eval(node.body)
        if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
            return float(node.value)
        if isinstance(node, ast.BinOp) and type(node.op) in _SAFE_OPS:
            left = _eval(node.left)
            right = _eval(node.right)
            if isinstance(node.op, ast.Pow) and abs(right) > 100:
                raise ValueError("Exponent too large.")
            return float(_SAFE_OPS[type(node.op)](left, right))
        if isinstance(node, ast.UnaryOp) and type(node.op) in _SAFE_OPS:
            return float(_SAFE_OPS[type(node.op)](_eval(node.operand)))
        raise ValueError("Unsupported syntax in math expression.")

    tree = ast.parse(cleaned, mode="eval")
    result = _eval(tree)
    return str(int(result)) if result.is_integer() else f"{result:.4f}"


@dataclass(frozen=True, slots=True)
class ToolDefinition:
    id: str
    name: str
    description: str
    sensitive: bool = False


TOOL_REGISTRY: dict[str, ToolDefinition] = {
    "list_documents": ToolDefinition(
        id="list_documents",
        name="List Documents",
        description="List indexed documents inside the agent's authorized workspace.",
        sensitive=False,
    ),
    "search_knowledge": ToolDefinition(
        id="search_knowledge",
        name="Search Knowledge Base",
        description="Perform tenant-isolated pgvector semantic search over workspace documents.",
        sensitive=False,
    ),
    "calculate": ToolDefinition(
        id="calculate",
        name="Safe Calculator",
        description="Evaluate arithmetic expressions safely via AST (no arbitrary code execution).",
        sensitive=False,
    ),
    "summarize_context": ToolDefinition(
        id="summarize_context",
        name="Summarize Context",
        description="Distill collected tool observations into concise key findings.",
        sensitive=False,
    ),
    "draft_report": ToolDefinition(
        id="draft_report",
        name="Draft Executive Report",
        description="Compile a formal report artifact (marked sensitive; triggers human approval when enabled).",
        sensitive=True,
    ),
}


def extract_math_expression(task: str) -> str | None:
    match = re.search(r"(\d+(?:\.\d+)?\s*[\+\-\*/]\s*\d+(?:\.\d+)?(?:\s*[\+\-\*/]\s*\d+(?:\.\d+)?)*)", task)
    return match.group(1).strip() if match else None


def execute_tool(
    tool_id: str,
    *,
    db: Session,
    organization_id: UUID,
    workspace_id: UUID,
    task_input: str,
    context_observations: list[str],
) -> dict[str, Any]:
    if tool_id == "list_documents":
        docs = kb_repo.list_workspace_documents(db, workspace_id)
        if not docs:
            return {"summary": "No documents are indexed in this workspace.", "count": 0, "items": []}
        items = [{"title": d.title, "filename": d.filename, "chunks": d.chunk_count} for d in docs[:10]]
        return {
            "summary": f"Found {len(docs)} document(s): " + ", ".join(d.filename for d in docs[:10]),
            "count": len(docs),
            "items": items,
        }

    if tool_id == "search_knowledge":
        vectors, emb_provider, _ = embed_texts([task_input])
        hits = kb_repo.search_workspace_chunks(
            db,
            organization_id=organization_id,
            workspace_id=workspace_id,
            query_embedding=vectors[0],
            candidate_limit=10,
        )
        ranked = sorted(
            [
                (hybrid_rerank_score(float(cos), task_input, chunk.content), chunk, doc)
                for chunk, doc, cos in hits
            ],
            key=lambda x: x[0],
            reverse=True,
        )[:3]
        if not ranked:
            return {"summary": "No matching knowledge chunks found.", "hits": []}
        formatted = [
            {
                "filename": doc.filename,
                "page": chunk.page_number,
                "score": score,
                "excerpt": chunk.content[:320],
            }
            for score, chunk, doc in ranked
        ]
        summary = " | ".join(f"{h['filename']} (score {h['score']:.2f}): {h['excerpt'][:140]}" for h in formatted)
        return {"summary": summary, "embedding_provider": emb_provider, "hits": formatted}

    if tool_id == "calculate":
        expr = extract_math_expression(task_input)
        if not expr:
            return {"summary": "No arithmetic expression detected in task.", "result": None}
        val = safe_calculate(expr)
        return {"summary": f"Calculated `{expr}` = {val}", "expression": expr, "result": val}

    if tool_id == "summarize_context":
        bullets = [obs[:200] for obs in context_observations if obs] or [task_input[:200]]
        return {
            "summary": "Key findings:\n" + "\n".join(f"- {b}" for b in bullets),
            "bullet_count": len(bullets),
        }

    if tool_id == "draft_report":
        body = "\n".join(f"- {obs}" for obs in context_observations if obs) or f"- Task: {task_input}"
        return {
            "summary": f"### Executive Report Draft\n\n**Objective:** {task_input}\n\n**Findings:**\n{body}\n\n*Status: Approved & finalized by OmniMind Agent Studio.*",
        }

    raise ValueError(f"Tool '{tool_id}' is not registered.")
