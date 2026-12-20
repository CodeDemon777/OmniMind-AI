# OmniMind AI — API Reference (`/api/v1`)

Interactive Swagger UI is served live at `http://127.0.0.1:8000/docs`. All protected routes accept either `Authorization: Bearer <access_token>` or `HttpOnly` cookies (with `X-CSRF-Token` on unsafe methods).

Total OpenAPI paths: **71**.

- **Health:** `GET /`, `GET /api/v1/health`, `GET /api/v1/health/ready`
- **Authentication:** `POST /auth/register`, `POST /auth/login`, `POST /auth/refresh`, `POST /auth/logout`, `GET/PATCH /auth/me`, `POST /auth/change-password`, `GET/POST /auth/api-keys`, `DELETE /auth/api-keys/{key_id}`
- **Organizations:** `GET/POST /organizations`, `GET/PATCH /organizations/{org_id}`, `GET/POST /organizations/{org_id}/members`, `PATCH/DELETE /organizations/{org_id}/members/{member_id}`, `GET /organizations/{org_id}/audit-logs`
- **Workspaces:** `POST/GET /workspaces`, `GET/PATCH /workspaces/{workspace_id}`, `GET/POST /workspaces/{workspace_id}/members`, `DELETE /workspaces/{workspace_id}/members/{member_id}`
- **LLM Gateway & Models:** `GET /models/providers`, `GET /models`
- **AI Chat:** `POST/GET /chat/conversations`, `GET/PATCH/DELETE /chat/conversations/{conversation_id}`, `POST /chat/conversations/{conversation_id}/messages`, `POST /chat/conversations/{conversation_id}/stream` (SSE), `GET /chat/usage`
- **Documents & RAG:** `POST/GET /documents`, `GET/DELETE /documents/{document_id}`, `GET /knowledge/info`, `POST /knowledge/search`, `POST /knowledge/query`
- **Prompt Studio:** `POST/GET /prompts`, `GET/DELETE /prompts/{template_id}`, `POST /prompts/{template_id}/versions`, `POST /prompts/{template_id}/test`, `POST /prompts/{template_id}/compare`, `PATCH /prompts/runs/{run_id}/score`
- **Agent Studio:** `GET /agents/tools`, `POST/GET /agents`, `GET/PATCH/DELETE /agents/{agent_id}`, `POST /agents/{agent_id}/runs`, `GET /agents/runs/{run_id}`, `POST /agents/runs/{run_id}/approve`
- **Workflows:** `GET /workflows/templates`, `POST/GET /workflows`, `POST /workflows/from-template`, `GET/DELETE /workflows/{workflow_id}`, `POST /workflows/{workflow_id}/runs`, `GET /workflows/runs/{run_id}`, `GET /workflows/approvals`, `POST /workflows/approvals/{approval_id}/decide`
- **Dataset Intelligence:** `POST/GET /datasets`, `GET/DELETE /datasets/{dataset_id}`, `POST /datasets/{dataset_id}/clean`, `GET /datasets/{dataset_id}/export`, `POST /datasets/{dataset_id}/ask`
- **Multimodal AI:** `GET /multimodal/capabilities`, `GET /multimodal/jobs`, `POST /multimodal/image/inspect`, `POST /multimodal/audio/transcribe`, `POST /multimodal/tts`
- **Model Lab:** `GET /training/notebooks`, `POST/GET /training/jobs`, `PATCH/DELETE /training/jobs/{job_id}`, `POST/GET /training/models`, `DELETE /training/models/{model_id}`
- **Evaluations:** `POST/GET /evaluations`, `DELETE /evaluations/{eval_id}`
- **Monitoring:** `GET /monitoring/usage`, `GET /monitoring/health`
- **AI Engine (Harness / Verify / Optimize / RSI):** `POST /engine/harness/run`, `GET /engine/optimization/overview`, `DELETE /engine/optimization/cache`, `GET /engine/rsi/overview`, `POST /engine/rsi/experiences/{id}/feedback`, `POST /engine/rsi/prompts/evolve`, `POST /engine/rsi/prompts/{version_id}/promote`, `POST /engine/rsi/prompts/{task_type}/rollback`, `POST /engine/rsi/benchmarks/run`
- **Desktop Agent (Rashy — dry-run only):** `GET /rashy/status`, `GET /rashy/doctor`, `POST /rashy/dry-run`, `GET /rashy/notes`, `POST /rashy/notes`, `DELETE /rashy/notes/{app_name}`
