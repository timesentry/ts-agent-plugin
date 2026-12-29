#!/bin/bash
# TimeSentry Plugin — Configuration script
# Handles all /timesentry operations: --setup-code, --apiKey, --apiUrl, status, reset
# Designed to be called directly from the skill with $ARGUMENTS passed through.

set -euo pipefail

source "$(dirname "$0")/lib.sh"

LOCAL_CONFIG=".timesentry"
GLOBAL_CONFIG="$HOME/.timesentry"
DEFAULT_URL="https://timesentry.ai"
IS_GLOBAL=false

# ── Helpers ──────────────────────────────────────────────────────────────────

read_config_value() {
  local file="$1" key="$2"
  if [ -f "$file" ]; then
    grep "^${key}=" "$file" 2>/dev/null | cut -d'=' -f2- | xargs
  fi
}

mask_key() {
  local key="$1"
  if [ ${#key} -gt 12 ]; then
    echo "${key:0:12}..."
  else
    echo "$key"
  fi
}

ensure_gitignore() {
  if [ -f ".gitignore" ]; then
    if ! grep -qx ".timesentry" ".gitignore" 2>/dev/null; then
      echo ".timesentry" >> ".gitignore"
    fi
  else
    echo ".timesentry" > ".gitignore"
  fi
}

write_config() {
  local file="$1" key="$2" url="$3"
  # Holds a credential: readable by its owner only.
  ( umask 077; : >> "$file" )
  chmod 600 "$file" 2>/dev/null || true
  cat > "$file" << EOF
# TimeSentry Agent Configuration
TIMESENTRY_AGENT_API_KEY=${key}
TIMESENTRY_API_URL=${url}
EOF
  # Only manage .gitignore for project-local config
  if [ "$file" = "$LOCAL_CONFIG" ]; then
    ensure_gitignore
  fi
}

# ── Argument parsing ─────────────────────────────────────────────────────────

KEY=""
URL=""
SETUP_CODE=""
CMD=""

while [ $# -gt 0 ]; do
  case "$1" in
    --setup-code)
      [ $# -ge 2 ] || { echo "ERROR: --setup-code requires a value"; exit 1; }
      SETUP_CODE="$2"
      shift 2
      ;;
    --apiKey)
      [ $# -ge 2 ] || { echo "ERROR: --apiKey requires a value"; exit 1; }
      KEY="$2"
      shift 2
      ;;
    --apiUrl)
      [ $# -ge 2 ] || { echo "ERROR: --apiUrl requires a value"; exit 1; }
      URL="$2"
      shift 2
      ;;
    --global)
      IS_GLOBAL=true
      shift
      ;;
    status|reset|setup)
      CMD="$1"
      shift
      ;;
    *)
      shift
      ;;
  esac
done

# Determine which config file to operate on
if [ "$IS_GLOBAL" = true ]; then
  CONFIG_FILE="$GLOBAL_CONFIG"
else
  CONFIG_FILE="$LOCAL_CONFIG"
fi

# ── Commands ─────────────────────────────────────────────────────────────────

# status — show both local and global config
if [ "$CMD" = "status" ]; then
  found=false
  if [ -f "$LOCAL_CONFIG" ]; then
    found=true
    CURRENT_KEY=$(read_config_value "$LOCAL_CONFIG" "TIMESENTRY_AGENT_API_KEY")
    CURRENT_URL=$(read_config_value "$LOCAL_CONFIG" "TIMESENTRY_API_URL")
    echo "Local Config (.timesentry):"
    echo "  API Key: $(mask_key "${CURRENT_KEY:-not set}")"
    echo "  API URL: ${CURRENT_URL:-not set}"
  fi
  if [ -f "$GLOBAL_CONFIG" ]; then
    found=true
    CURRENT_KEY=$(read_config_value "$GLOBAL_CONFIG" "TIMESENTRY_AGENT_API_KEY")
    CURRENT_URL=$(read_config_value "$GLOBAL_CONFIG" "TIMESENTRY_API_URL")
    echo "Global Config (~/.timesentry):"
    echo "  API Key: $(mask_key "${CURRENT_KEY:-not set}")"
    echo "  API URL: ${CURRENT_URL:-not set}"
  fi
  if [ "$found" = false ]; then
    echo "Not configured. Run /timesentry to set up."
  else
    echo ""
    echo "Note: Local config takes precedence over global."
  fi
  exit 0
fi

