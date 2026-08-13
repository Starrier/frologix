import pytest

from frologix.agent.order_tools import lookup_order_summary, lookup_recent_orders
from frologix.security.tool_sandbox import (
    ALLOWED_TOOLS,
    assert_tool_allowed,
    invoke,
    is_sandbox_mode,
    tool_timeout_seconds,
)


def test_allowlist_rejects_unknown(monkeypatch):
    monkeypatch.delenv("CS_AGENT_SANDBOX", raising=False)
    with pytest.raises(PermissionError):
        assert_tool_allowed("rm_rf")


def test_sandbox_default_on(monkeypatch):
    monkeypatch.delenv("CS_AGENT_SANDBOX", raising=False)
    assert is_sandbox_mode() is True


def test_sandbox_blocks_live_even_if_bff_set(monkeypatch):
    monkeypatch.setenv("CS_AGENT_SANDBOX", "true")
    monkeypatch.setenv("FROLOGIX_BFF_INTERNAL_URL", "http://evil.example:8080")
    ok, data = lookup_order_summary(
        session_id="s1", user_id="u1", order_number="DEMO20260001"
    )
    assert ok is True
    assert data.get("sandbox") is True
    assert "DEMO20260001" in str(data.get("message") or data.get("orderNumber"))


def test_sandbox_off_without_bff_still_demo(monkeypatch):
    monkeypatch.setenv("CS_AGENT_SANDBOX", "false")
    monkeypatch.delenv("FROLOGIX_BFF_INTERNAL_URL", raising=False)
    monkeypatch.delenv("CS_BFF_BASE_URL", raising=False)
    ok, data = lookup_order_summary(
        session_id="s1", user_id="u1", order_number="DEMO20260001"
    )
    assert ok is True
    assert data.get("orderNumber") == "DEMO20260001"


def test_timeout_capped(monkeypatch):
    monkeypatch.setenv("CS_TOOL_TIMEOUT_SECONDS", "999")
    assert tool_timeout_seconds() == 30.0


def test_invoke_routes_sandbox_fn(monkeypatch):
    monkeypatch.setenv("CS_AGENT_SANDBOX", "true")
    called = {"live": 0, "sandbox": 0}

    def live(**_):
        called["live"] += 1
        return "live"

    def sand(**_):
        called["sandbox"] += 1
        return "sand"

    assert invoke("order_summary", live, sandbox_fn=sand, kwargs={}) == "sand"
    assert called == {"live": 0, "sandbox": 1}


def test_recent_orders_sandbox(monkeypatch):
    monkeypatch.setenv("CS_AGENT_SANDBOX", "true")
    rows = lookup_recent_orders("u1", 2)
    assert len(rows) == 1
    assert rows[0].get("sandbox") is True


def test_allowed_tools_frozen():
    assert "order_summary" in ALLOWED_TOOLS
    assert "delivery_hint" in ALLOWED_TOOLS
