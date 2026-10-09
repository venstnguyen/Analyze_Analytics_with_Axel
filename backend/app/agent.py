import json
import logging
from collections.abc import AsyncIterator
from typing import Annotated, Any, TypedDict

from langchain_core.messages import AIMessage, AnyMessage, HumanMessage, ToolMessage
from langchain_core.tools import tool
from langgraph.graph import END, START, StateGraph
from langgraph.graph.message import add_messages
from langgraph.prebuilt import ToolNode, tools_condition
from sqlalchemy.ext.asyncio import AsyncSession

logger = logging.getLogger(__name__)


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
        return {
            "messages": [self.model.invoke(state["messages"])],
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

    async def analyze(self, mandate: str, session: AsyncSession) -> dict[str, str]:
        result = await self.graph.ainvoke({
            "messages": [HumanMessage(content=mandate)],
            "reasoning_cycles": 0,
        })
        final_message = result["messages"][-1]
        logger.info("analysis mandate completed", extra={"reasoning_cycles": result["reasoning_cycles"]})
        return {
            "status": "completed",
            "message": str(final_message.content),
        }

    async def stream_analysis(self, mandate: str) -> AsyncIterator[dict[str, Any]]:
        """Yield explainable graph updates for a client-side live analysis view."""
        state = {
            "messages": [HumanMessage(content=mandate)],
            "reasoning_cycles": 0,
        }
        yield {
            "type": "start",
            "title": "Mandate received",
            "content": mandate,
        }

        async for update in self.graph.astream(state, stream_mode="updates"):
            for node_name, node_update in update.items():
                for message in node_update.get("messages", []):
                    if isinstance(message, ToolMessage):
                        yield self._tool_event(message)
                    elif isinstance(message, AIMessage) and message.content:
                        has_tool_calls = bool(message.tool_calls)
                        yield {
                            "type": "planning" if has_tool_calls else "final",
                            "title": "Agent plan" if has_tool_calls else "Synthesis complete",
                            "content": str(message.content),
                        }

        yield {
            "type": "complete",
            "title": "Analysis complete",
            "content": "The agent finished evaluating the mandate.",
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