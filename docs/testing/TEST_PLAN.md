# OmniMind AI — Testing & Verification Guide

## 1. Automated Backend Suite (`Pytest`)

```powershell
cd backend
.\.venv\Scripts\pytest.exe -v
```

Coverage across `backend/tests/`:
- `test_health.py` — root, liveness, DB/`pgvector`/Redis readiness, OpenAPI schema
- `test_auth_multitenancy.py` — Argon2id hashing, role-injection blocking, refresh rotation & reuse family revocation, cookie+CSRF enforcement, cross-tenant RBAC isolation, API key secrecy, audit logs
- `test_rate_limit.py` — auth rate limiter enforcement & `Retry-After`
- `test_llm_and_chat.py` — provider registry, conversation CRUD, non-streaming & SSE streaming, `503` unconfigured provider error handling, usage aggregation
- `test_knowledge_and_rag.py` — MD/DOCX ingestion, `.exe` rejection, `pgvector` search ranking, hybrid reranking, cited RAG Q&A, zero cross-tenant leakage, viewer RBAC
- `test_prompts.py` — `{{variable}}` extraction, immutable versioning, playground, side-by-side comparison, evaluation scoring
- `test_agents.py` — safe AST calculator (blocks `__import__`), disallowed tool rejection, human-in-the-loop pause/approve/resume flow
- `test_workflows.py` — DAG template instantiation, conditional branching, workspace approval queue pause/resume, Markdown export
- `test_datasets.py` — CSV profiling, duplicates, Pearson correlations, cleaning, CSV export, AI insights
- `test_multimodal.py` — capability probes, PNG header inspection, graceful OCR/STT/TTS fallbacks
- `test_training.py` — notebook listing, training job lifecycle, model registry
- `test_evaluations_monitoring.py` — measured RAG evals, monitoring telemetry, security response headers
- `test_engine_layers.py` — AI Harness (guardrails, classifier, structured output, retry, orchestrator), hallucination detection/citations/CoVe, optimization (KV tuning, quantization, semantic cache, RAM/tok/s), RSI loop & benchmarks
- `test_engine_api.py` — `/api/v1/engine/*` authentication (`401`), workspace RBAC (`viewer` `403` on mutations), full harness/cache/feedback/evolve/promote/rollback/benchmark lifecycle
- `test_chat_guardrails.py` — AI Chat guardrails default passthrough, prompt-injection `400` blocking, PII redaction
- `test_ollama_provider.py` — quantization level reporting, `num_ctx=4096` payload tuning, native JSON Schema `format` forwarding
- `test_rashy_integration.py` — dry-run output parser, `/api/v1/rashy/*` auth/RBAC, disallowed provider & prompt-injection blocking, live `fake:demo` dry-run

## 2. Live 12-Phase End-to-End Smoke Test

With Docker, FastAPI (`:8000`), and Next.js (`:3000`) running:

```powershell
.\backend\.venv\Scripts\python.exe infrastructure/scripts/smoke_test_e2e.py
```

## 3. Frontend Typecheck & Production Build

```powershell
cd frontend
npm run typecheck
npm run build
```
