#!/bin/bash
# TimeSentry Plugin — Configuration script
# Handles all /timesentry operations: setup, --key, --url, status, reset
# Designed to be called directly from the skill with $ARGUMENTS passed through.

set -euo pipefail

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
CMD=""

while [ $# -gt 0 ]; do
  case "$1" in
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

# --key provided: write config immediately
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
  echo "Run /reload-plugins or restart the session for hooks to pick up the change."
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
