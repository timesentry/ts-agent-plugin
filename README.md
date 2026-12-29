# TimeSentry plugin for Claude

Tracks your Claude sessions as TimeSentry time, in Claude Code. Each session is summarized on the TimeSentry backend and becomes a time entry, with token usage priced at the model rates in force when the work was done.

For Codex, see [codex/README.md](codex/README.md). Other agents are not supported yet.

## Install

In Claude Code:

```
/plugin marketplace add timesentry/ts-agent-plugin
/plugin install ts-agent-plugin@timesentry
```

Create an agent at timesentry.pro/org/agents, start a new session and run `/timesentry --apiKey tsk_your_key`. The key is shown only once. Sessions become the agent's time entries, submitted to your company for approval.

**Beta:** Claude can set this up itself, and can track sessions as your own time instead. Turn on beta features in TimeSentry under **Settings → Preferences**, then follow the instructions on the Agents page.

## Where it works

| | Tracked |
| --- | --- |
| Claude Code in a terminal or IDE | Yes |
| Claude desktop app, **Code** tab, local session | Beta. On Windows it needs Git for Windows |
| Claude desktop app, Chat and Cowork | Not supported yet |
| Cloud sessions | No. The plugin and its settings stay on your computer |

The plugin needs Bash, curl and Python 3.8 or later.

## Configuration

`/timesentry` writes a `.timesentry` file in the project. The file is added to `.gitignore`. How Claude is tracked is a setting in TimeSentry, not in this file.

| Command | What it does |
| --- | --- |
| `/timesentry` | Starts setup if the project is not configured yet |
| `/timesentry --setup-code …` | Beta. Connects with the one-time code Claude gets from TimeSentry |
| `/timesentry --apiKey tsk_…` | Sets or switches the agent key for this project |
| `/timesentry --apiUrl https://…` | Points at a different TimeSentry backend |
| `/timesentry --global --apiKey tsk_…` | Uses one key for every project (`~/.timesentry`) |
| `/timesentry status` | Shows the key, URL and scope in use |
| `/timesentry reset` | Removes the project config (`--global reset` for the global one) |

A project `.timesentry` overrides the global `~/.timesentry`.

## What is sent

- **Transcript.** After each response (`Stop`) and at session end (`SessionEnd`), the plugin posts the session transcript to TimeSentry. Subagent transcripts are included. When you track as your own time, the transcript is used to write the entry and is not kept on it.
- **Usage.** Token counts per model, grouped by UTC hour. Each message is counted once, even though Claude Code writes one line per content block.
- **Timing.** Wall-clock time from first to last event, and active time that leaves out gaps longer than five minutes.
- **Context.** Working directory, plugin version and platform. The git remote and branch are included when the project is a git repository. Credentials in the remote URL are removed before sending.

## Failure behaviour

Hooks never block or break a session. If the config is missing, the network is down or the payload cannot be built, the hook does nothing and exits quietly.

## Development

Hooks are plain Bash and Python 3 with curl. There is no build step.

```
hooks/hooks.json            hook registrations
hooks/scripts/              session-start.sh, stop.sh, session-end.sh, configure.sh, lib.sh, payload.py
skills/timesentry/SKILL.md  the /timesentry skill
tests/                      pytest tests for payload.py and configure.sh
```

Run the tests:

```
pip install pytest
python -m pytest tests -q
```

See [CLAUDE.md](CLAUDE.md) for architecture notes.

## License

[MIT](LICENSE)
