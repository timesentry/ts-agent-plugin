import os
import sys

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "scripts"))

import configure  # noqa: E402

KEY = "tsk_test_key_value_1234567890"


@pytest.fixture
def folders(tmp_path, monkeypatch):
    project = tmp_path / "project"
    home = tmp_path / "home"
    project.mkdir()
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("USERPROFILE", str(home))
    monkeypatch.chdir(project)
    return project, home


def test_fresh_folder_needs_setup(folders, capsys):
    assert configure.main([]) == 0
    assert capsys.readouterr().out.strip() == "NEEDS_SETUP"


def test_apikey_writes_local_config_and_gitignore(folders, capsys):
    project, _ = folders
    assert configure.main(["--apiKey", KEY]) == 0
    text = (project / ".timesentry").read_text(encoding="utf-8")
    assert f"TIMESENTRY_AGENT_API_KEY={KEY}" in text
    assert "TIMESENTRY_API_URL=https://timesentry.ai" in text
    assert ".timesentry" in (project / ".gitignore").read_text(encoding="utf-8").splitlines()
    assert "Updated .timesentry:" in capsys.readouterr().out


def test_global_key_goes_to_home_and_not_gitignore(folders):
    project, home = folders
    assert configure.main(["--apiKey", KEY, "--global"]) == 0
    assert (home / ".timesentry").is_file()
    assert not (project / ".timesentry").exists()
    assert not (project / ".gitignore").exists()


def test_already_configured_reports_masked_key_and_scope(folders, capsys):
    configure.main(["--apiKey", KEY])
    capsys.readouterr()
    configure.main([])
    lines = capsys.readouterr().out.splitlines()
    assert lines[0] == "ALREADY_CONFIGURED"
    assert lines[1] == "KEY=" + KEY[:12] + "..."
    assert lines[2] == "URL=https://timesentry.ai"
    assert lines[3] == "SCOPE=local"
    assert KEY not in "\n".join(lines)


def test_invalid_key_is_rejected_and_nothing_written(folders, capsys):
    project, _ = folders
    assert configure.main(["--apiKey", "short"]) == 1
    assert "ERROR: Invalid API key" in capsys.readouterr().out
    assert not (project / ".timesentry").exists()


def test_new_key_keeps_existing_url(folders):
    project, _ = folders
    configure.main(["--apiKey", KEY, "--apiUrl", "https://example.test"])
    configure.main(["--apiKey", "tsk_other_key_value_1234567890"])
    text = (project / ".timesentry").read_text(encoding="utf-8")
    assert "TIMESENTRY_API_URL=https://example.test" in text
    assert "tsk_other_key_value_1234567890" in text


def test_status_masks_key(folders, capsys):
    configure.main(["--apiKey", KEY])
    capsys.readouterr()
    configure.main(["status"])
    out = capsys.readouterr().out
    assert KEY not in out
    assert "API Key: " + KEY[:12] + "..." in out


def test_reset_deletes_local_config(folders, capsys):
    project, _ = folders
    configure.main(["--apiKey", KEY])
    capsys.readouterr()
    configure.main(["reset"])
    assert not (project / ".timesentry").exists()
    assert "Deleted local .timesentry config." in capsys.readouterr().out
