"""Setup and management for the TimeSentry Codex plugin.

Mirrors the Claude plugin's configure.sh so both plugins are set up the same
way. Writes ``KEY=VALUE`` lines to ``.timesentry`` in the current folder, or to
``~/.timesentry`` with ``--global``. The hook reads these files; it never
writes them.

Output lines match the Claude script: ``NEEDS_SETUP``, ``ALREADY_CONFIGURED``
with ``KEY=``, ``URL=`` and ``SCOPE=`` lines, and ``Updated``/``Deleted``/
``ERROR`` messages. The skill relays them to the user.
"""

from __future__ import annotations

import argparse
import os
import sys

LOCAL_NAME = ".timesentry"
DEFAULT_URL = "https://timesentry.ai"
KEY_NAME = "TIMESENTRY_AGENT_API_KEY"
URL_NAME = "TIMESENTRY_API_URL"


def _paths(global_scope):
    if global_scope:
        return os.path.join(os.path.expanduser("~"), LOCAL_NAME)
    return os.path.join(os.getcwd(), LOCAL_NAME)


def _read_value(path, key):
    if not os.path.isfile(path):
        return ""
    with open(path, "r", encoding="utf-8") as handle:
        for line in handle:
            if line.startswith(key + "="):
                return line.split("=", 1)[1].strip()
    return ""


def mask_key(key):
    return key[:12] + "..." if len(key) > 12 else key


def _ensure_gitignore():
    path = os.path.join(os.getcwd(), ".gitignore")
    if os.path.isfile(path):
        with open(path, "r", encoding="utf-8") as handle:
            lines = handle.read().splitlines()
        if LOCAL_NAME not in lines:
            with open(path, "a", encoding="utf-8", newline="\n") as handle:
                handle.write(LOCAL_NAME + "\n")
    else:
        with open(path, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(LOCAL_NAME + "\n")


def _write(path, key, url, global_scope):
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        handle.write("# TimeSentry Agent Configuration\n")
        handle.write(f"{KEY_NAME}={key}\n")
        handle.write(f"{URL_NAME}={url}\n")
    if not global_scope:
        _ensure_gitignore()


def status():
    found = False
    local = _paths(False)
    glob = _paths(True)
    for label, path, heading in (
        ("local", local, "Local Config (.timesentry):"),
        ("global", glob, "Global Config (~/.timesentry):"),
    ):
        if os.path.isfile(path):
            found = True
            key = _read_value(path, KEY_NAME)
            url = _read_value(path, URL_NAME)
            print(heading)
            print(f"  API Key: {mask_key(key) if key else 'not set'}")
            print(f"  API URL: {url or 'not set'}")
    if not found:
        print("Not configured. Run /timesentry to set up.")
    else:
        print("")
        print("Note: Local config takes precedence over global.")
    return 0


def reset(global_scope):
    path = _paths(global_scope)
    if os.path.isfile(path):
        os.remove(path)
        print("Deleted global ~/.timesentry config." if global_scope
              else "Deleted local .timesentry config.")
        print("Run /timesentry to set up again.")
    else:
        print("No .timesentry config to reset.")
    return 0


def set_key(key, url, global_scope):
    if not key.startswith("tsk_") or len(key) < 20:
        print("ERROR: Invalid API key. Must start with tsk_ and be at least 20 characters.")
        return 1
    path = _paths(global_scope)
    if not url:
        url = _read_value(path, URL_NAME) or DEFAULT_URL
    _write(path, key, url, global_scope)
    print("Updated global ~/.timesentry:" if global_scope else "Updated .timesentry:")
    print(f"  API Key: {mask_key(key)}")
    print(f"  API URL: {url}")
    print("")
    print("Restart the Codex session for the hooks to pick up the change.")
    return 0


def check_existing():
    for global_scope in (False, True):
        path = _paths(global_scope)
        key = _read_value(path, KEY_NAME)
        if key:
            print("ALREADY_CONFIGURED")
            print(f"KEY={mask_key(key)}")
            print(f"URL={_read_value(path, URL_NAME) or DEFAULT_URL}")
            print("SCOPE=global" if global_scope else "SCOPE=local")
            return 0
    print("NEEDS_SETUP")
    return 0


def main(argv=None):
    parser = argparse.ArgumentParser(prog="configure.py")
    parser.add_argument("command", nargs="?", choices=["status", "reset", "setup"])
    parser.add_argument("--apiKey", dest="key", default="")
    parser.add_argument("--apiUrl", dest="url", default="")
    parser.add_argument("--global", dest="global_scope", action="store_true")
    args = parser.parse_args(argv)

    if args.command == "status":
        return status()
    if args.command == "reset":
        return reset(args.global_scope)
    if args.key:
        return set_key(args.key, args.url, args.global_scope)
    return check_existing()


if __name__ == "__main__":
    sys.exit(main())
