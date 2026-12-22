#!/bin/bash
# TimeSentry Plugin — Shared utility functions
# Sourced by session-start.sh, session-end.sh, and stop.sh

# ── JSON Parsing ────────────────────────────────────────────────────────────
# Extract a string field from JSON input without requiring jq.
# Usage: ts_parse_json_field "$JSON_STRING" "field_name"
ts_parse_json_field() {
    local input="$1" field="$2"
    echo "$input" | grep -o "\"${field}\"[[:space:]]*:[[:space:]]*\"[^\"]*\"" | sed 's/.*:.*"\(.*\)"/\1/' || true
}

# ── Config Discovery ───────────────────────────────────────────────────────
# Walk up the directory tree from CWD to find .timesentry, with home fallback.
# Prints the config file path on success, returns 1 if not found.
# Usage: CONFIG=$(ts_find_config "$CWD") || exit 0
ts_find_config() {
    local search_dir="$1"
    while [ -n "$search_dir" ]; do
        if [ -f "${search_dir}/.timesentry" ]; then
            echo "${search_dir}/.timesentry"
            return 0
        fi
        local parent
        parent=$(dirname "$search_dir")
        [ "$parent" = "$search_dir" ] && break
        search_dir="$parent"
    done
    # Fallback to home directory
    if [ -f "$HOME/.timesentry" ]; then
        echo "$HOME/.timesentry"
        return 0
    fi
    return 1
}

# ── Config Loading ─────────────────────────────────────────────────────────
# Parse KEY=value config file into environment variables.
# Skips comments (#) and empty lines. Trims whitespace.
# Usage: ts_load_config "/path/to/.timesentry"
ts_load_config() {
    local config_file="$1"
    while IFS='=' read -r key value; do
        [[ -z "$key" || "$key" =~ ^# ]] && continue
        key=$(echo "$key" | xargs)
        value=$(echo "$value" | xargs)
        export "${key}=${value}"
    done < "$config_file"
}

# ── JSON Payload Construction ──────────────────────────────────────────────
# Build a properly-escaped JSON payload from session_id and transcript file.
# Writes to a temp file to avoid shell argument-length limits on Windows
# (~32 KB), which silently truncates large transcripts passed via curl -d.
# Usage: PAYLOAD_FILE=$(ts_build_json_payload "$SESSION_ID" "$TRANSCRIPT_PATH" "$CWD" "final|stop")
#        curl ... -d "@${PAYLOAD_FILE}" && rm -f "$PAYLOAD_FILE"
# The payload itself is built by payload.py (usage block, subagents, git context).
#
# Python is probed rather than assumed: on Windows, `python3` and `python` can be
# Microsoft Store stubs that exit non-zero with a message, which the old
# two-command fallback could not tell apart from a working interpreter.
ts_find_python() {
    local candidate
    for candidate in python3 python py; do
        if "$candidate" -c "import sys; sys.exit(0 if sys.version_info >= (3, 8) else 1)" >/dev/null 2>&1; then
            echo "$candidate"
            return 0
        fi
    done
    return 1
}

ts_build_json_payload() {
    local session_id="$1" transcript_path="$2" cwd="${3:-}" mode="${4:-stop}"
    local payload_file python_bin script_dir final_flag=""
    payload_file=$(mktemp "${TMPDIR:-/tmp}/ts-payload.XXXXXX") || return 1
    python_bin=$(ts_find_python) || { echo ""; return 0; }
    script_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
    [ "$mode" = "final" ] && final_flag="--final"
    "$python_bin" "${script_dir}/payload.py" \
        --session-id "$session_id" \
        --transcript "$transcript_path" \
        --cwd "$cwd" \
        $final_flag \
        --out "$payload_file" >/dev/null 2>&1 || { rm -f "$payload_file"; echo ""; return 0; }
    # Return the temp file path (empty string when the payload could not be built)
    echo "$payload_file"
}
