# OmniMind AI

Enterprise Intelligence & Autonomous AI Platform — built locally with open-source technologies and a ₹0-cost development workflow.

## Architecture

OmniMind AI follows a **modular-monolith** architecture:

- **`frontend/`** — Next.js (App Router, TypeScript, Tailwind CSS) enterprise dashboard
- **`backend/`** — FastAPI modular API (`/api/v1`), SQLAlchemy 2.0, PostgreSQL + pgvector, Redis
- **`ai/`** — Training scripts, notebooks (Colab/Kaggle), embeddings, fine-tuning, evaluation, and model cards
- **`infrastructure/`** — Docker Compose stack (PostgreSQL + pgvector, Redis) and init scripts
- **`docs/`** — Architecture, API, database, testing, and user documentation

## Phase Status

- [x] **Phase 1 — Foundation & Environment** (Scaffold, FastAPI, Next.js, Docker PostgreSQL + pgvector, Redis, health endpoints, Pytest, initial Git commit)
- [x] **Phase 2 — Authentication & Multi-Tenancy** (Argon2id, JWT access/refresh rotation, HttpOnly cookies + CSRF, Alembic migrations, organizations, workspaces, RBAC, API keys, audit logs, protected Next.js routes)
- [x] **Phase 3 — LLM Gateway & AI Chat** (Pluggable provider adapters: Ollama, Hugging Face Inference, OpenAI-compatible API, Local Dev Simulator; SSE streaming, conversation history, token/latency usage tracking, AI Chat UI)
- [x] **Phase 4 — Knowledge Intelligence & RAG** (PDF/DOCX/TXT/MD upload & extraction, overlapping chunking, pluggable 384-dim embeddings with `pgvector` HNSW index, hybrid reranking, tenant-isolated search & cited Q&A, `/knowledge` UI)
- [x] **Phase 5 — Prompt Engineering Studio** (Reusable templates, `{{variable}}` auto-extraction, immutable version history, test playground, side-by-side version comparison, evaluation scoring, `/prompts` UI)
- [x] **Phase 6 — AI Agent Studio** (Allowlisted safe tools including `pgvector` search & AST calculator, state-graph orchestrator with `max_steps` guardrails, human-in-the-loop approval gate, execution trace logs, `/agents` UI)
- [x] **Phase 7 — Workflow Automation** (Directed DAG workflow templates, conditional branching, persistent `workflow_steps`, workspace human approval queue with resume-on-approve, report export, `/workflows` UI)
- [x] **Phase 8 — Dataset Intelligence** (CSV/XLSX upload, schema inference, missing-value/duplicate/outlier profiling, Pearson correlation matrix, safe cleaning & CSV export, AI dataset Q&A, `/datasets` UI)
- [x] **Phase 9 — Multimodal AI** (Modular capability probes for Image Inspector, Tesseract OCR, Whisper STT, Piper TTS with graceful degradation when optional engines are absent, `/multimodal` UI)
- [x] **Phase 10 — Model Training & Fine-Tuning (Model Lab)** (Training job tracker, Model Registry with license & model card fields, Colab DistilBERT & Kaggle QLoRA notebooks, classical ML baseline script, `/models` UI)
- [x] **Phase 11 — Evaluation & LLMOps** (Measured RAG/model evaluations for relevance/faithfulness/retrieval/latency/error rate, live LLMOps telemetry dashboard, `/evaluations` & `/monitoring` UI)
- [x] **Phase 12 — Security, Integration & Final Release** (Security response headers, full regression test suite, architecture & quickstart docs, clean Git history across all 12 milestones)
- [x] **Core Engine Upgrade — 5-Layer Reliability, Optimization & RSI** (Model-agnostic AI Harness with guardrails/router/JSON Schema/retry, Hallucination & Citation verification integrated into RAG, Quantization/KV-cache/Semantic Cache optimization, RSI experience/evolution/rollback & benchmark suites, `/engine` Engine Lab UI)
- [x] **Optional Desktop Agent Extension — `eniyos/rashy` (MIT)** (Installed in isolated `integrations/rashy/.venv`, exposed via safe `--dry-run --no-tap` `/api/v1/rashy/*` endpoints with Harness guardrails & `/rashy` UI; reproducible setup via `infrastructure/scripts/install-rashy.ps1`)

## Local Development Setup (Windows)

### Prerequisites

- Python 3.12+
- Node.js 20+ & npm
- Docker Desktop (running)
- Git

### 1. Start Infrastructure (PostgreSQL + pgvector & Redis)

```powershell
docker compose -f infrastructure/docker-compose.yml up -d
```

> **Note:** Docker PostgreSQL (`pgvector/pgvector:pg16`) is mapped to host port **`5433`** to avoid colliding with any local Windows PostgreSQL service on `5432`. Redis is mapped to host port **`6379`**.

Verify containers:

```powershell
docker compose -f infrastructure/docker-compose.yml ps
```

### 2. Configure & Start Backend (FastAPI)

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\pip install -r requirements.txt
Copy-Item .env.example .env
.\.venv\Scripts\uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

Endpoints:
- API Docs (Swagger): `http://localhost:8000/docs`
- Root Info: `http://localhost:8000/`
- Liveness: `http://localhost:8000/api/v1/health`
- Readiness (PostgreSQL + pgvector + Redis): `http://localhost:8000/api/v1/health/ready`

### 3. Run Backend Tests

```powershell
cd backend
.\.venv\Scripts\pytest -v
```

### 4. Start Frontend (Next.js)

```powershell
cd frontend
npm install
Copy-Item .env.example .env.local
npm run dev
```

Open `http://localhost:3000`.

## License & Cost Strategy

All core infrastructure and frameworks are free and open-source. Open-weight models (Qwen, Gemma, Llama, SmolLM, BGE, etc.) must be checked for license compatibility before commercial redistribution.
