# Security / open-source checklist for maintainers

- [ ] No `.env`, cookies, API keys, or customer databases in git history
- [ ] Sample data in `examples/` is synthetic only
- [ ] README does not advertise scrapers or social-media automation
- [ ] Default bind address is localhost (`127.0.0.1`)
- [ ] `pytest` passes on a clean clone without Redis / LLM keys
