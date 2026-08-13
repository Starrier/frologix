# Frologix

Open-source **learning kit** for customer-service FAQ + agent patterns:

1. **FAQ Knowledge** — sync FAQ, TF-IDF hybrid QA, hash/semantic embeddings  
2. **CS Agent** — LangGraph flow: guard → intent → RecAgent retrieval → tools → draft → HITL

No crawlers, no social-media publishers, no production secrets.

## Quick start

```bash
cd frologix
python -m venv .venv
source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -e ".[dev]"

# CLI chat (loads examples/sample_faqs.json)
python examples/chat_cli.py

# HTTP API
python -m server.app
# GET  http://127.0.0.1:5001/api/v1/health
# POST http://127.0.0.1:5001/api/v1/customer-service/agent/message
```

Example agent request:

```bash
curl -s http://127.0.0.1:5001/api/v1/customer-service/agent/message \
  -H 'Content-Type: application/json' \
  -d '{
    "sessionId": "s1",
    "userId": "u1",
    "message": "配送多久能到？",
    "knowledgeBaseId": "default"
  }'
```

## Architecture

```
User / BFF
   │
   ▼
Flask API (server/app.py)
   ├─ Knowledge: FAQ sync / hybrid-qa / embedding
   └─ Agent: LangGraph (frologix.agent)
         entry_guard → intent → router
            ├─ rec_agent (hybrid FAQ retrieval)
            ├─ tool_executor (optional order BFF / demo)
            └─ draft → hitl_gate → end
```

Default learning mode:

- FAQ vectors live **in memory** (no Redis required)
- LangGraph checkpointer uses **MemorySaver**
- HITL pre-send interrupt is **off**
- Order tools return **demo** data unless `FROLOGIX_BFF_INTERNAL_URL` is set
- Optional LLM (intent / polish / rewrite) via OpenAI-compatible API

## Configuration

Copy `.env.example` and export as needed.

| Variable | Default | Meaning |
|----------|---------|---------|
| `FROLOGIX_PORT` | `5001` | API port |
| `CS_HITL_PRE_SEND_ENABLED` | `false` | Pre-send human approval interrupt |
| `LANGGRAPH_CHECKPOINT_REDIS` | `false` | Use Redis checkpointer |
| `CS_FAQ_REDIS_ENABLED` | `false` | Read FAQ from Redis `cs:faq:*` |
| `CS_EMBEDDING_PROVIDER` | `hash` | `hash` or `semantic` |
| `LOCAL_INFERENCE_ENABLED` | `false` | Enable optional LLM calls |
| `FROLOGIX_INTERNAL_TOKEN` | empty | If set, require header `X-Frologix-Internal-Token` |
| `FROLOGIX_BFF_INTERNAL_URL` | empty | Optional order-tool HTTP base |
| `CS_AGENT_SANDBOX` | `true` | Tool dry-run: never call real BFF (see [docs/tool-sandbox.md](docs/tool-sandbox.md)) |

## Layout

```
src/frologix/
  knowledge/     # TF-IDF FAQ store
  embedding/     # hash + optional SentenceTransformer
  agent/         # LangGraph CS agent
  governance/    # policy / audit / review / scope
  llm/           # OpenAI-compatible client
  usage/         # trace spans
  security/      # loopback / token gate / tool sandbox
server/app.py    # Flask entry
examples/        # sample FAQ + CLI
tests/           # unit tests
config/          # cs_policy.yaml
docs/            # import FAQ / tool sandbox
```

Docs: [import open FAQ data](docs/import-open-faq-data.md) · [entry_guard & tool sandbox](docs/tool-sandbox.md)

## Tests

```bash
pytest -q
```

## Security notes for learners

- Do **not** commit real API keys, cookies, or customer data.
- Keep this service on localhost unless you set a strong internal token.
- Order/tool integrations must enforce auth on the BFF side.

## License

MIT — see [LICENSE](LICENSE).

## Attribution

Patterns for FAQ retrieval and the LangGraph customer-service agent were rewritten as a standalone open learning package under the **Frologix** name.
