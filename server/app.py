"""
Frologix HTTP API — FAQ knowledge + customer-service LangGraph agent.

Run:
  pip install -e ".[dev]"
  python -m server.app
  # http://127.0.0.1:5001/api/v1/health
"""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path

from flask import Flask, jsonify, request
from flask_cors import CORS

# Allow `python -m server.app` from repo root without editable install.
_ROOT = Path(__file__).resolve().parents[1]
_SRC = _ROOT / "src"
if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))

from frologix.agent.redis_faq import sync_faq_entries_to_retriever
from frologix.agent.service import agent_health, resume_agent_turn, run_agent_turn
from frologix.embedding.provider import embed_text, embed_texts, get_embedding_meta
from frologix.knowledge.faq_knowledge import get_faq_knowledge_store
from frologix.security.internal_auth import require_internal_access

app = Flask(__name__)
CORS(app)


def ok(data=None, message: str = "ok"):
    return jsonify({"success": True, "message": message, "data": data})


def err(message: str, code: int = 400):
    return jsonify({"success": False, "message": message, "data": None}), code


@app.get("/api/v1/health")
def health():
    return ok(
        {
            "service": "frologix",
            "modules": ["knowledge", "customer_service_agent"],
        }
    )


@app.get("/api/v1/capabilities")
def capabilities():
    return ok(
        {
            "knowledge": [
                "POST /api/v1/knowledge/faq-sync",
                "GET  /api/v1/knowledge/faq-status",
                "POST /api/v1/ai/hybrid-qa",
                "POST /api/v1/ai/embedding",
                "POST /api/v1/ai/embedding/batch",
                "GET  /api/v1/ai/embedding/meta",
            ],
            "customer_service_agent": [
                "GET  /api/v1/customer-service/agent/health",
                "POST /api/v1/customer-service/agent/message",
                "POST /api/v1/customer-service/agent/resume",
            ],
        }
    )


@app.post("/api/v1/knowledge/faq-sync")
@require_internal_access
def knowledge_faq_sync():
    body = request.get_json(silent=True) or {}
    kb_id = (body.get("knowledgeBaseId") or body.get("knowledge_base_id") or "default").strip()
    items = body.get("items") or []
    if not isinstance(items, list):
        return err("items must be a list")
    store = get_faq_knowledge_store()
    tfidf = store.replace_all(kb_id, items)
    memory = sync_faq_entries_to_retriever(kb_id, items)
    return ok({"tfidf": tfidf, "vectorIndex": memory})


@app.get("/api/v1/knowledge/faq-status")
@require_internal_access
def knowledge_faq_status():
    return ok(get_faq_knowledge_store().status())


@app.post("/api/v1/ai/hybrid-qa")
@require_internal_access
def ai_hybrid_qa():
    body = request.get_json(silent=True) or {}
    question = (body.get("question") or body.get("message") or "").strip()
    if not question:
        return err("question required")
    kb_id = (body.get("knowledge_base_id") or body.get("knowledgeBaseId") or "default").strip()
    store = get_faq_knowledge_store()
    entry, score = store.search(question, knowledge_base_id=kb_id, top_k=3)
    if entry:
        return ok(
            {
                "answer": entry.answer,
                "method": "faq_kb",
                "score": score,
                "faqId": entry.faq_id,
            }
        )
    return ok({"answer": None, "method": "faq_kb_miss", "score": score})


@app.get("/api/v1/ai/embedding/meta")
@require_internal_access
def ai_embedding_meta():
    return ok(get_embedding_meta())


@app.post("/api/v1/ai/embedding")
@require_internal_access
def ai_embedding_single():
    body = request.get_json(silent=True) or {}
    text = body.get("text") or body.get("input") or ""
    vector = embed_text(str(text))
    meta = get_embedding_meta()
    return ok({"embedding": vector, "meta": meta})


@app.post("/api/v1/ai/embedding/batch")
@require_internal_access
def ai_embedding_batch():
    body = request.get_json(silent=True) or {}
    texts = body.get("texts") or body.get("inputs") or []
    if not isinstance(texts, list):
        return err("texts must be a list")
    vectors = embed_texts([str(t) for t in texts])
    return ok({"embeddings": vectors, "meta": get_embedding_meta()})


@app.get("/api/v1/customer-service/agent/health")
@require_internal_access
def customer_service_agent_health():
    return ok(agent_health())


@app.post("/api/v1/customer-service/agent/message")
@require_internal_access
def customer_service_agent_message():
    body = request.get_json(silent=True) or {}
    try:
        return ok(run_agent_turn(body))
    except ValueError as e:
        return err(str(e), 400)
    except Exception as e:
        return err(f"agent failed: {e}", 500)


@app.post("/api/v1/customer-service/agent/resume")
@require_internal_access
def customer_service_agent_resume():
    body = request.get_json(silent=True) or {}
    try:
        return ok(resume_agent_turn(body))
    except ValueError as e:
        return err(str(e), 400)
    except Exception as e:
        return err(f"resume failed: {e}", 500)


def _maybe_load_sample_faqs() -> None:
    sample = _ROOT / "examples" / "sample_faqs.json"
    if not sample.is_file():
        return
    if os.getenv("FROLOGIX_AUTOLOAD_SAMPLE_FAQ", "true").lower() not in (
        "1",
        "true",
        "yes",
        "on",
    ):
        return
    data = json.loads(sample.read_text(encoding="utf-8"))
    kb = data.get("knowledgeBaseId") or "default"
    items = data.get("items") or []
    get_faq_knowledge_store().replace_all(kb, items)
    sync_faq_entries_to_retriever(kb, items)


def main() -> None:
    _maybe_load_sample_faqs()
    host = os.getenv("FROLOGIX_HOST", "127.0.0.1")
    port = int(os.getenv("FROLOGIX_PORT", "5001"))
    app.run(host=host, port=port, debug=os.getenv("FLASK_DEBUG", "false").lower() == "true")


if __name__ == "__main__":
    main()
