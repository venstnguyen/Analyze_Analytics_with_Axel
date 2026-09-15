from contextlib import asynccontextmanager
from typing import Annotated

from fastapi import Depends, FastAPI, Request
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
    result = await agent.analyze(request.mandate, session)
    return MandateResponse(**result)