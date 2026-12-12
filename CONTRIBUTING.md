# Contributing · Mitmachen

Thanks for helping. This is a small personal project; clear, small pull requests are easiest to review.

## Ideas that are especially welcome

- **New adapters** (public DNS, internal DNS, reverse proxy, SSO): start with [docs/ADAPTER.md](docs/ADAPTER.md) and `server/dnsmaster/adapters/_vorlage.py`.
- **Translations** of the UI strings (they live in `web/*.js`) and, later, English identifiers.
- Bug reports with a reproduction, docs fixes, accessibility fixes.

## Ground rules

1. **No real data in the repository.** Names, addresses, tokens, screenshots and fixtures use placeholders (`example.com`, `192.0.2.x`, `198.51.100.x`). A PR with real hostnames, internal addresses or credentials will be rejected, and if a secret slipped in, rotate it — deleting a commit is not enough.
2. **Tests:** `cd server && python -m pytest -q` must pass; UI changes need a browser test in `web/dev/klicktest.py` when they change behaviour. Adapters need the contract test (`server/tests/test_adapter_vertrag.py`).
3. **Safety first:** a write path must keep *preview → confirm → snapshot → apply → verify → rollback*. Nothing may write while the app is read-only.
4. **Design:** keep the "register book" style (see [DESIGN.md](DESIGN.md)): paper, ink, ruled lines, stamps; no gradients, glass effects or stock-dashboard cards.
5. Plain JS modules, no build step, no CDN, fonts local.
6. Keep PRs focused; describe what changed and how you tested it. Code is German today; new code may be English, but do not mix styles inside one function.

## Lint

`ruff check --select E9,F server web/dev` runs in CI.

---

Danke fürs Mitmachen. **Keine echten Daten im Repository** (nur Platzhalter), Tests grün, Schreibwege behalten *Vorschau → Bestätigung → Schnappschuss → Anwenden → Prüfen → Rückroll*. Neue Adapter: [docs/ADAPTER.md](docs/ADAPTER.md).
