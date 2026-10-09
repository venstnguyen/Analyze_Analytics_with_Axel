from fastapi.testclient import TestClient

from app.agent import FinancialAnalystAgent
from app.main import app


def test_health() -> None:
    with TestClient(app) as client:
        response = client.get("/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_mandate_validation() -> None:
    with TestClient(app) as client:
        response = client.post("/api/v1/mandates", json={"mandate": "short"})

    assert response.status_code == 422


def test_agent_react_loop_executes_tools() -> None:
    agent = FinancialAnalystAgent()
    result = agent.graph.invoke({
        "messages": [{"role": "user", "content": "Find technology stocks with low debt."}],
        "reasoning_cycles": 0,
    })

    assert result["reasoning_cycles"] == 3
    assert any(message.type == "tool" for message in result["messages"])
    assert "mock_sec_filings" in result["messages"][-1].content


def test_mandate_stream_contains_tool_evidence() -> None:
    with TestClient(app) as client:
        response = client.post(
            "/api/v1/mandates/stream",
            json={"mandate": "Find technology stocks with low debt and filing risks."},
        )

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/event-stream")
    assert "event: tool" in response.text
    assert '"source": "mock_stock_screener"' in response.text
    assert "event: final" in response.text