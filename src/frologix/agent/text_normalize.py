"""
入口轻量文本归一：全半角、空白折叠等。
不做语义纠错；语义补全留给检索 query 改写，关键实体留给工具侧校验。
"""

from __future__ import annotations

import re
import unicodedata


_WS = re.compile(r"\s+")


def normalize_user_text(text: str) -> str:
    """NFKC + 空白折叠，保留中文与订单号等业务字符。"""
    if not text:
        return ""
    # NFKC：全角字母数字 → 半角，兼容形字符归一
    out = unicodedata.normalize("NFKC", text)
    out = out.replace("\u00a0", " ").replace("\u3000", " ")
    out = _WS.sub(" ", out).strip()
    return out
