# AGENTS.md

Guidance for AI coding agents (Codex and others) working in this repository.

This repo holds two TimeSentry plugins. The **Claude Code plugin** is at the root: hooks and a `/timesentry` skill that run inside Claude Code. The **Codex plugin** is in `codex/`, with its own manifest, hooks, setup skill and tests; see [codex/README.md](codex/README.md).

Read [CLAUDE.md](CLAUDE.md) for the full architecture, layout, and the domain notes. It is the canonical contributor guide and is written for Claude Code; the facts in it apply to any agent working here.

## Working rules

- Keep every hook failure silent. A hook must never block or break a session.
- Shell scripts stay LF (`.gitattributes` enforces this). Do not switch them to CRLF.
- Do not commit `.timesentry` files or API keys (`tsk_...`). `.timesentry` is gitignored.
- Run the Python tests before handing off changes: `pip install pytest`, then `python -m pytest tests -q` and `python -m pytest codex/tests -q`.
- There is no build step. Changes take effect for users when the plugin is re-published.
