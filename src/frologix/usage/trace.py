from __future__ import annotations

import contextvars
import json
import time
import uuid
from typing import Any, Dict, List, Optional

_spans_ctx: contextvars.ContextVar[Optional[List[Dict[str, Any]]]] = contextvars.ContextVar(
    "ai_flow_spans", default=None
)
_trace_id_ctx: contextvars.ContextVar[Optional[str]] = contextvars.ContextVar("ai_trace_id", default=None)


def estimate_tokens(text: str) -> int:
    if not text:
        return 0
    return max(1, len(text) // 4)


def begin_trace(trace_id: Optional[str] = None) -> str:
    tid = (trace_id or "").strip() or str(uuid.uuid4())
    _trace_id_ctx.set(tid)
    _spans_ctx.set([])
    return tid


def get_trace_id() -> Optional[str]:
    return _trace_id_ctx.get()


def get_spans() -> List[Dict[str, Any]]:
    spans = _spans_ctx.get()
    return list(spans or [])


def end_trace() -> None:
    _spans_ctx.set(None)
    _trace_id_ctx.set(None)


def _summarize(obj: Any, limit: int = 400) -> str:
    try:
        if isinstance(obj, dict):
            safe = {
                k: (str(v)[:120] if v is not None else None)
                for k, v in obj.items()
                if k not in ("messages",)
            }
            return json.dumps(safe, ensure_ascii=False)[:limit]
        return str(obj)[:limit]
    except Exception:
        return str(obj)[:limit]


def traced(node_name: str, node_type: str = "graph_node"):
    def deco(fn):
        def wrapped(state: Dict[str, Any]) -> Dict[str, Any]:
            t0 = time.perf_counter()
            status = "success"
            out: Optional[Dict[str, Any]] = None
            try:
                out = fn(state)
                return out
            except Exception:
                status = "failed"
                raise
            finally:
                ms = int((time.perf_counter() - t0) * 1000)
                spans = _spans_ctx.get()
                if spans is not None:
                    inp = _summarize(
                        {
                            "user_input": state.get("user_input"),
                            "intent": state.get("intent"),
                            "next_step": state.get("next_step"),
                        }
                    )
                    oup = _summarize(out) if out else ""
                    ct = estimate_tokens(str((out or {}).get("answer") or oup))
                    spans.append(
                        {
                            "nodeName": node_name,
                            "nodeType": node_type,
                            "spanOrder": len(spans) + 1,
                            "status": status,
                            "durationMs": ms,
                            "promptTokens": 0,
                            "completionTokens": ct,
                            "totalTokens": ct,
                            "inputSummary": inp,
                            "outputSummary": oup,
                        }
                    )

        wrapped.__name__ = getattr(fn, "__name__", node_name)
        wrapped.__doc__ = getattr(fn, "__doc__", None)
        return wrapped

    return deco
