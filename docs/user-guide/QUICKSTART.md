# OmniMind AI — Quickstart Guide

## 1. Start Infrastructure
```powershell
docker compose -f infrastructure/docker-compose.yml up -d
```

## 2. Start Backend (FastAPI)
```powershell
cd backend
.\.venv\Scripts\alembic.exe upgrade head
.\.venv\Scripts\uvicorn.exe app.main:app --host 127.0.0.1 --port 8000
```

## 3. Start Frontend (Next.js)
```powershell
cd frontend
npm run dev
```

## 4. Walk Through the End-to-End Flow
1. Open `http://localhost:3000/register` and create your account.
2. Go to **Settings & RBAC** (`/settings`) to create an Organization and Workspace.
3. Explore **AI Chat** (`/chat`), **Knowledge & RAG** (`/knowledge`), **Prompt Studio** (`/prompts`), **Agent Studio** (`/agents`), **Workflows** (`/workflows`), **Datasets** (`/datasets`), **Multimodal AI** (`/multimodal`), **Model Lab** (`/models`), **Evaluations** (`/evaluations`), and **Monitoring** (`/monitoring`).

## 5. Connect a Real Open-Weight LLM (Optional)
- **Local Ollama (CPU-first, 16 GB RAM recommended setup):**
  ```powershell
  ollama pull qwen3:4b
  ollama pull nomic-embed-text
  ollama list
  ollama show qwen3:4b   # verify actual quantization level (e.g. Q4_K_M)
  ```
  Then set in `backend/.env`:
  ```env
  DEFAULT_LLM_PROVIDER="ollama"
  DEFAULT_LLM_MODEL="qwen3:4b"
  OLLAMA_BASE_URL="http://localhost:11434"
  OLLAMA_DEFAULT_MODEL="qwen3:4b"
  OLLAMA_NUM_CTX=4096
  EMBEDDING_PROVIDER="auto"
  OLLAMA_EMBEDDING_MODEL="nomic-embed-text"
  LLM_REQUEST_TIMEOUT_SECONDS=120
  ```
  Restart the backend — OmniMind auto-detects installed models (including their quantization level) and uses `nomic-embed-text` for RAG embeddings. Compare `Q5_K_M` later if desired.
- **Hugging Face / Custom OpenAI-compatible API:** set `HF_API_TOKEN` or `OPTIONAL_API_BASE_URL` / `OPTIONAL_API_KEY` / `OPTIONAL_API_MODEL` in `backend/.env`.
