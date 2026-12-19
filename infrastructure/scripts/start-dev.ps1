# OmniMind AI — Windows One-Command Development Launcher
# Starts Docker (Postgres + pgvector + Redis), applies Alembic migrations,
# and opens FastAPI (:8000) and Next.js (:3000) in separate PowerShell windows.

$Root = Split-Path -Parent (Split-Path -Parent $PSScriptRoot)

Write-Host "1/4 Starting PostgreSQL (pgvector) & Redis via Docker Compose..." -ForegroundColor Cyan
docker compose -f "$Root\infrastructure\docker-compose.yml" up -d
if ($LASTEXITCODE -ne 0) { throw "Docker Compose failed. Ensure Docker Desktop is running." }

Write-Host "2/4 Applying Alembic database migrations..." -ForegroundColor Cyan
Push-Location "$Root\backend"
.\.venv\Scripts\alembic.exe upgrade head
Pop-Location

Write-Host "3/4 Starting FastAPI backend on http://127.0.0.1:8000 ..." -ForegroundColor Cyan
Start-Process powershell -ArgumentList "-NoExit", "-Command", "cd '$Root\backend'; .\.venv\Scripts\uvicorn.exe app.main:app --reload --host 127.0.0.1 --port 8000"

Write-Host "4/4 Starting Next.js frontend on http://localhost:3000 ..." -ForegroundColor Cyan
Start-Process powershell -ArgumentList "-NoExit", "-Command", "cd '$Root\frontend'; npm run dev"

Write-Host "`nOmniMind AI is starting! Open http://localhost:3000" -ForegroundColor Green
