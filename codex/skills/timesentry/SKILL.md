---
name: timesentry
description: Set up and manage TimeSentry time tracking for Codex in this project
---

Run this command FIRST, then act on the output. `scripts/configure.py` is in the
TimeSentry plugin folder, two levels above this file (`../../scripts/configure.py`).

```
python <plugin folder>/scripts/configure.py $ARGUMENTS
```

**If output starts with "Updated", "Deleted", "Local Config", "Global Config", "Not configured" or "ERROR":** show the output to the user. Done.

**If output is "ALREADY_CONFIGURED":** show the key, URL and scope from the output, then show:
- Switch agent: `/timesentry --apiKey tsk_new_key`
- Change URL: `/timesentry --apiUrl https://other.com --apiKey tsk_key`
- Set global (all projects): `/timesentry --global --apiKey tsk_key`
- Status: `/timesentry status`
- Reset: `/timesentry reset` (or `/timesentry --global reset`)

**If output is "NEEDS_SETUP":** ask the user to open **https://timesentry.pro/org/agents**, create an agent, copy the API key (`tsk_...`), and paste it here. Once they give you a key, run:
```
python <plugin folder>/scripts/configure.py --apiKey <THEIR_KEY>
```
Show the output. Done.

Never print a full API key back to the user. The script masks it.
