# Contributing to Frologix

Thanks for helping improve this learning kit.

## Ground rules

- Keep the scope on **FAQ knowledge** and the **customer-service agent**.
- Do not add scrapers, social-media automation, or production credentials.
- Prefer small, tested PRs.

## Dev setup

```bash
python -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
pytest -q
```

## Style

- Python 3.10+
- Type hints for public functions
- Ruff for lint when available: `ruff check src tests`

## Commit messages

Use short imperative subjects, e.g. `fix hybrid score tie-break` or `docs: clarify Redis optional`.
