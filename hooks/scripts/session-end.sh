#!/bin/bash
# TimeSentry Plugin — SessionEnd hook
# Ships the session transcript to TimeSentry for async processing.
# Uses fire-and-forget (background curl) to avoid blocking exit.
# Must never exit nonzero — all errors are silently swallowed.

SCRIPT_DIR="$(dirname "$0")"
source "${SCRIPT_DIR}/lib.sh"

main() {
    # Read hook input from stdin
    INPUT=$(cat)

    TRANSCRIPT_PATH=$(ts_parse_json_field "$INPUT" "transcript_path")
    SESSION_ID=$(ts_parse_json_field "$INPUT" "session_id")
    CWD=$(ts_parse_json_field "$INPUT" "cwd")

    # Validate required fields
    if [ -z "$TRANSCRIPT_PATH" ] || [ -z "$SESSION_ID" ] || [ -z "$CWD" ]; then
        return 0
    fi

    # Find and load config
    CONFIG_FILE=$(ts_find_config "$CWD") || return 0
    ts_load_config "$CONFIG_FILE"

    [ -z "${TIMESENTRY_AGENT_API_KEY:-}" ] && return 0
    [ ! -f "$TRANSCRIPT_PATH" ] && return 0

    API_URL="${TIMESENTRY_API_URL:-https://timesentry.ai}"

    # Build JSON payload to a temp file (avoids Windows 32 KB arg-length limit)
    PAYLOAD_FILE=$(ts_build_json_payload "$SESSION_ID" "$TRANSCRIPT_PATH" "$CWD" "final")
    [ ! -s "$PAYLOAD_FILE" ] && { rm -f "$PAYLOAD_FILE"; return 0; }

    # Fire and forget — background the POST so we don't block session exit.
    # The backend returns 202 and processes async via Celery.
    (
      curl -s -X POST "${API_URL}/api/v2/agent-entities/sessions/" \
        -H "Authorization: Bearer ${TIMESENTRY_AGENT_API_KEY}" \
        -H "Content-Type: application/json" \
        -d "@${PAYLOAD_FILE}" \
        > /dev/null 2>&1
      rm -f "$PAYLOAD_FILE"
    ) &
}

main 2>/dev/null || true
exit 0
