"""Codex hook entry point: send the current session to TimeSentry.

Runs on Stop and SessionEnd. Codex passes one JSON object on stdin with
session_id, transcript_path, cwd and hook_event_name. The API key and URL come
from a ``.timesentry`` file (walking up from cwd, then the home directory) or
from the environment. Missing config or any failure exits 0 silently so the hook
never disrupts a Codex session.
"""

from __future__ import annotations

import json
import os
import sys
import urllib.error
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import codex_payload  # noqa: E402

DEFAULT_API_URL = "https://timesentry.ai"
TIMEOUT_SECONDS = 20


def _find_config(start):
    current = os.path.abspath(start or os.getcwd())
    while True:
        candidate = os.path.join(current, ".timesentry")
        if os.path.isfile(candidate):
            return candidate
        parent = os.path.dirname(current)
        if parent == current:
            break
        current = parent
    home = os.path.join(os.path.expanduser("~"), ".timesentry")
    return home if os.path.isfile(home) else None


def _read_config(path):
    values = {}
    if not path:
        return values
    with open(path, "r", encoding="utf-8") as handle:
        for line in handle:
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, _, value = line.partition("=")
            values[key.strip()] = value.strip()
    return values


def _settings(cwd):
    config = _read_config(_find_config(cwd))
    api_key = os.environ.get("TIMESENTRY_AGENT_API_KEY") or config.get("TIMESENTRY_AGENT_API_KEY", "")
    api_url = os.environ.get("TIMESENTRY_API_URL") or config.get("TIMESENTRY_API_URL") or DEFAULT_API_URL
    return api_key, api_url.rstrip("/")


def _post(url, api_key, body):
    data = json.dumps(body).encode("utf-8")
    request = urllib.request.Request(
        url,
        data=data,
        method="POST",
        headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
    )
    with urllib.request.urlopen(request, timeout=TIMEOUT_SECONDS) as response:
        return response.status


def run(stdin_text):
    try:
        event = json.loads(stdin_text or "{}")
    except ValueError:
        return 0
    session_id = event.get("session_id")
    transcript_path = event.get("transcript_path")
    cwd = event.get("cwd") or ""
    if not session_id or not transcript_path or not os.path.isfile(transcript_path):
        return 0

    api_key, api_url = _settings(cwd)
    if not api_key:
        return 0

    final = event.get("hook_event_name") == "SessionEnd"
    try:
        body = codex_payload.build_payload(session_id, transcript_path, cwd, final)
        _post(f"{api_url}/api/v2/agent-entities/sessions/", api_key, body)
    except (OSError, ValueError, urllib.error.URLError):
        return 0
    return 0


def main():
    try:
        return run(sys.stdin.read())
    except Exception:  # The hook must never break a Codex session.
        return 0


if __name__ == "__main__":
    sys.exit(main())
