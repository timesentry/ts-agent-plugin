---
name: timesentry
description: Set up and manage TimeSentry agent time tracking for this project
disable-model-invocation: true
allowed-tools: Bash, Read, Write, AskUserQuestion
---

Run this command FIRST, then act on the output:

```
bash ${CLAUDE_PLUGIN_ROOT}/hooks/scripts/configure.sh $ARGUMENTS
```

**If output starts with "Updated" or "Deleted" or "Local Config" or "Global Config" or "ERROR":** Just show the output to the user. Done.

**If output is "ALREADY_CONFIGURED":** Show the key/url/scope from the output, then show:
- Switch agent: `/timesentry --apiKey tsk_new_key`
- Change URL: `/timesentry --apiUrl https://other.com --apiKey tsk_key`
- Set global (all projects): `/timesentry --global --apiKey tsk_key`
- Status: `/timesentry status`
- Reset: `/timesentry reset` (or `/timesentry --global reset`)

**If output is "NEEDS_SETUP":** Ask the user to open **https://timesentry.pro/org/agents**, create an agent, copy the API key (`tsk_...`), then paste it here. Once they provide a key, run:
```
bash ${CLAUDE_PLUGIN_ROOT}/hooks/scripts/configure.sh --apiKey <THEIR_KEY>
```
Show the output. Done.
