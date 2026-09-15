# Agentic Financial Analyst

Phase 1 provides a FastAPI entry point, a reusable startup-scoped financial analyst agent, and PostgreSQL infrastructure for future financial data and conversation memory.

## Run with Docker

```bash
docker compose up --build
```

Then open `http://localhost:8000/docs` or check `http://localhost:8000/health`.

## Run locally

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r backend/requirements.txt
uvicorn app.main:app --app-dir backend --reload
```

The local API expects PostgreSQL at the URL in `.env`; `docker compose up db` starts only the database.

## Phase 1 endpoints

- `GET /health` - API liveness check.
- `GET /health/db` - PostgreSQL connectivity check.
- `POST /api/v1/mandates` - validates and accepts a financial mandate for agent planning.