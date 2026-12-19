from typing import Any

WORKFLOW_TEMPLATES: dict[str, dict[str, Any]] = {
    "enterprise_report_pipeline": {
        "id": "enterprise_report_pipeline",
        "name": "Enterprise Report Generation",
        "description": (
            "Search authorized workspace documents, synthesize findings with AI, "
            "branch on context availability, pause for human approval, and export a final report."
        ),
        "nodes": [
            {"node_key": "start", "node_type": "start", "label": "Start", "config": {}, "position_index": 0},
            {"node_key": "search", "node_type": "kb_search", "label": "Retrieve Workspace Knowledge", "config": {"top_k": 3}, "position_index": 1},
            {"node_key": "generate", "node_type": "llm_generate", "label": "Generate Findings", "config": {"provider": "simulator", "model": "omnimind-sim-v1"}, "position_index": 2},
            {"node_key": "check", "node_type": "condition", "label": "Check Sources Found", "config": {"check": "has_sources"}, "position_index": 3},
            {"node_key": "approve", "node_type": "approval", "label": "Human Review & Approval", "config": {"title": "Approve Executive Report Export"}, "position_index": 4},
            {"node_key": "export", "node_type": "report_export", "label": "Export Final Report", "config": {"format": "markdown"}, "position_index": 5},
            {"node_key": "end", "node_type": "end", "label": "Complete", "config": {}, "position_index": 6},
        ],
        "edges": [
            {"source_key": "start", "target_key": "search", "condition_label": None},
            {"source_key": "search", "target_key": "generate", "condition_label": None},
            {"source_key": "generate", "target_key": "check", "condition_label": None},
            {"source_key": "check", "target_key": "approve", "condition_label": "true"},
            {"source_key": "check", "target_key": "approve", "condition_label": "false"},
            {"source_key": "approve", "target_key": "export", "condition_label": None},
            {"source_key": "export", "target_key": "end", "condition_label": None},
        ],
    },
    "knowledge_qa_review": {
        "id": "knowledge_qa_review",
        "name": "Automated Knowledge Q&A",
        "description": "Retrieve matching chunks from pgvector and generate a concise cited briefing without blocking on approval.",
        "nodes": [
            {"node_key": "start", "node_type": "start", "label": "Start", "config": {}, "position_index": 0},
            {"node_key": "search", "node_type": "kb_search", "label": "Semantic Search", "config": {"top_k": 4}, "position_index": 1},
            {"node_key": "generate", "node_type": "llm_generate", "label": "Draft Cited Briefing", "config": {"provider": "simulator", "model": "omnimind-sim-v1"}, "position_index": 2},
            {"node_key": "end", "node_type": "end", "label": "Complete", "config": {}, "position_index": 3},
        ],
        "edges": [
            {"source_key": "start", "target_key": "search", "condition_label": None},
            {"source_key": "search", "target_key": "generate", "condition_label": None},
            {"source_key": "generate", "target_key": "end", "condition_label": None},
        ],
    },
}
