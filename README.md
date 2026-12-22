# TimeSentry plugin for Claude Code

Tracks your Claude Code sessions as TimeSentry time. Each session is summarized on the TimeSentry backend and submitted as a time entry on the agent's books, with token usage priced at the model rates in force when the work was done.

This page covers the Claude Code plugin. For Codex, see [codex/README.md](codex/README.md). Other agents are not supported yet.

## Install

In Claude Code, add the marketplace and install the plugin:

```
/plugin marketplace add timesentry/ts-agent-plugin
/plugin install ts-agent-plugin@timesentry
```

## Connect an agent

1. In TimeSentry, open timesentry.pro/org/agents and create an agent. Copy its API key, which starts with `tsk_` and is shown only once.
2. In your project, run:

   ```
   /timesentry
   ```

   Paste the key when asked. Or pass it directly:

   ```
   /timesentry --apiKey tsk_your_key
   ```

Once configured, sessions are tracked automatically.

## Configuration

`/timesentry` writes a `.timesentry` file in the project. The file is added to `.gitignore`.

| Command | What it does |
| --- | --- |
| `/timesentry` | Starts setup if the project is not configured yet |
| `/timesentry --apiKey tsk_…` | Sets or switches the agent key for this project |
| `/timesentry --apiUrl https://…` | Points at a different TimeSentry backend |
| `/timesentry --global --apiKey tsk_…` | Uses one key for every project (`~/.timesentry`) |
| `/timesentry status` | Shows the key, URL and scope in use |
| `/timesentry reset` | Removes the project config (`--global reset` for the global one) |

A project `.timesentry` overrides the global `~/.timesentry`.

## What is sent

- **Transcript.** After each response (`Stop`) and at session end (`SessionEnd`), the plugin posts the session transcript to TimeSentry. Subagent transcripts are included.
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
tests/                      pytest tests for payload.py
```

Run the tests:

```
pip install pytest
python -m pytest tests -q
```

See [CLAUDE.md](CLAUDE.md) for architecture notes.

## License

[MIT](LICENSE)
