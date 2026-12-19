# OmniMind AI — Database Schema (`PostgreSQL 16 + pgvector`)

Total live relations: **34** (33 application tables + `alembic_version`). All tenant-owned records are strictly scoped by `organization_id` and `workspace_id`.

| Domain | Tables | Key Features |
|---|---|---|
| Auth & Security | `users`, `refresh_tokens`, `api_keys`, `audit_logs` | Argon2id password hashes, SHA-256 hashed rotating refresh tokens & API keys, event audit trail |
| Multi-Tenancy | `organizations`, `organization_members`, `workspaces`, `workspace_members` | Role-based access (`org_admin`, `analyst`, `viewer`) + platform `is_super_admin` |
| AI Chat & Usage | `conversations`, `messages`, `llm_usage_logs` | Conversation history, token/latency tracking, error logging |
| Knowledge & RAG | `documents`, `document_versions`, `document_chunks`, `ingestion_jobs`, `document_permissions`, `message_sources` | `Vector(384)` column with `HNSW` cosine index (`ix_doc_chunks_embedding_hnsw`) |
| Prompt Studio | `prompt_templates`, `prompt_versions`, `prompt_test_runs` | Immutable versions, `{{variable}}` extraction, eval scores |
| Agent Studio | `agents`, `agent_runs` | Allowlisted tools, step traces, human-in-the-loop approval state |
| Workflows | `workflows`, `workflow_nodes`, `workflow_edges`, `workflow_runs`, `workflow_steps`, `approval_requests` | DAG node/edge persistence, conditional branching, workspace approval queue |
| Datasets | `datasets` | Schema profile JSONB, missing/duplicate/outlier metrics, cleaned CSV path |
| Multimodal | `multimodal_jobs` | Image metadata, OCR, STT, TTS job log |
| Model Lab | `training_jobs`, `registered_models` | Colab/Kaggle/local experiment tracking, model registry & licenses |
| LLMOps | `evaluation_runs` | Measured relevance, faithfulness, retrieval precision, latency, error rate |

## Applying Migrations

```powershell
cd backend
.\.venv\Scripts\alembic.exe upgrade head
```

## Extensions Enabled (`infrastructure/scripts/init-pgvector.sql`)

- `vector` (`1.0.0`)
- `uuid-ossp` (`1.1`)
