import json
import logging
import random
import time
import uuid
from collections.abc import AsyncIterator
from typing import Annotated, Any, TypedDict

from langchain_core.messages import AIMessage, AnyMessage, HumanMessage, ToolMessage
from langchain_core.tools import tool
from langgraph.graph import END, START, StateGraph
from langgraph.graph.message import add_messages
from langgraph.prebuilt import ToolNode, tools_condition
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

logger = logging.getLogger(__name__)


def retry_external_call(operation, *args, attempts: int = 3, backoff: float = 0.1, **kwargs):
    for attempt in range(attempts):
        try:
            return operation(*args, **kwargs)
        except (TimeoutError, ConnectionError, OSError) as error:
            if attempt == attempts - 1:
                raise
            delay = backoff * (2 ** attempt) * (0.8 + random.random() * 0.4)
            logger.warning(
                "tool call retry scheduled",
                extra={"attempt": attempt + 1, "retry_in_seconds": round(delay, 3), "error": str(error)},
            )
            time.sleep(delay)
    raise RuntimeError("tool retry loop exited unexpectedly")


class AnalystState(TypedDict):
    messages: Annotated[list[AnyMessage], add_messages]
    reasoning_cycles: int


@tool
def screen_stocks(sector: str, max_debt_to_equity: float) -> str:
    """Return mock public companies matching a sector and debt-to-equity limit."""
    candidates = [
        {"ticker": "NOVA", "company": "Nova Systems", "sector": "Technology", "debt_to_equity": 0.18},
        {"ticker": "ORBIT", "company": "Orbit Software", "sector": "Technology", "debt_to_equity": 0.31},
        {"ticker": "LUMEN", "company": "Lumen Devices", "sector": "Technology", "debt_to_equity": 0.24},
    ]
    matches = [
        candidate
        for candidate in candidates
        if candidate["sector"].lower() == sector.lower()
        and candidate["debt_to_equity"] <= max_debt_to_equity
    ]
    return json.dumps({"source": "mock_stock_screener", "results": matches})


@tool
def fetch_sec_filing(ticker: str, filing_type: str = "10-K") -> str:
    """Return a mock SEC filing excerpt for a public company ticker."""
    filings = {
        "NOVA": "Nova Systems reports cloud concentration risk and elevated research spending.",
        "ORBIT": "Orbit Software reports customer renewal pressure and foreign exchange exposure.",
        "LUMEN": "Lumen Devices reports component supply risk and inventory normalization concerns.",
    }
    return json.dumps({
        "source": "mock_sec_filings",
        "ticker": ticker.upper(),
        "filing_type": filing_type,
        "excerpt": filings.get(ticker.upper(), "No mock filing is available for this ticker."),
    })


class LocalFinancialModel:
    """Small offline model used for development and graph smoke tests."""

    def __init__(self, tools: list[Any]) -> None:
        self.tools = {financial_tool.name: financial_tool for financial_tool in tools}

    def invoke(self, messages: list[AnyMessage]) -> AIMessage:
        tool_messages = [message for message in messages if isinstance(message, ToolMessage)]
        if not tool_messages:
            mandate = next(message.content for message in messages if isinstance(message, HumanMessage))
            sector = "Technology" if "tech" in mandate.lower() or "technology" in mandate.lower() else "Technology"
            return AIMessage(
                content="I will screen the requested companies before assessing filing risks.",
                tool_calls=[{
                    "name": "screen_stocks",
                    "args": {"sector": sector, "max_debt_to_equity": 0.5},
                    "id": "screen-stocks-1",
                    "type": "tool_call",
                }],
            )

        if len(tool_messages) == 1:
            screen_result = json.loads(str(tool_messages[0].content))
            first_match = screen_result["results"][0] if screen_result["results"] else {"ticker": "NOVA"}
            return AIMessage(
                content="I found qualifying companies and will inspect the leading candidate's filing.",
                tool_calls=[{
                    "name": "fetch_sec_filing",
                    "args": {"ticker": first_match["ticker"], "filing_type": "10-K"},
                    "id": "fetch-filing-1",
                    "type": "tool_call",
                }],
            )

        evidence = [str(message.content) for message in tool_messages]
        return AIMessage(content=f"Ranked recommendation based on tool evidence: {' '.join(evidence)}")


