#!/usr/bin/env python3
"""Build the TimeSentry session payload from a Claude Code transcript.

Called by stop.sh / session-end.sh. Writes one JSON document to --out:

    {
      "session_id": ..., "transcript": <raw JSONL>, "final": bool,
      "usage": {"schema": "ts-agent-usage@1", "rows": [...],
                "start_time": ..., "end_time": ..., "wall_seconds": n,
                "active_seconds": n},
      "context": {"cwd": ..., "git_remote": ..., "git_branch": ...,
                  "plugin_version": ..., "platform": "claude-code"}
    }

Token usage is read from message.usage and counted once per message id:
Claude Code writes one line per content block and every line repeats the
response's usage. Subagent transcripts (<session>/subagents/*.jsonl) are
included and flagged is_subagent.

Must never raise into the hook: the caller treats any failure as "send nothing".
"""

from __future__ import annotations

import argparse
import glob
import json
import os
import re
import subprocess
import sys
from datetime import datetime, timezone

SCHEMA = "ts-agent-usage@1"
# A gap between two transcript events longer than this is idle time, not work.
IDLE_GAP_SECONDS = 5 * 60
TOKEN_FIELDS = (
    ("input", "input_tokens"),
    ("output", "output_tokens"),
    ("cache_read", "cache_read_input_tokens"),
    ("cache_write", "cache_creation_input_tokens"),
)


def _parse_ts(value):
    if not isinstance(value, str) or not value:
        return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    # Always aware (UTC when the transcript gives no offset) so events compare safely.
    return parsed if parsed.tzinfo is not None else parsed.replace(tzinfo=timezone.utc)


def _hour_floor(moment):
    """UTC hour a transcript event belongs to (naive timestamps count as UTC)."""
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=timezone.utc)
    return moment.astimezone(timezone.utc).replace(minute=0, second=0, microsecond=0)


def _iter_lines(path):
    try:
        with open(path, "r", encoding="utf-8", errors="replace") as handle:
            for raw in handle:
                raw = raw.strip()
                if not raw:
                    continue
                try:
                    yield json.loads(raw)
                except json.JSONDecodeError:
                    continue
    except OSError:
        return


def scan_transcript(path, is_subagent, usage_by_key, timestamps):
    """Collect per-message usage and event timestamps from one JSONL file."""
    for line_no, entry in enumerate(_iter_lines(path)):
        if not isinstance(entry, dict):
            continue
        ts = _parse_ts(entry.get("timestamp"))
        if ts is not None:
            timestamps.append(ts)
        msg = entry.get("message") if isinstance(entry.get("message"), dict) else {}
        usage = msg.get("usage") or entry.get("usage")
        if not isinstance(usage, dict):
            continue
        model = msg.get("model") or entry.get("model") or "unknown"
        key = (
            is_subagent,
            msg.get("id") or entry.get("uuid") or f"{path}:{line_no}",
        )
        usage_by_key[key] = (model, usage, ts)


def find_subagent_files(transcript_path):
    base, ext = os.path.splitext(transcript_path)
    if ext != ".jsonl":
        return []
    return sorted(glob.glob(os.path.join(base, "subagents", "*.jsonl")))


def build_usage(transcript_path):
    usage_by_key = {}
    timestamps = []
    scan_transcript(transcript_path, False, usage_by_key, timestamps)
    for sub in find_subagent_files(transcript_path):
        scan_transcript(sub, True, usage_by_key, timestamps)

    # One row per (model, subagent, UTC hour). The backend prices each row at its
    # last request time, so the hour is the granularity at which cost is kept.
    rows = {}
    row_latest = {}
    for (is_subagent, _key), (model, usage, ts) in usage_by_key.items():
        hour = _hour_floor(ts) if ts is not None else None
        row_key = (model, is_subagent, hour)
        row = rows.setdefault(row_key, {
            "model": model,
            "is_subagent": is_subagent,
            "hour": hour.isoformat() if hour is not None else None,
            "last_at": None,
            "input": 0,
            "output": 0,
            "cache_read": 0,
            "cache_write": 0,
            "message_count": 0,
        })
        row["message_count"] += 1
        if ts is not None and (row_latest.get(row_key) is None or ts > row_latest[row_key]):
            row_latest[row_key] = ts
            row["last_at"] = ts.isoformat()
        for field, api_name in TOKEN_FIELDS:
            row[field] += _as_int(usage.get(api_name))

    timestamps.sort()
    wall_seconds = 0
    active_seconds = 0.0
    start_time = end_time = None
    if timestamps:
        start_time, end_time = timestamps[0], timestamps[-1]
        wall_seconds = max(0, int((end_time - start_time).total_seconds()))
        for prev, cur in zip(timestamps, timestamps[1:]):
            gap = (cur - prev).total_seconds()
            if 0 < gap <= IDLE_GAP_SECONDS:
                active_seconds += gap

    return {
        "schema": SCHEMA,
        "rows": sorted(rows.values(),
                       key=lambda r: (r["hour"] or "", r["is_subagent"], r["model"])),
        "start_time": start_time.isoformat() if start_time else None,
        "end_time": end_time.isoformat() if end_time else None,
        "wall_seconds": wall_seconds,
        "active_seconds": int(round(active_seconds)),
    }


def _as_int(value):
    try:
        return max(0, int(value or 0))
    except (TypeError, ValueError):
        return 0


_CRED_RE = re.compile(r"^(\w+://)[^/@]+@")


def sanitize_remote(url):
    """Drop user:password@ from an https remote before it leaves the machine."""
    if not url:
        return None
    return _CRED_RE.sub(r"\1", url.strip())


def _git(cwd, *args):
    try:
        out = subprocess.run(
            ["git", "-C", cwd, *args],
            capture_output=True, text=True, timeout=3, check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    value = out.stdout.strip()
    return value if out.returncode == 0 and value else None


def build_context(cwd):
    plugin_json = os.path.join(os.path.dirname(__file__), "..", "..", ".claude-plugin", "plugin.json")
    version = None
    try:
        with open(plugin_json, "r", encoding="utf-8") as handle:
            version = json.load(handle).get("version")
    except (OSError, ValueError):
        pass
    return {
        "cwd": cwd,
        "git_remote": sanitize_remote(_git(cwd, "remote", "get-url", "origin")) if cwd else None,
        "git_branch": _git(cwd, "branch", "--show-current") if cwd else None,
        "plugin_version": version,
        "platform": "claude-code",
    }


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument("--session-id", required=True)
    parser.add_argument("--transcript", required=True)
    parser.add_argument("--cwd", default="")
    parser.add_argument("--final", action="store_true")
    parser.add_argument("--out", required=True)
    args = parser.parse_args(argv)

    with open(args.transcript, "r", encoding="utf-8", errors="replace") as handle:
        transcript = handle.read()

    payload = {
        "session_id": args.session_id,
        "transcript": transcript,
        "final": bool(args.final),
        "usage": build_usage(args.transcript),
        "context": build_context(args.cwd),
    }
    with open(args.out, "w", encoding="utf-8") as handle:
        json.dump(payload, handle)
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception:  # noqa: BLE001 — hooks must never break a session
        sys.exit(1)
