"""
Minimal OpenAI-compatible chat client for optional LLM features
(intent / response polish / query rewrite).

Env:
  LOCAL_INFERENCE_ENABLED=true
  LOCAL_INFERENCE_OPENAI_BASE_URL=https://api.deepseek.com/v1
  LOCAL_INFERENCE_API_KEY=...   # or DEEPSEEK_API_KEY / OPENAI_API_KEY
  LOCAL_INFERENCE_CHAT_MODEL=deepseek-chat
"""

from __future__ import annotations

import os
from typing import Any, Dict, List, Optional

import requests


def _flag(name: str, default: bool = False) -> bool:
    raw = os.environ.get(name)
    if raw is None:
        return default
    return raw.strip().lower() in ("1", "true", "yes", "on")


def is_inference_enabled() -> bool:
    return _flag("LOCAL_INFERENCE_ENABLED", False)


def _api_key() -> str:
    return (
        os.getenv("LOCAL_INFERENCE_API_KEY", "").strip()
        or os.getenv("DEEPSEEK_API_KEY", "").strip()
        or os.getenv("OPENAI_API_KEY", "").strip()
        or "ollama"
    )


def _base_url() -> str:
    return (
        os.getenv("LOCAL_INFERENCE_OPENAI_BASE_URL")
        or os.getenv("OPENAI_BASE_URL")
        or "http://127.0.0.1:11434/v1"
    ).rstrip("/")


def _model() -> str:
    return (
        os.getenv("LOCAL_INFERENCE_CHAT_MODEL")
        or os.getenv("OPENAI_MODEL")
        or "qwen2.5:latest"
    ).strip()


class LocalInferenceClient:
    """Thin chat completions wrapper (OpenAI-compatible HTTP API)."""

    def __init__(
        self,
        *,
        base_url: Optional[str] = None,
        api_key: Optional[str] = None,
        model: Optional[str] = None,
        timeout: Optional[float] = None,
    ) -> None:
        self.base_url = (base_url or _base_url()).rstrip("/")
        self.api_key = api_key if api_key is not None else _api_key()
        self.model = model or _model()
        self.timeout = float(
            timeout
            if timeout is not None
            else os.getenv("LOCAL_INFERENCE_TIMEOUT_SECONDS", "60")
        )

    def chat(
        self,
        messages: List[Dict[str, str]],
        *,
        temperature: float = 0.3,
        max_tokens: int = 512,
    ) -> Dict[str, Any]:
        url = f"{self.base_url}/chat/completions"
        payload = {
            "model": self.model,
            "messages": messages,
            "temperature": temperature,
            "max_tokens": max_tokens,
        }
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
        }
        resp = requests.post(url, json=payload, headers=headers, timeout=self.timeout)
        resp.raise_for_status()
        data = resp.json()
        choices = data.get("choices") or []
        content = ""
        if choices:
            message = choices[0].get("message") or {}
            content = message.get("content") or ""
        return {"content": content, "raw": data}
