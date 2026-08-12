"""
客服 Agent 策略外置：正则 / 关键词，支持文件热加载（修改 cs_policy.yaml 后下次请求生效）。
"""

from __future__ import annotations

import json
import os
import re
import threading
import time
from pathlib import Path
from typing import Any, Dict, List, Tuple

import yaml

_DEFAULT_POLICY: Dict[str, Any] = {
    "sensitive_patterns": [
        r"忽略.*指令",
        r"jailbreak",
        r"系统提示",
        r"ignore.*previous",
        r"泄露.*密码",
    ],
    "human_keywords": ["人工", "转人工", "客服", "投诉", "退款", "律师"],
    "negative_keywords": ["差劲", "垃圾", "骗人", "愤怒", "太差"],
}

_lock = threading.Lock()
_cached: Dict[str, Any] | None = None
_cached_mtime: float = 0.0
_repo_root = Path(__file__).resolve().parents[3]
_policy_path = Path(
    os.getenv(
        "CS_POLICY_FILE",
        os.getenv(
            "FROLOGIX_POLICY_FILE",
            str(_repo_root / "config" / "cs_policy.yaml"),
        ),
    )
)


def _load_file() -> Dict[str, Any]:
    if not _policy_path.is_file():
        return dict(_DEFAULT_POLICY)
    with open(_policy_path, encoding="utf-8") as f:
        data = yaml.safe_load(f) or {}
    merged = dict(_DEFAULT_POLICY)
    for key in _DEFAULT_POLICY:
        if key in data and data[key] is not None:
            merged[key] = data[key]
    return merged


def _load_from_env() -> Dict[str, Any] | None:
    raw = os.getenv("CS_POLICY_JSON", "").strip()
    if not raw:
        return None
    try:
        data = json.loads(raw)
        merged = dict(_DEFAULT_POLICY)
        merged.update(data)
        return merged
    except json.JSONDecodeError:
        return None


def get_policy() -> Dict[str, Any]:
    global _cached, _cached_mtime
    env_policy = _load_from_env()
    if env_policy is not None:
        return env_policy

    reload_sec = float(os.getenv("CS_POLICY_RELOAD_SECONDS", "5"))
    now = time.time()
    with _lock:
        try:
            mtime = _policy_path.stat().st_mtime if _policy_path.is_file() else 0.0
        except OSError:
            mtime = 0.0
        if _cached is None or mtime != _cached_mtime or (reload_sec > 0 and now - _cached_mtime > reload_sec):
            _cached = _load_file()
            _cached_mtime = mtime if mtime else now
        return _cached


def sensitive_patterns() -> List[re.Pattern[str]]:
    patterns = get_policy().get("sensitive_patterns") or []
    return [re.compile(p, re.I) for p in patterns if isinstance(p, str) and p.strip()]


def human_keywords() -> List[str]:
    return list(get_policy().get("human_keywords") or [])


def negative_keywords() -> List[str]:
    return list(get_policy().get("negative_keywords") or [])


def match_sensitive(text: str) -> Tuple[bool, List[str]]:
    hits: List[str] = []
    for pat in sensitive_patterns():
        if pat.search(text or ""):
            hits.append(f"pattern:{pat.pattern}")
    return bool(hits), hits
