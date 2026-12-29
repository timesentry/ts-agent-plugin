# CLAUDE.md

This file provides guidance to Claude Code when working with wingsagentplugin (repo: `ts-agent-plugin`).

## Project Overview

wingsagentplugin is a **Claude Code plugin** that automatically tracks AI agent sessions as TimeSentry time. Lifecycle hooks capture session transcripts and POST them to the backend, which asynchronously summarizes them and generates time entries. It ships one skill (`/timesentry`) for setup/config plus three hooks; there is no build step — plain Bash + Python 3 + curl.

## Layout

```
.claude-plugin/plugin.json       # plugin manifest (name: timesentry)
.claude-plugin/marketplace.json  # marketplace metadata
skills/timesentry/SKILL.md       # /timesentry setup & management skill
hooks/hooks.json                 # hook registrations
hooks/scripts/
├── session-start.sh             # loads .timesentry config into session env
├── stop.sh                      # posts transcript after each response
├── session-end.sh               # fire-and-forget final POST
├── configure.sh                 # setup: writes .timesentry (local) or ~/.timesentry (global)
└── lib.sh                       # shared: config discovery, JSON payload building (no jq)
```

## How it works

- Backend endpoint: `POST /api/v2/agent-entities/sessions/` with `Authorization: Bearer tsk_*` (API key from timesentry.pro/org/agents); responds 202 and processes via Celery.
- **Tracking modes and setup.** Whose time a session is (`agent`: Claude's own, submitted to the company; `timekeeper`: a suggested entry on the person's own books) is a setting on the agent company in the backend (`wingsoftime/chronoweb/services/agent_tracking_service.py`), not in `.timesentry`; the plugin sends the same payload either way. Setup is meant to be run by Claude: the catalog tools `get_agent_tracking` / `set_up_agent_tracking` / `set_agent_tracking_mode` (through the TimeSentry connector) explain the options and issue a one-time code, which `configure.sh --setup-code` exchanges at `/api/v2/agent-entities/setup/exchange/`. **The key must never be printed**: transcripts are uploaded. The user chooses the mode; the skill must not. **Beta:** the tools exist only for companies with beta features on, so the step-by-step instructions live in the web app's Agents page, not in this public README.
- Config precedence: `.timesentry` in the project (gitignored) > `~/.timesentry`. Format: `KEY=VALUE`. Keys must start `tsk_` and be ≥ 20 chars.
- All hook errors are silently swallowed — the plugin must never block or break a session. Preserve that property in any change.
- Windows: payloads are written to a temp file to dodge the ~32 KB curl arg-length limit; `.gitattributes` enforces LF on all shell scripts. Keep both.

## TimeSentry domain gotchas (project-wide)

(1) In TimeSentry, every actor — person, firm, **AI agent** — is a `Company` row; a `User` is only a login. The `tsk_*` key this plugin is configured with belongs to an *agent company* (`type = agent`), related to its supervising humans via `handler` edges — sessions are attributed to that agent entity, unless its tracking mode is `timekeeper` (see "Tracking modes and setup"), when the entry is the person's own. (2) Time entries cross the company graph by copying (chains linked by `upstream_time_entry_id`), so an agent's entry may later be copied to a firm's books. Full write-up: monorepo root `CLAUDE.md` ("Domain model").
