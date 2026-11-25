# Agentic Financial Analyst

An explainable financial-analysis application. A React interface sends a mandate to FastAPI, a LangGraph agent evaluates it with financial tools, and the backend streams tool activity and its final answer back to the interface. PostgreSQL holds sample financial instruments and conversation history.

## How it works

```text
React UI
  -> POST /api/v1/mandates/stream
  -> FastAPI
  -> LangGraph ReAct agent
  -> stock screener / mock SEC filing tools
  -> SSE events back to the UI
  -> PostgreSQL conversation memory
```

The agent graph has an agent node and a tool node. The agent node decides whether to request a tool or finish; a conditional edge routes tool requests to the tool node, then returns the result to the agent for synthesis. The current development model demonstrates this loop offline by screening mock companies and retrieving a mock filing excerpt.

The stream reports events such as mandate received, agent planning, tool result, final synthesis, and completion. Tool events include their source and returned evidence rows, which the UI links to from the activity timeline and final answer.

## Project components

- `backend/app/main.py` - FastAPI application, startup agent initialization, health checks, mandate endpoints, SSE stream, CORS, and in-memory rate limiting.
- `backend/app/agent.py` - typed LangGraph state, ReAct graph, financial tools, routing/latency logs, and conversation-memory loading and persistence.
- `backend/app/db.py` - async SQLAlchemy engine and PostgreSQL session dependency.
- `backend/app/config.py` - environment-based application and database settings.
- `backend/app/schemas.py` - validated API request and response models.
- `database/init.sql` - creates sample financial-instrument and conversation-history tables and seeds mock companies.
- `frontend/src/App.tsx` - mandate form, live activity timeline, synthesized response, and evidence ledger.
- `frontend/src/api.ts` - typed event model and SSE response parser.
- `frontend/src/styles.css` - frontend presentation.
- `frontend/Dockerfile` and `frontend/nginx.conf` - build and serve the frontend in the Docker stack, including API proxying.
- `docker-compose.yml` - runs the frontend, API, and PostgreSQL services.

The mock stock screener and filing fetcher are local demonstrations, not live financial data providers. An optional `conversation_id` can be sent with a mandate to continue stored conversation history. If PostgreSQL is unavailable, analysis can still run, but memory reads/writes are logged as unavailable.

## Run with Docker

```bash
docker compose up --build
```

Then open `http://localhost:8000/docs` or check `http://localhost:8000/health`.

## Run the frontend

In a second terminal:

```bash
cd frontend
npm install
npm run dev
```

Then open `http://localhost:5173`. The frontend posts mandates to the SSE endpoint and renders each model/tool update with links to the returned evidence rows.

## Run locally

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r backend/requirements.txt
uvicorn app.main:app --app-dir backend --reload
```

The local API expects PostgreSQL at the URL in `.env`; `docker compose up db` starts only the database.

## API endpoints

- `GET /health` - API liveness check.
- `GET /health/db` - PostgreSQL connectivity check.
- `POST /api/v1/mandates` - validates and processes a financial mandate.
- `POST /api/v1/mandates/stream` - streams agent planning, tool evidence, and the final synthesis as Server-Sent Events.

The stream request body is `{"mandate":"...", "conversation_id":"<optional UUID>"}`. The non-streaming response also includes the conversation ID.

## Using the page (step by step)

1. **Start the application.** Open a terminal in the project folder and run `docker compose up --build`. Keep the terminal open while you use the app. If you prefer to run the frontend separately, start the API and PostgreSQL first, then run `npm install` and `npm run dev` from the `frontend` folder.
2. **Open the analyst page.** Visit `http://localhost:5173` in your web browser.
3. **Read the example mandate.** The large text box contains a sample request. You can use it as-is or replace it with a question about screening the sample companies and reviewing their filing risks. The request must be at least 10 characters.
4. **Start the analysis.** Select **Run analysis**. The button is disabled while the analysis is running.
5. **Follow agent activity.** In the **Agent activity** panel, read the events as they arrive. Planning events describe what the agent is doing; tool events show when it queries a data source.
6. **Inspect the evidence.** In **What shaped it**, review the evidence cards and any returned company rows. Select **View source rows** in the activity timeline or a citation in the synthesized response to jump to the related evidence.
7. **Read the final response.** When the synthesis appears, compare it with the linked evidence. The included company and filing information is mock demonstration data, not live market data or investment advice.
8. **Try another request.** Edit the mandate and select **Run analysis** again. If an error appears, check that the API and database services started successfully in the terminal, then try again.