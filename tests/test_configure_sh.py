"""configure.sh --setup-code: the key goes to the config file, never to stdout."""

import json
import os
import shutil
import subprocess
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parent.parent / "hooks" / "scripts" / "configure.sh"
KEY = "tsk_" + "a" * 40
CODE = "c" * 32


def _bash():
    # On Windows a bare "bash" can be WSL's; use Git's.
    if os.name == "nt":
        git = shutil.which("git")
        for parent in Path(git).resolve().parents if git else ():
            if (parent / "bin" / "bash.exe").exists():
                return str(parent / "bin" / "bash.exe")
    return shutil.which("bash")


BASH = _bash()
pytestmark = pytest.mark.skipif(BASH is None, reason="needs bash")


@pytest.fixture
def server():
    seen = []

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            seen.append((self.path, body))
            ok = body.get("setup_code") == CODE
            out = {"api_key": KEY, "agent_id": "1", "agent_name": "Claude",
                   "company_name": "Acme", "tracking_mode": "timekeeper"} if ok else {"message": "no"}
            data = json.dumps(out).encode()
            self.send_response(200 if ok else 400)
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def log_message(self, *args):
            pass

    httpd = HTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{httpd.server_port}", seen
    httpd.shutdown()


def _run(tmp_path, *args):
    """Run the script with a throwaway HOME, so no real config is touched."""
    home, project = tmp_path / "home", tmp_path / "project"
    home.mkdir(exist_ok=True)
    project.mkdir(exist_ok=True)
    result = subprocess.run([BASH, SCRIPT.as_posix(), *args], cwd=project, text=True,
                            capture_output=True, env={**os.environ, "HOME": home.as_posix()})
    return result, home / ".timesentry", project / ".timesentry"


def test_setup_code_writes_global_config_without_showing_the_key(tmp_path, server):
    url, seen = server
    result, global_config, local_config = _run(
        tmp_path, "--global", "--setup-code", CODE, "--apiUrl", url)
    assert result.returncode == 0, result.stdout + result.stderr
    assert seen == [("/api/v2/agent-entities/setup/exchange/", {"setup_code": CODE})]
    assert f"TIMESENTRY_AGENT_API_KEY={KEY}" in global_config.read_text()
    assert f"TIMESENTRY_API_URL={url}" in global_config.read_text()
    assert not local_config.exists()
    assert KEY not in result.stdout + result.stderr
    assert "as your own time" in result.stdout and "Acme" in result.stdout


def test_refused_code_keeps_the_existing_config(tmp_path, server):
    url, _ = server
    _, global_config, _ = _run(tmp_path, "--global", "--apiKey", KEY)
    before = global_config.read_text()
    result, _, _ = _run(tmp_path, "--global", "--setup-code", "d" * 32, "--apiUrl", url)
    assert result.returncode == 1 and "ERROR" in result.stdout
    assert global_config.read_text() == before


def test_refused_code_leaves_no_empty_config(tmp_path, server):
    url, _ = server
    result, _, local_config = _run(tmp_path, "--setup-code", "d" * 32, "--apiUrl", url)
    assert result.returncode == 1 and not local_config.exists()


def test_malformed_code_is_never_sent(tmp_path, server):
    url, seen = server
    result, _, _ = _run(tmp_path, "--setup-code", 'not a "code"', "--apiUrl", url)
    assert result.returncode == 1 and seen == []


def test_project_setup_is_gitignored(tmp_path, server):
    url, _ = server
    result, _, local_config = _run(tmp_path, "--setup-code", CODE, "--apiUrl", url)
    assert result.returncode == 0 and KEY in local_config.read_text()
    assert ".timesentry" in (tmp_path / "project" / ".gitignore").read_text()
