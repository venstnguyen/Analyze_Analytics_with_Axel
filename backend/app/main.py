from contextlib import asynccontextmanager
from typing import Annotated

import json
import logging
import time
import uuid
from collections.abc import AsyncIterator
from collections import defaultdict, deque
from typing import Callable

from fastapi import Depends, FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.responses import StreamingResponse
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from .agent import FinancialAnalystAgent
from .config import get_settings
from .db import get_db_session
from .schemas import MandateRequest, MandateResponse


@asynccontextmanager
async def lifespan(app: FastAPI):
    app.state.agent = FinancialAnalystAgent()
    yield


settings = get_settings()
app = FastAPI(title=settings.app_name, version="0.1.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173"],
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.middleware("http")
async def rate_limit(request: Request, call_next: Callable):
    if request.url.path.startswith("/health"):
        return await call_next(request)

    now = time.monotonic()
    if not hasattr(app.state, "rate_buckets"):
        app.state.rate_buckets = defaultdict(deque)
    bucket = app.state.rate_buckets[request.client.host if request.client else "unknown"]
    cutoff = now - settings.rate_limit_window_seconds
    while bucket and bucket[0] <= cutoff:
        bucket.popleft()
    if len(bucket) >= settings.rate_limit_requests:
        return JSONResponse(
            status_code=429,
            content={"detail": "Too many requests"},
            headers={"Retry-After": str(settings.rate_limit_window_seconds)},
        )
    bucket.append(now)
    return await call_next(request)


class JsonLogFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        payload = {
            "timestamp": self.formatTime(record),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
        }
        payload.update({
            key: value
            for key, value in record.__dict__.items()
            if key not in logging.LogRecord.__dict__
            and key not in {"name", "msg", "args", "levelname", "levelno", "pathname", "filename",
                            "module", "exc_info", "exc_text", "stack_info", "lineno", "funcName",
                            "created", "msecs", "relativeCreated", "thread", "threadName",
                            "processName", "process", "message", "asctime"}
        })
        return json.dumps(payload, default=str)


handler = logging.StreamHandler()
handler.setFormatter(JsonLogFormatter())
logging.basicConfig(level=settings.log_level.upper(), handlers=[handler], force=True)


def get_agent(request: Request) -> FinancialAnalystAgent:
    return request.app.state.agent


@app.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/health/db")
async def database_health(session: Annotated[AsyncSession, Depends(get_db_session)]) -> dict[str, str]:
    await session.execute(text("SELECT 1"))
    return {"status": "ok"}


@app.post("/api/v1/mandates", response_model=MandateResponse, status_code=202)
async def submit_mandate(
    request: MandateRequest,
    agent: Annotated[FinancialAnalystAgent, Depends(get_agent)],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> MandateResponse:
    result = await agent.analyze(request.mandate, session, request.conversation_id)
    return MandateResponse(**result)


@app.post("/api/v1/mandates/stream")
async def stream_mandate(
    request: MandateRequest,
    agent: Annotated[FinancialAnalystAgent, Depends(get_agent)],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> StreamingResponse:
    async def event_stream() -> AsyncIterator[str]:
        try:
            async for event in agent.stream_analysis(request.mandate, session, request.conversation_id):
                yield f"event: {event['type']}\ndata: {json.dumps(event)}\n\n"
        except Exception as error:
            yield f"event: error\ndata: {json.dumps({'type': 'error', 'title': 'Analysis failed', 'content': str(error)})}\n\n"

    return StreamingResponse(
        event_stream(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "Connection": "keep-alive"},
    )