"""Build the TimeSentry session payload from a Codex rollout file.

A Codex rollout is a JSONL log per session. Two layouts have been seen:

* ``token_usage_record`` lines, one per model response, with that response's
  ``usage`` block. Used when present.
* ``event_msg`` lines with ``type == "token_count"``, whose
  ``info.total_token_usage`` is cumulative. Per-response usage is the difference
  between consecutive totals. Used only when the file has no usage records, so
  the same tokens are never counted twice.

The model comes from the latest ``turn_context`` line. Codex's ``input_tokens``
includes cached input, so the uncached part is sent as ``input`` and the cached
part as ``cache_read``. Reasoning tokens are already inside ``output_tokens``.

The format is not a stable interface (OpenAI says so), so every field is read
defensively and an unknown shape yields no usage rows rather than an error.
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from datetime import datetime, timezone

SCHEMA = "ts-agent-usage@1"
PLATFORM = "codex"
PLUGIN_VERSION = "0.1.0"
# A gap longer than this between two events is idle time, not work.
IDLE_GAP_SECONDS = 5 * 60
UNKNOWN_MODEL = "unknown"


def _parse_ts(value):
    if not isinstance(value, str) or not value:
        return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    return parsed if parsed.tzinfo is not None else parsed.replace(tzinfo=timezone.utc)


def _hour_floor(moment):
    return moment.astimezone(timezone.utc).replace(minute=0, second=0, microsecond=0)


def _int(value):
    try:
        return max(0, int(value))
    except (TypeError, ValueError):
        return 0


def _read_events(path):
    events = []
    with open(path, "r", encoding="utf-8", errors="replace") as handle:
        for line in handle:
            line = line.strip()
            if not line:
                continue
            try:
                event = json.loads(line)
            except ValueError:
                continue
            if isinstance(event, dict):
                events.append(event)
    return events


def _usage_from_record(event):
    """(input, cached, output, cache_write) from a token_usage_record line."""
    usage = (event.get("payload") or {}).get("usage")
    if not isinstance(usage, dict):
        return None
    return (
        _int(usage.get("input_tokens")),
        _int(usage.get("cached_input_tokens")),
        _int(usage.get("output_tokens")),
        _int(usage.get("cache_write_input_tokens")),
    )


def build_usage(path):
    """The ``ts-agent-usage@1`` block for one rollout file."""
    events = _read_events(path)
    use_records = any(e.get("type") == "token_usage_record" for e in events)

    model = UNKNOWN_MODEL
    previous_total = None
    buckets = {}  # (model, hour) -> totals
    stamps = []

    for event in events:
        moment = _parse_ts(event.get("timestamp"))
        if moment is not None:
            stamps.append(moment)
        kind = event.get("type")
        payload = event.get("payload") or {}

        if kind == "turn_context":
            seen = payload.get("model")
            if isinstance(seen, str) and seen:
                model = seen
            continue
        if moment is None:
            continue

        sample = None
        if use_records and kind == "token_usage_record":
            sample = _usage_from_record(event)
        elif not use_records and kind == "event_msg" and payload.get("type") == "token_count":
            total = (payload.get("info") or {}).get("total_token_usage")
            if isinstance(total, dict):
                current = (
                    _int(total.get("input_tokens")),
                    _int(total.get("cached_input_tokens")),
                    _int(total.get("output_tokens")),
                    0,
                )
                if previous_total is None:
                    sample = current
                else:
                    sample = tuple(max(0, c - p) for c, p in zip(current, previous_total))
                previous_total = current
        if sample is None:
            continue

        raw_input, cached, output, cache_write = sample
        hour = _hour_floor(moment)
        bucket = buckets.setdefault(
            (model, hour),
            {"input": 0, "output": 0, "cache_read": 0, "cache_write": 0,
             "message_count": 0, "last_at": moment},
        )
        bucket["input"] += max(0, raw_input - cached)
        bucket["output"] += output
        bucket["cache_read"] += cached
        bucket["cache_write"] += cache_write
        bucket["message_count"] += 1
        if moment > bucket["last_at"]:
            bucket["last_at"] = moment

    rows = []
    for (row_model, hour), bucket in sorted(buckets.items(), key=lambda kv: (kv[0][1], kv[0][0])):
        rows.append({
            "model": row_model,
            "is_subagent": False,
            "hour": hour.isoformat(),
            "last_at": bucket["last_at"].isoformat(),
            "message_count": bucket["message_count"],
            "input": bucket["input"],
            "output": bucket["output"],
            "cache_read": bucket["cache_read"],
            "cache_write": bucket["cache_write"],
        })

    stamps.sort()
    wall = int((stamps[-1] - stamps[0]).total_seconds()) if len(stamps) > 1 else 0
    active = 0
    for earlier, later in zip(stamps, stamps[1:]):
        gap = (later - earlier).total_seconds()
        if gap <= IDLE_GAP_SECONDS:
            active += int(gap)

    return {
        "schema": SCHEMA,
        "rows": rows,
        "wall_seconds": wall,
        "active_seconds": active,
    }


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
    """Where the session ran: folder, git remote and branch, and plugin identity."""
    return {
        "cwd": cwd or "",
        "git_remote": sanitize_remote(_git(cwd, "remote", "get-url", "origin")) if cwd else None,
        "git_branch": _git(cwd, "branch", "--show-current") if cwd else None,
        "plugin_version": PLUGIN_VERSION,
        "platform": PLATFORM,
    }


def build_payload(session_id, transcript_path, cwd="", final=False):
    """The full JSON body posted to /api/v2/agent-entities/sessions/."""
    with open(transcript_path, "r", encoding="utf-8", errors="replace") as handle:
        transcript = handle.read()
    return {
        "session_id": session_id,
        "transcript": transcript,
        "final": bool(final),
        "usage": build_usage(transcript_path),
        "context": build_context(cwd),
    }


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument("--session-id", required=True)
    parser.add_argument("--transcript", required=True)
    parser.add_argument("--cwd", default="")
    parser.add_argument("--final", action="store_true")
    parser.add_argument("--out", required=True)
    args = parser.parse_args(argv)
    payload = build_payload(args.session_id, args.transcript, args.cwd, args.final)
    with open(args.out, "w", encoding="utf-8") as handle:
        json.dump(payload, handle)
    return 0


if __name__ == "__main__":
    sys.exit(main())
