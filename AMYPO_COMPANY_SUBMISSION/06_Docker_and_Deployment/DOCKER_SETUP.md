# AMYPO Docker Setup Guide (Windows + Docker Desktop + Host Ollama)

This guide runs the AMYPO **FastAPI backend** and **React/Vite production frontend** in Docker Compose while keeping your existing **SQLite database**, **ChromaDB vectors**, and **Windows Ollama** (`qwen3:4b` + `nomic-embed-text:latest`) intact.

## Architecture

| Component | Location | URL / Port |
| --- | --- | --- |
| Frontend (Nginx serving built React app) | Docker (`frontend`) | `http://localhost:8080` |
| Backend (FastAPI / Uvicorn) | Docker (`api`) | `http://localhost:8000` (proxied at `/api/` by Nginx) |
| Ollama (`qwen3:4b`, `nomic-embed-text:latest`) | Windows Host | `http://host.docker.internal:11434` (from inside `api`) |
| SQLite + WAL + ChromaDB + Knowledge Base | Host `./data` bind-mounted to `/app/data` | Preserved in place |

## Important Safety Rules

- **Do NOT run `docker compose down -v`**, `docker volume prune`, or `docker system prune`.
- **Stop any local `uvicorn` / `vite` processes before starting Docker**, so two processes do not contend for port `8000` or `data/amigo.db-wal`.
- The backend bind-mounts `./data:/app/data` so your existing `amigo.db`, `amigo.db-wal`, `amigo.db-shm`, `chroma/`, and `fine_tuning_dataset.jsonl` are preserved directly on disk.
- `./data/knowledge_base` is mounted read-only (`:ro`) so source Markdown documents cannot be overwritten by the container.

## 1. Optional Pre-Flight Backup (Recommended)

```powershell
Set-Location C:\amypo\amypo-ps8-ps-2-main
.\.venv\Scripts\python.exe scripts\backup_db.py
```

## 2. Check / Stop Existing Local Servers

If `uvicorn` (port `8000`) or `vite` (port `5173`) is running, close those PowerShell windows (or press `Ctrl+C` in each) before starting Docker:

```powershell
Get-NetTCPConnection -LocalPort 8000,5173,8080 -ErrorAction SilentlyContinue |
  Select-Object LocalAddress, LocalPort, State, OwningProcess
```

## 3. Ensure Windows Ollama Is Reachable From Containers

By default Ollama on Windows listens on `127.0.0.1:11434`. Docker Desktop often bridges `host.docker.internal:11434` automatically; test it after starting the stack (step 5).

If the container reports `llm_status: "unavailable"` or `embedding_status: "unavailable"`, set `OLLAMA_HOST` on Windows and restart Ollama:

```powershell
[Environment]::SetEnvironmentVariable("OLLAMA_HOST", "0.0.0.0:11434", "User")
# Then quit Ollama from the system tray and relaunch it.
```

*(Note: Allow port 11434 only from Docker/local subnet in Windows Firewall if prompted — avoid exposing it to public networks.)*

## 4. Validate, Build, and Start

```powershell
Set-Location C:\amypo\amypo-ps8-ps-2-main
docker compose config
docker compose up --build -d
```

## 5. Verify Running Stack

```powershell
# Container status & health
docker compose ps

# Backend health (checks DB + Windows Ollama LLM & embeddings)
Invoke-RestMethod http://localhost:8000/api/v1/health | ConvertTo-Json -Depth 4

# Test frontend reverse proxy to backend
Invoke-RestMethod http://localhost:8080/api/v1/health/live

# Confirm container can reach Windows Ollama
docker compose exec api python -c "import urllib.request; print(urllib.request.urlopen('http://host.docker.internal:11434/api/tags', timeout=5).read().decode())"

# Confirm existing database records are visible inside the container
docker compose exec api python -c "import sqlite3; c=sqlite3.connect('/app/data/amigo.db'); print('runs:', c.execute('SELECT COUNT(*) FROM generation_runs').fetchone()[0], 'reviews:', c.execute('SELECT COUNT(*) FROM review_items').fetchone()[0])"
```

Then open **http://localhost:8080** in your browser.

## 6. Logs & Safe Shutdown

```powershell
# View logs
docker compose logs -f api
docker compose logs -f frontend

# Stop containers safely (preserves ./data completely)
docker compose stop

# Or remove containers/network safely without touching ./data
docker compose down
```

## Environment Variable Notes

- `docker-compose.yml` uses `DOCKER_LOCAL_BASE_URL` (default `http://host.docker.internal:11434`) for `LOCAL_BASE_URL` inside the container, so your existing `.env` value (`http://127.0.0.1:11434`) remains untouched for local `start.ps1` runs.
- `DOCKER_CORS_ORIGINS` defaults to `http://localhost:8080,http://127.0.0.1:8080,http://localhost:5173,http://127.0.0.1:5173`.
- Set `API_PORT` or `FRONTEND_PORT` in `.env` (or shell env) if you need different host ports.
