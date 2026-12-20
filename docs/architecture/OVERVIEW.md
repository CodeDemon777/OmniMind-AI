# OmniMind AI — Architecture Overview

OmniMind AI is implemented as a **modular-monolith** enterprise AI platform using free, open-source technologies.

## Core Layers

1. **Frontend (`frontend/`)** — Next.js 15 (App Router, TypeScript, Tailwind CSS) with a same-origin `/api/v1/:path*` rewrite proxy to FastAPI.
2. **Backend (`backend/app/`)** — FastAPI modular routers under `/api/v1` with SQLAlchemy 2.0, Alembic migrations, PostgreSQL 16 + `pgvector` (HNSW cosine index), and Redis.
3. **AI Workspace (`ai/`)** — Reproducible Google Colab and Kaggle fine-tuning notebooks, classical ML baseline script, and Model Card template.
4. **Infrastructure (`infrastructure/`)** — Docker Compose stack (`pgvector/pgvector:pg16` on `:5433`, `redis:7-alpine` on `:6379`) plus demo seed and benchmark CLI scripts.

## 5-Layer Reliability & Optimization Engine

All LLM execution can run through model-agnostic engine layers exposed under `/api/v1/engine/*` and the **Engine Lab** UI (`/engine`):

1. **AI Harness Engine (`backend/app/harness/`)** — Input/output guardrails, task classification, model-agnostic routing, RSI-versioned prompt construction, Pydantic/JSON Schema extraction (with native Ollama `format` support), and feedback-aware retries.
2. **Hallucination Prevention (`backend/app/hallucination/`)** — Atomic claim extraction, inline citation ID validation, lexical/numeric grounding checks, and bounded Chain-of-Verification (`CoVe`). Also runs automatically on every `POST /api/v1/knowledge/query` RAG response. Same-model CoVe checks explicitly report `independent_verification: false`.
3. **Inference Optimization (`backend/app/optimization/`)** — Ollama `/api/tags` quantization inspection (`Q4_K_M` baseline), task-tuned KV-cache/decoding configs (`num_ctx`, `num_predict`, `temperature`, `keep_alive`), SQLite-backed cosine semantic cache (`backend/data/omnimind_engine.db`, hallucination-gated), and host RAM / tokens-per-second telemetry.
4. **LLM Execution (`backend/app/modules/llm/`)** — Interchangeable provider adapters (`ollama`, `huggingface`, `openai_compatible`, `simulator`).
5. **RSI & Benchmarks (`backend/app/rsi/`, `benchmarks/`)** — Experience collection, failure pattern analysis, candidate prompt evolution, promote/rollback version management, and measured `factual` / `coding` / `reasoning` benchmark suites (`infrastructure/scripts/run_engine_benchmark.py`).

## Security Controls

- Argon2id password hashing (`argon2-cffi`).
- Short-lived JWT access tokens + rotating SHA-256-hashed refresh tokens with reuse-detection family revocation.
- `HttpOnly`, `SameSite=Lax` cookies with double-submit `X-CSRF-Token` validation on unsafe cookie-authenticated requests.
- Strict tenant isolation (`organization_id` + `workspace_id`) enforced on every protected resource and SQL query (including `pgvector` retrieval).
- Safe allowlisted agent tools (no arbitrary shell execution; AST-based calculator).
- Human-in-the-loop approval gates for sensitive agent actions and workflow report exports.
- Security response headers (`X-Content-Type-Options`, `X-Frame-Options`, `Referrer-Policy`, `Permissions-Policy`).
