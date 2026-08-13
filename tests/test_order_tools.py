from frologix.agent.order_tools import extract_order_number


def test_extract_order_number_label():
    assert extract_order_number("帮我查订单号 DEMO202503260001") == "DEMO202503260001"


def test_extract_none():
    assert extract_order_number("你好") is None
