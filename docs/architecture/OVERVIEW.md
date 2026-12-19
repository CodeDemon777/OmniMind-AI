# OmniMind AI — Architecture Overview

OmniMind AI is implemented as a **modular-monolith** enterprise AI platform using free, open-source technologies.

## Core Layers

1. **Frontend (`frontend/`)** — Next.js 15 (App Router, TypeScript, Tailwind CSS) with a same-origin `/api/v1/:path*` rewrite proxy to FastAPI.
2. **Backend (`backend/app/`)** — FastAPI modular routers under `/api/v1` with SQLAlchemy 2.0, Alembic migrations, PostgreSQL 16 + `pgvector` (HNSW cosine index), and Redis.
3. **AI Workspace (`ai/`)** — Reproducible Google Colab and Kaggle fine-tuning notebooks, classical ML baseline script, and Model Card template.
4. **Infrastructure (`infrastructure/`)** — Docker Compose stack (`pgvector/pgvector:pg16` on `:5433`, `redis:7-alpine` on `:6379`).

## Security Controls

- Argon2id password hashing (`argon2-cffi`).
- Short-lived JWT access tokens + rotating SHA-256-hashed refresh tokens with reuse-detection family revocation.
- `HttpOnly`, `SameSite=Lax` cookies with double-submit `X-CSRF-Token` validation on unsafe cookie-authenticated requests.
- Strict tenant isolation (`organization_id` + `workspace_id`) enforced on every protected resource and SQL query (including `pgvector` retrieval).
- Safe allowlisted agent tools (no arbitrary shell execution; AST-based calculator).
- Human-in-the-loop approval gates for sensitive agent actions and workflow report exports.
- Security response headers (`X-Content-Type-Options`, `X-Frame-Options`, `Referrer-Policy`, `Permissions-Policy`).
