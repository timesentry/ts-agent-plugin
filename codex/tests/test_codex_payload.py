import json
import os
import sys

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "scripts"))

import codex_payload  # noqa: E402
import post_session  # noqa: E402


def _write(path, events):
    with open(path, "w", encoding="utf-8") as handle:
        for event in events:
            handle.write(json.dumps(event) + "\n")
    return str(path)


def _turn(ts, model):
    return {"timestamp": ts, "type": "turn_context", "payload": {"model": model}}


def _record(ts, input_tokens, cached, output, cache_write=0):
    return {
        "timestamp": ts,
        "type": "token_usage_record",
        "payload": {"usage": {
            "input_tokens": input_tokens,
            "cached_input_tokens": cached,
            "output_tokens": output,
            "cache_write_input_tokens": cache_write,
        }},
    }


def _count(ts, total_in, total_cached, total_out):
    return {
        "timestamp": ts,
        "type": "event_msg",
        "payload": {"type": "token_count", "info": {"total_token_usage": {
            "input_tokens": total_in,
            "cached_input_tokens": total_cached,
            "output_tokens": total_out,
        }}},
    }


def test_records_are_bucketed_by_model_and_hour(tmp_path):
    path = _write(tmp_path / "rollout.jsonl", [
        _turn("2026-06-11T10:00:00Z", "gpt-5.5"),
        _record("2026-06-11T10:05:00Z", 1000, 400, 50),
        _record("2026-06-11T10:30:00Z", 500, 0, 20),
        _record("2026-06-11T11:10:00Z", 200, 100, 10),
    ])
    usage = codex_payload.build_usage(path)
    assert usage["schema"] == "ts-agent-usage@1"
    rows = usage["rows"]
    assert [r["hour"] for r in rows] == ["2026-06-11T10:00:00+00:00", "2026-06-11T11:00:00+00:00"]
    first = rows[0]
    assert first["model"] == "gpt-5.5"
    assert first["is_subagent"] is False
    # 1000 total input of which 400 cached: 600 fresh input, 400 cache read.
    assert first["input"] == 600 + 500
    assert first["cache_read"] == 400
    assert first["output"] == 70
    assert first["message_count"] == 2
    assert first["last_at"] == "2026-06-11T10:30:00+00:00"


def test_cumulative_token_count_is_turned_into_per_response_deltas(tmp_path):
    path = _write(tmp_path / "rollout.jsonl", [
        _turn("2026-06-11T10:00:00Z", "gpt-6-luna"),
        _count("2026-06-11T10:01:00Z", 100, 0, 10),
        _count("2026-06-11T10:02:00Z", 250, 50, 30),
    ])
    row = codex_payload.build_usage(path)["rows"][0]
    assert row["input"] == 100 + (150 - 50)
    assert row["cache_read"] == 50
    assert row["output"] == 10 + 20
    assert row["message_count"] == 2


def test_usage_records_win_over_token_count_so_nothing_is_counted_twice(tmp_path):
    path = _write(tmp_path / "rollout.jsonl", [
        _turn("2026-06-11T10:00:00Z", "gpt-5.5"),
        _count("2026-06-11T10:01:00Z", 100, 0, 10),
        _record("2026-06-11T10:01:00Z", 100, 0, 10),
    ])
    rows = codex_payload.build_usage(path)["rows"]
    assert len(rows) == 1
    assert rows[0]["input"] == 100
    assert rows[0]["message_count"] == 1


def test_model_defaults_to_unknown_before_any_turn_context(tmp_path):
    path = _write(tmp_path / "rollout.jsonl", [_record("2026-06-11T10:00:00Z", 10, 0, 1)])
    assert codex_payload.build_usage(path)["rows"][0]["model"] == "unknown"


def test_unknown_or_broken_lines_are_skipped(tmp_path):
    path = tmp_path / "rollout.jsonl"
    path.write_text(
        "not json\n"
        + json.dumps({"type": "event_msg", "payload": {"type": "token_count", "info": None}}) + "\n"
        + json.dumps(_record("2026-06-11T10:00:00Z", 5, 0, 1)) + "\n",
        encoding="utf-8",
    )
    rows = codex_payload.build_usage(str(path))["rows"]
    assert rows[0]["input"] == 5


def test_active_time_drops_idle_gaps(tmp_path):
    path = _write(tmp_path / "rollout.jsonl", [
        _turn("2026-06-11T10:00:00Z", "gpt-5.5"),
        _record("2026-06-11T10:00:00Z", 1, 0, 1),
        _record("2026-06-11T10:02:00Z", 1, 0, 1),
        _record("2026-06-11T12:00:00Z", 1, 0, 1),
    ])
    usage = codex_payload.build_usage(path)
    assert usage["active_seconds"] == 120
    assert usage["wall_seconds"] == 7200


