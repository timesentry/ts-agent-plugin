---
name: timesentry
description: Set up, check or change TimeSentry time tracking of Claude sessions on this computer. Use when the user asks to track Claude's time or token usage in TimeSentry, connect or install TimeSentry tracking, or switch between tracking as Claude and tracking as their own time.
argument-hint: "[status | reset | --global | --setup-code CODE | --apiKey KEY | --apiUrl URL]"
allowed-tools: AskUserQuestion
---

Run this first, then act on the output:

```
bash "${CLAUDE_PLUGIN_ROOT}/hooks/scripts/configure.sh" $ARGUMENTS
```

- **`NEEDS_SETUP`**: follow "Set up" below.
- **`ALREADY_CONFIGURED`**: show the key, URL and scope. If the user wants the other tracking option, follow "Switch". Otherwise mention `/timesentry status` and `/timesentry reset`.
- **Anything else**: show the output. Done.

## Set up

The user decides whose time Claude's sessions are. Never choose for them, even if one option looks obvious.

1. Call the TimeSentry tool `get_agent_tracking`. If there is no such tool, go to "Without the setup tools".
2. Explain both options in your own words, using what the tool returned, and name the company the time goes to:
   - **Track as Claude.** Claude is its own timekeeper. Sessions become Claude's time entries, submitted to the company for approval, and can be billed on to the client at Claude's rate. Tokens and estimated cost are tracked.
   - **Track as my own time.** Sessions become suggested entries on the user's own timesheet to review, with the tokens and estimated cost attached.

   Pass on any `company_note` or `watch_out`. Also say that session transcripts are sent to TimeSentry to write the entries.
3. Ask which they want with AskUserQuestion, and whether to track every project on this computer or only this folder.
4. Call `set_up_agent_tracking` with their choice. It returns a one-time code. The plugin is already installed, so skip that step and run:

   ```
   bash "${CLAUDE_PLUGIN_ROOT}/hooks/scripts/configure.sh" --global --setup-code <CODE>
   ```

   Leave out `--global` for this folder only. Add `--apiUrl` if the tool's command has it.
5. Show the result. Never print the API key or ask the user to paste it.
6. If you have a saved memory telling you to log time in TimeSentry, offer to limit it to places this plugin does not cover (Chat, Cowork, the web and phone apps), so the same work is not logged twice.

## Switch

Explain both options as above, ask, then call `set_agent_tracking_mode`. Nothing on this computer changes. Entries already made stay as they are.

## Without the setup tools

Setup by Claude is a beta feature, so the tools are missing when the TimeSentry connector is not connected, or when beta features are off for the company. Offer these ways:

- **Beta:** an owner or admin turns on beta features in TimeSentry under Settings → Preferences and follows the instructions on the Agents page, then runs `/timesentry` again.
- **By hand (tracks as Claude):** create an agent at https://timesentry.pro/org/agents and run this in their own terminal, so the key stays out of the chat:

  ```
  bash "${CLAUDE_PLUGIN_ROOT}/hooks/scripts/configure.sh" --global --apiKey <KEY>
  ```
