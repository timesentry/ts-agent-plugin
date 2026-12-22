# TimeSentry for Codex

Sends Codex session time and token usage to TimeSentry. The Claude Code plugin lives in the parent folder; this folder is a separate Codex plugin.

## Install

Install it from this repo's Codex marketplace. You need GitHub access to `timesentry/ts-agent-plugin`.

1. In the Codex desktop app, open **Plugins**, then select **Add > Add a marketplace**.
2. Enter `timesentry/ts-agent-plugin` as the source and select **Add marketplace**. Leave the git ref and sparse paths empty.
3. Under **TimeSentry**, install **TimeSentry for Codex** with the **+** button.
4. In your project, mention **@TimeSentry for Codex** in the composer and paste your agent API key when asked. This is the Codex version of `/timesentry` in Claude Code. It writes `.timesentry` for you.
5. Trust the TimeSentry hooks. Codex skips plugin hooks until they are trusted, and does so again if the hook definition changes.
   - In the Codex desktop app, select **Review hooks** in the composer, or open **Settings > Hooks**.
   - In the Codex CLI, run `/hooks`.

To set the key by hand instead, create `.timesentry` in your home folder with `TIMESENTRY_AGENT_API_KEY=tsk_...` (optional: `TIMESENTRY_API_URL`, default `https://timesentry.ai`).

If you installed an earlier copy of this plugin by hand (from a folder or an archive), uninstall it first. Otherwise each session is posted twice.

## What is sent

- The Codex rollout file for the session (the transcript).
- Token usage per model and UTC hour, from the rollout's usage records.
- Active and wall-clock time, with gaps over 5 minutes treated as idle.

## Limits

- OpenAI documents the rollout format as unstable. The parser handles the two layouts seen locally (`token_usage_record` and cumulative `token_count`); an unknown layout produces no usage rows rather than an error.
- This plugin cannot be listed in OpenAI's public plugin directory, which does not accept plugins with lifecycle hooks. Install it from this repo's marketplace as above.
- Codex caps `SessionEnd` hooks at 3 seconds and clamps a longer timeout, so the final `SessionEnd` post may be cut off. The `Stop` hook posts after every response, so only the final marker can be lost.
- The hooks and the setup skill have run in the Codex desktop app on Windows.

## Tests

```
pip install pytest
python -m pytest tests -q
```