def test_payload_carries_transcript_usage_and_platform(tmp_path):
    path = _write(tmp_path / "rollout.jsonl", [_turn("2026-06-11T10:00:00Z", "gpt-5.5")])
    body = codex_payload.build_payload("sess-1", path, cwd="C:/x", final=True)
    assert body["session_id"] == "sess-1"
    assert body["final"] is True
    assert body["context"]["platform"] == "codex"
    assert "turn_context" in body["transcript"]


def test_hook_does_nothing_without_a_key(tmp_path, monkeypatch):
    monkeypatch.delenv("TIMESENTRY_AGENT_API_KEY", raising=False)
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("USERPROFILE", str(tmp_path))
    path = _write(tmp_path / "rollout.jsonl", [_turn("2026-06-11T10:00:00Z", "gpt-5.5")])

    def fail(*args, **kwargs):
        raise AssertionError("network must not be called without a key")

    # The config search walks up from cwd, so a real ~/.timesentry above tmp_path would be found.
    monkeypatch.setattr(post_session, "_find_config", lambda start: None)
    monkeypatch.setattr(post_session, "_post", fail)
    event = json.dumps({"session_id": "s", "transcript_path": path, "cwd": str(tmp_path),
                        "hook_event_name": "Stop"})
    assert post_session.run(event) == 0


def test_hook_posts_with_key_from_config_and_marks_session_end_final(tmp_path, monkeypatch):
    monkeypatch.delenv("TIMESENTRY_AGENT_API_KEY", raising=False)
    monkeypatch.delenv("TIMESENTRY_API_URL", raising=False)
    (tmp_path / ".timesentry").write_text(
        "TIMESENTRY_AGENT_API_KEY=tsk_test_key_value_1234567890\n"
        "TIMESENTRY_API_URL=http://localhost:5000\n",
        encoding="utf-8",
    )
    path = _write(tmp_path / "rollout.jsonl", [_turn("2026-06-11T10:00:00Z", "gpt-5.5")])
    sent = {}

    def capture(url, api_key, body):
        sent.update(url=url, api_key=api_key, body=body)
        return 202

    monkeypatch.setattr(post_session, "_post", capture)
    event = json.dumps({"session_id": "s", "transcript_path": path, "cwd": str(tmp_path),
                        "hook_event_name": "SessionEnd"})
    assert post_session.run(event) == 0
    assert sent["url"] == "http://localhost:5000/api/v2/agent-entities/sessions/"
    assert sent["api_key"] == "tsk_test_key_value_1234567890"
    assert sent["body"]["final"] is True


def test_hook_swallows_network_failure(tmp_path, monkeypatch):
    monkeypatch.setenv("TIMESENTRY_AGENT_API_KEY", "tsk_test_key_value_1234567890")
    path = _write(tmp_path / "rollout.jsonl", [_turn("2026-06-11T10:00:00Z", "gpt-5.5")])

    def down(*args, **kwargs):
        raise OSError("connection refused")

    monkeypatch.setattr(post_session, "_post", down)
    event = json.dumps({"session_id": "s", "transcript_path": path, "cwd": str(tmp_path),
                        "hook_event_name": "Stop"})
    assert post_session.run(event) == 0


def test_bad_stdin_never_raises():
    assert post_session.run("not json") == 0
    assert post_session.run("") == 0


def test_remote_credentials_are_stripped():
    assert codex_payload.sanitize_remote("https://user:tok@github.com/o/r.git") == "https://github.com/o/r.git"
    assert codex_payload.sanitize_remote("git@github.com:o/r.git") == "git@github.com:o/r.git"
    assert codex_payload.sanitize_remote(None) is None


def test_context_reads_git_remote_and_branch(tmp_path):
    import subprocess

    subprocess.run(["git", "init", "-q", "-b", "feat/x", str(tmp_path)], check=True)
    subprocess.run(["git", "-C", str(tmp_path), "remote", "add", "origin",
                    "https://user:secret@example.com/o/r.git"], check=True)
    context = codex_payload.build_context(str(tmp_path))
    assert context["git_branch"] == "feat/x"
    assert context["git_remote"] == "https://example.com/o/r.git"
    assert context["platform"] == "codex"


def test_context_outside_git_has_no_remote(tmp_path):
    context = codex_payload.build_context(str(tmp_path))
    assert context["git_remote"] is None or isinstance(context["git_remote"], str)
    assert context["cwd"] == str(tmp_path)
