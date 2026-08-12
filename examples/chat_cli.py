"""
CLI demo: sync sample FAQ then chat with the LangGraph agent (no HTTP server).

  python examples/chat_cli.py
"""

from __future__ import annotations

import json
import sys
import uuid
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(_ROOT / "src"))

from frologix.agent.redis_faq import sync_faq_entries_to_retriever
from frologix.agent.service import run_agent_turn
from frologix.knowledge.faq_knowledge import get_faq_knowledge_store


def load_sample() -> None:
    path = _ROOT / "examples" / "sample_faqs.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    kb = data.get("knowledgeBaseId") or "default"
    items = data.get("items") or []
    get_faq_knowledge_store().replace_all(kb, items)
    sync_faq_entries_to_retriever(kb, items)
    print(f"Loaded {len(items)} FAQ items into knowledge base '{kb}'.")


def main() -> None:
    load_sample()
    session_id = f"demo-{uuid.uuid4().hex[:8]}"
    print("Frologix CS Agent demo. Type 'quit' to exit.\n")
    while True:
        try:
            message = input("you> ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            break
        if not message:
            continue
        if message.lower() in {"quit", "exit", "q"}:
            break
        result = run_agent_turn(
            {
                "sessionId": session_id,
                "userId": "demo-user",
                "message": message,
                "knowledgeBaseId": "default",
            }
        )
        print(f"bot> {result.get('content')}")
        print(
            f"     intent={result.get('intent')} "
            f"confidence={result.get('confidence')} "
            f"needsHuman={result.get('needsHuman')}\n"
        )


if __name__ == "__main__":
    main()