# reset
if [ "$CMD" = "reset" ]; then
  if [ -f "$CONFIG_FILE" ]; then
    rm "$CONFIG_FILE"
    if [ "$IS_GLOBAL" = true ]; then
      echo "Deleted global ~/.timesentry config."
    else
      echo "Deleted local .timesentry config."
    fi
    echo "Run /timesentry to set up again."
  else
    echo "No .timesentry config to reset."
  fi
  exit 0
fi

# --setup-code provided: exchange it for the agent's key. The key goes straight
# into the config file, so it never appears in a chat or its transcript.
if [ -n "$SETUP_CODE" ]; then
  if [[ ! "$SETUP_CODE" =~ ^[A-Za-z0-9_-]{16,128}$ ]]; then
    echo "ERROR: That does not look like a setup code."
    exit 1
  fi
  URL="${URL:-$DEFAULT_URL}"
  # The code works once: check the config can be written before spending it. An
  # empty file left behind would hide a config further up, so failures remove it.
  [ -e "$CONFIG_FILE" ] || trap '[ -s "$CONFIG_FILE" ] || rm -f "$CONFIG_FILE"' EXIT
  if ! ( umask 077; : >> "$CONFIG_FILE" ) 2>/dev/null; then
    echo "ERROR: Cannot write ${CONFIG_FILE}. The setup code was not used."
    exit 1
  fi
  RESPONSE=$(printf '{"setup_code":"%s"}' "$SETUP_CODE" | curl -sS --max-time 30 \
    -X POST "${URL%/}/api/v2/agent-entities/setup/exchange/" \
    -H "Content-Type: application/json" --data-binary @- 2>/dev/null) || {
    echo "ERROR: Could not reach ${URL}. Get a new setup code before trying again."
    exit 1
  }
  KEY=$(ts_parse_json_field "$RESPONSE" "api_key")
  if [[ ! "$KEY" =~ ^tsk_ ]]; then
    echo "ERROR: The setup code is invalid, expired or already used. Get a new one."
    exit 1
  fi
  if [ "$(ts_parse_json_field "$RESPONSE" "tracking_mode")" = "timekeeper" ]; then
    echo "Tracking: as your own time (suggested entries for you to review)"
  else
    echo "Tracking: as Claude (its own entries, submitted for approval)"
  fi
  echo "Agent: $(ts_parse_json_field "$RESPONSE" "agent_name")"
  echo "Company: $(ts_parse_json_field "$RESPONSE" "company_name")"
  if [ "$IS_GLOBAL" = true ] && [ -f "$LOCAL_CONFIG" ] && [ "$PWD" != "$HOME" ]; then
    echo "Note: this folder has its own .timesentry, which overrides the global one here."
  fi
fi

# --apiKey provided, or just exchanged: write config immediately
if [ -n "$KEY" ]; then
  # Validate key
  if [[ ! "$KEY" =~ ^tsk_ ]] || [ ${#KEY} -lt 20 ]; then
    echo "ERROR: Invalid API key. Must start with tsk_ and be at least 20 characters."
    exit 1
  fi

  # Preserve existing URL if no --url given
  if [ -z "$URL" ]; then
    URL=$(read_config_value "$CONFIG_FILE" "TIMESENTRY_API_URL")
    URL="${URL:-$DEFAULT_URL}"
  fi

  write_config "$CONFIG_FILE" "$KEY" "$URL"
  if [ "$IS_GLOBAL" = true ]; then
    echo "Updated global ~/.timesentry:"
  else
    echo "Updated .timesentry:"
  fi
  echo "  API Key: $(mask_key "$KEY")"
  echo "  API URL: $URL"
  echo ""
  echo "Start a new session (or run /reload-plugins) if the plugin was just installed."
  exit 0
fi

# No args: interactive setup needed — print instructions for the LLM to relay
# Check local first, then global
for check_file in "$LOCAL_CONFIG" "$GLOBAL_CONFIG"; do
  if [ -f "$check_file" ]; then
    CURRENT_KEY=$(read_config_value "$check_file" "TIMESENTRY_AGENT_API_KEY")
    CURRENT_URL=$(read_config_value "$check_file" "TIMESENTRY_API_URL")
    if [ -n "$CURRENT_KEY" ]; then
      echo "ALREADY_CONFIGURED"
      echo "KEY=$(mask_key "$CURRENT_KEY")"
      echo "URL=${CURRENT_URL:-$DEFAULT_URL}"
      if [ "$check_file" = "$GLOBAL_CONFIG" ]; then
        echo "SCOPE=global"
      else
        echo "SCOPE=local"
      fi
      exit 0
    fi
  fi
done

echo "NEEDS_SETUP"
exit 0
