# AGENTS.md

- **Keep the core generic:** nothing in `bin/`, `lib/` or `rules.md` may name a language, package
  manager or project. That belongs in `templates/` or in a project's `.agent-queue/`.
- **Keep the controls tight:** `ALLOWED_AUTHORS` comes only from the machine config, project
  config is read only from the main checkout, and a project can add allowed tools but never
  remove a denied one.
- **No AI attribution** in commits, PRs, code or docs.
- Comment only logic that is not obvious from the code.
- Use `uv` for Python. Type hints are required on function signatures.
- Checks: `uv run pytest -q --tb=short`, `uv run ruff check`, `uv run ruff format --check`,
  `shellcheck bin/agent-queue`. The end-to-end tests need Linux tools and are skipped without them.