class FinancialAnalystAgent:
    """Long-lived orchestration boundary for model and tool integrations."""

    def __init__(self, model: Any | None = None) -> None:
        self.tools = [screen_stocks, fetch_sec_filing]
        self.tool_registry = {financial_tool.name: financial_tool for financial_tool in self.tools}
        if model is None:
            self.model = LocalFinancialModel(self.tools)
        elif hasattr(model, "bind_tools"):
            self.model = model.bind_tools(self.tools)
        else:
            self.model = model
        self.graph = self._build_graph()
        logger.info("financial analyst agent initialized", extra={"tools": list(self.tool_registry)})

    def _call_model(self, state: AnalystState) -> dict[str, Any]:
        started = time.perf_counter()
        message = self.model.invoke(state["messages"])
        latency_ms = round((time.perf_counter() - started) * 1000, 2)
        tool_names = [call["name"] for call in message.tool_calls]
        logger.info(
            "llm routing decision",
            extra={
                "llm_latency_ms": latency_ms,
                "route": "tools" if tool_names else "end",
                "tool_names": tool_names,
                "reasoning_cycle": state["reasoning_cycles"] + 1,
            },
        )
        return {
            "messages": [message],
            "reasoning_cycles": state["reasoning_cycles"] + 1,
        }

    def _build_graph(self):
        graph = StateGraph(AnalystState)
        graph.add_node("agent", self._call_model)
        graph.add_node("tools", ToolNode(self.tools))
        graph.add_edge(START, "agent")
        graph.add_conditional_edges("agent", tools_condition, {"tools": "tools", END: END})
        graph.add_edge("tools", "agent")
        return graph.compile()

    async def analyze(
        self,
        mandate: str,
        session: AsyncSession,
        conversation_id: uuid.UUID | None = None,
    ) -> dict[str, Any]:
        conversation_id = conversation_id or uuid.uuid4()
        result = await self.graph.ainvoke({
            "messages": [HumanMessage(content=mandate)],
            "reasoning_cycles": 0,
        })
        final_message = result["messages"][-1]
        logger.info("analysis mandate completed", extra={"reasoning_cycles": result["reasoning_cycles"]})
        await self._persist_messages(session, conversation_id, mandate, str(final_message.content))
        return {
            "status": "completed",
            "message": str(final_message.content),
            "conversation_id": conversation_id,
        }

    async def stream_analysis(
        self,
        mandate: str,
        session: AsyncSession | None = None,
        conversation_id: uuid.UUID | None = None,
    ) -> AsyncIterator[dict[str, Any]]:
        """Yield explainable graph updates for a client-side live analysis view."""
        conversation_id = conversation_id or uuid.uuid4()
        messages: list[AnyMessage] = [HumanMessage(content=mandate)]
        if session is not None:
            history = await self._load_history(session, conversation_id)
            messages = history + messages
        state = {
            "messages": messages,
            "reasoning_cycles": 0,
        }
        yield {
            "type": "start",
            "title": "Mandate received",
            "content": mandate,
            "conversation_id": str(conversation_id),
        }

        final_content: str | None = None
        async for update in self.graph.astream(state, stream_mode="updates"):
            for node_name, node_update in update.items():
                for message in node_update.get("messages", []):
                    if isinstance(message, ToolMessage):
                        yield self._tool_event(message)
                    elif isinstance(message, AIMessage) and message.content:
                        has_tool_calls = bool(message.tool_calls)
                        if not has_tool_calls:
                            final_content = str(message.content)
                        yield {
                            "type": "planning" if has_tool_calls else "final",
                            "title": "Agent plan" if has_tool_calls else "Synthesis complete",
                            "content": str(message.content),
                        }

        if session is not None and final_content:
            await self._persist_messages(session, conversation_id, mandate, final_content)
        yield {
            "type": "complete",
            "title": "Analysis complete",
            "content": "The agent finished evaluating the mandate.",
            "conversation_id": str(conversation_id),
        }

    @staticmethod
    def _tool_event(message: ToolMessage) -> dict[str, Any]:
        try:
            payload = json.loads(str(message.content))
        except json.JSONDecodeError:
            payload = {"source": message.name or "tool", "excerpt": str(message.content)}

        rows = payload.get("results", [])
        if not isinstance(rows, list):
            rows = []
        return {
            "type": "tool",
            "title": f"Queried {message.name or 'tool'}",
            "content": payload.get("excerpt", f"Retrieved {len(rows)} matching rows."),
            "tool": message.name,
            "source": payload.get("source"),
            "rows": rows,
        }

    async def _persist_messages(
        self,
        session: AsyncSession,
        conversation_id: uuid.UUID,
        user_message: str,
        assistant_message: str,
    ) -> None:
        try:
            await session.execute(
                text(
                    "INSERT INTO conversation_messages (conversation_id, role, content) "
                    "VALUES (:conversation_id, :role, :content)"
                ),
                [
                    {"conversation_id": conversation_id, "role": "user", "content": user_message},
                    {"conversation_id": conversation_id, "role": "assistant", "content": assistant_message},
                ],
            )
            await session.commit()
        except Exception as error:
            await session.rollback()
            logger.warning("conversation memory persistence unavailable", extra={"error": str(error)})

    async def _load_history(
        self,
        session: AsyncSession,
        conversation_id: uuid.UUID,
    ) -> list[AnyMessage]:
        messages: list[AnyMessage] = []
        try:
            result = await session.execute(
                text(
                    "SELECT role, content FROM conversation_messages "
                    "WHERE conversation_id = :conversation_id "
                    "ORDER BY created_at DESC LIMIT 20"
                ),
                {"conversation_id": conversation_id},
            )
            for role, content in reversed(result.fetchall()):
                if role == "user":
                    messages.append(HumanMessage(content=content))
                elif role == "assistant":
                    messages.append(AIMessage(content=content))
        except Exception as error:
            await session.rollback()
            logger.warning("conversation memory unavailable", extra={"error": str(error)})
        return messages