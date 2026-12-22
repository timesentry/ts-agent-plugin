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
- Config precedence: `.timesentry` in the project (gitignored) > `~/.timesentry`. Format: `KEY=VALUE`. Keys must start `tsk_` and be ≥ 20 chars.
- All hook errors are silently swallowed — the plugin must never block or break a session. Preserve that property in any change.
- Windows: payloads are written to a temp file to dodge the ~32 KB curl arg-length limit; `.gitattributes` enforces LF on all shell scripts. Keep both.

## TimeSentry domain gotchas (project-wide)

(1) In TimeSentry, every actor — person, firm, **AI agent** — is a `Company` row; a `User` is only a login. The `tsk_*` key this plugin is configured with belongs to an *agent company* (`type = agent`), related to its supervising humans via `handler` edges — sessions and generated time entries are attributed to that agent entity, not to a human user. (2) Time entries cross the company graph by copying (chains linked by `upstream_time_entry_id`), so an agent's entry may later be copied to a firm's books. Full write-up: monorepo root `CLAUDE.md` ("Domain model").
