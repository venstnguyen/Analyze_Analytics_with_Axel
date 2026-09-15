import logging

from sqlalchemy.ext.asyncio import AsyncSession

logger = logging.getLogger(__name__)


class FinancialAnalystAgent:
    """Long-lived orchestration boundary for model and tool integrations."""

    def __init__(self) -> None:
        self.tool_registry = {
            "stock_screener": "mock",
            "earnings_news": "mock",
        }
        logger.info("financial analyst agent initialized", extra={"tools": list(self.tool_registry)})

    async def analyze(self, mandate: str, session: AsyncSession) -> dict[str, str]:
        # Phase 1 establishes the reusable agent boundary; tool execution follows in Phase 2.
        logger.info("analysis mandate accepted", extra={"mandate_length": len(mandate)})
        return {
            "status": "queued",
            "message": "Mandate accepted for agent planning.",
        }