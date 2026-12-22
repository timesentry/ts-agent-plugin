"""Tests for hooks/scripts/payload.py. Transcripts are synthetic."""

import json
import os
import sys

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "hooks", "scripts"))

import payload  # noqa: E402


def _line(**fields):
    return json.dumps(fields)


def _assistant(msg_id, model, usage, ts):
    return _line(type="assistant", timestamp=ts, message={
        "id": msg_id, "model": model, "usage": usage,
        "content": [{"type": "text", "text": "ok"}],
    })


USAGE = {"input_tokens": 10, "output_tokens": 100,
         "cache_read_input_tokens": 1000, "cache_creation_input_tokens": 50}


@pytest.fixture
def session(tmp_path):
    """A session transcript with one subagent, laid out like Claude Code's."""
    project = tmp_path / "projects" / "demo"
    project.mkdir(parents=True)
    transcript = project / "sess-1.jsonl"
    transcript.write_text("\n".join([
        _line(type="user", timestamp="2026-11-01T10:00:00Z", message={"content": "hi"}),
        _assistant("msg_1", "claude-opus-5-5", USAGE, "2026-11-01T10:00:05Z"),
        # Second content block of the same response: must not double-count.
        _assistant("msg_1", "claude-opus-5-5", USAGE, "2026-11-01T10:00:06Z"),
        # Idle gap of 2 hours before the next message.
        _assistant("msg_2", "claude-opus-5-5",
                   {"input_tokens": 1, "output_tokens": 2}, "2026-11-01T12:00:00Z"),
    ]) + "\n", encoding="utf-8")
    sub_dir = project / "sess-1" / "subagents"
    sub_dir.mkdir(parents=True)
    (sub_dir / "agent-a.jsonl").write_text("\n".join([
        _assistant("sub_1", "claude-haiku-4-5-20251001",
                   {"input_tokens": 5, "output_tokens": 7}, "2026-11-01T10:01:00Z"),
    ]) + "\n", encoding="utf-8")
    return transcript


def _sum_rows(rows, model, is_subagent):
    """Total one model's rows across hours, for assertions about the whole session."""
    total = {"message_count": 0, "input": 0, "output": 0, "cache_read": 0, "cache_write": 0}
    for r in rows:
        if r["model"] == model and r["is_subagent"] == is_subagent:
            for field in total:
                total[field] += r[field]
    return total


def test_usage_counts_each_message_once_and_splits_by_model(session):
    usage = payload.build_usage(str(session))

    opus = _sum_rows(usage["rows"], "claude-opus-5-5", False)
    assert opus["message_count"] == 2
    assert opus["input"] == 11           # 10 (msg_1, once) + 1 (msg_2)
    assert opus["output"] == 102         # 100 + 2
    assert opus["cache_read"] == 1000
    assert opus["cache_write"] == 50


def test_usage_is_bucketed_by_utc_hour_with_the_last_request_time(session):
    usage = payload.build_usage(str(session))

    opus_rows = sorted((r for r in usage["rows"] if r["model"] == "claude-opus-5-5"),
                       key=lambda r: r["hour"])
    # msg_1 (10:00:05-06) lands in the 10:00 bucket; msg_2 (12:00) in the 12:00 bucket.
    assert [r["hour"] for r in opus_rows] == ["2026-11-01T10:00:00+00:00", "2026-11-01T12:00:00+00:00"]
    assert opus_rows[0]["last_at"] == "2026-11-01T10:00:06+00:00"
    assert opus_rows[1]["last_at"] == "2026-11-01T12:00:00+00:00"
    assert opus_rows[0]["message_count"] == 1
    assert opus_rows[1]["message_count"] == 1


def test_subagent_usage_is_flagged_and_kept_separate(session):
    usage = payload.build_usage(str(session))

    haiku = [r for r in usage["rows"] if r["is_subagent"]]
    assert len(haiku) == 1
    assert haiku[0]["model"] == "claude-haiku-4-5-20251001"
    assert haiku[0]["input"] == 5 and haiku[0]["output"] == 7


def test_wall_time_counts_idle_gaps_but_active_time_does_not(session):
    usage = payload.build_usage(str(session))

    # 10:00:00 -> 12:00:00 is 7200s wall-clock.
    assert usage["wall_seconds"] == 7200
    # Active time drops the 2-hour gap (> 5 min) and keeps the short ones.
    assert usage["active_seconds"] < 7200
    assert usage["active_seconds"] > 0


def test_missing_subagent_directory_is_fine(tmp_path):
    transcript = tmp_path / "solo.jsonl"
    transcript.write_text(_assistant("m", "claude-opus-5-5", USAGE,
                                     "2026-11-01T10:00:00Z") + "\n", encoding="utf-8")

    usage = payload.build_usage(str(transcript))

    assert [r["is_subagent"] for r in usage["rows"]] == [False]


def test_malformed_lines_are_skipped(tmp_path):
    transcript = tmp_path / "bad.jsonl"
    transcript.write_text("\n".join([
        "{not json",
        "",
        _assistant("m", "claude-opus-5-5", USAGE, "2026-11-01T10:00:00Z"),
        "[1, 2, 3]",
    ]) + "\n", encoding="utf-8")

    usage = payload.build_usage(str(transcript))

    assert usage["rows"][0]["message_count"] == 1


def test_sanitize_remote_strips_credentials():
    assert payload.sanitize_remote("https://user:tok3n@github.com/acme/repo.git") == \
        "https://github.com/acme/repo.git"
    assert payload.sanitize_remote("https://github.com/acme/repo.git") == \
        "https://github.com/acme/repo.git"
    assert payload.sanitize_remote("git@github.com:acme/repo.git") == \
        "git@github.com:acme/repo.git"
    assert payload.sanitize_remote("") is None


def test_main_writes_full_payload_with_final_flag(session, tmp_path):
    out = tmp_path / "out.json"

    rc = payload.main([
        "--session-id", "sess-1",
        "--transcript", str(session),
        "--cwd", str(tmp_path),   # not a git repo: git fields must be null, not errors
        "--final",
        "--out", str(out),
    ])

    assert rc == 0
    doc = json.loads(out.read_text(encoding="utf-8"))
    assert doc["session_id"] == "sess-1"
    assert doc["final"] is True
    assert "user" in doc["transcript"]
    assert doc["usage"]["schema"] == "ts-agent-usage@1"
    assert doc["context"]["platform"] == "claude-code"
    assert doc["context"]["git_remote"] is None
    assert doc["context"]["git_branch"] is None
    assert doc["context"]["plugin_version"] == "1.0.0"


def test_main_defaults_final_to_false(session, tmp_path):
    out = tmp_path / "out.json"
    payload.main(["--session-id", "s", "--transcript", str(session), "--out", str(out)])
    assert json.loads(out.read_text(encoding="utf-8"))["final"] is False
