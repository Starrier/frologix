from frologix.agent.order_tools import (
    extract_order_number,
    suggest_order_number,
    validate_order_number,
)
from frologix.agent.text_normalize import normalize_user_text


def test_extract_order_number_label():
    assert extract_order_number("帮我查订单号 DEMO202503260001") == "DEMO202503260001"


def test_extract_none():
    assert extract_order_number("你好") is None


def test_normalize_fullwidth_and_spaces():
    assert normalize_user_text("  查一下　ＤＥＭＯ２０２６０００１  ") == "查一下 DEMO20260001"


def test_validate_exact_demo_ok():
    result = validate_order_number("demo20260001")
    assert result["ok"] is True
    assert result["order_number"] == "DEMO20260001"
    assert result["needs_clarify"] is False


def test_validate_near_typo_asks_clarify():
    result = validate_order_number("DEMO20260002")
    assert result["ok"] is False
    assert result["needs_clarify"] is True
    assert result["suggestion"] == "DEMO20260001"


def test_suggest_order_number_distance():
    assert suggest_order_number("DEMO2026000") == "DEMO20260001"
    assert suggest_order_number("DEMO20260001") is None
