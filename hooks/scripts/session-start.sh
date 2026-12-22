#!/bin/bash
# TimeSentry Plugin — SessionStart hook
# Loads the agent API key from .timesentry config into the session environment.
# This runs at session start so the key is available when SessionEnd/Stop fire.

set -euo pipefail

SCRIPT_DIR="$(dirname "$0")"
source "${SCRIPT_DIR}/lib.sh"

# Read hook input to get the project working directory
INPUT=$(cat)
CWD=$(ts_parse_json_field "$INPUT" "cwd")

if [ -z "$CWD" ]; then
  exit 0
fi

# Find .timesentry config (walks up from CWD, falls back to ~/.timesentry)
CONFIG_FILE=$(ts_find_config "$CWD") || exit 0

# Load the config into the session environment via CLAUDE_ENV_FILE
# This is the only hook that has access to CLAUDE_ENV_FILE
if [ -n "${CLAUDE_ENV_FILE:-}" ]; then
  while IFS='=' read -r key value; do
    [[ -z "$key" || "$key" =~ ^# ]] && continue
    key=$(echo "$key" | xargs)
    value=$(echo "$value" | xargs)
    # Use printf %q to safely escape the value for shell interpretation
    printf 'export %s=%q\n' "$key" "$value" >> "$CLAUDE_ENV_FILE"
  done < "$CONFIG_FILE"
fi

exit 0
