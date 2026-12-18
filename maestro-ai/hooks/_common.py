"""Helpers shared by the maestro-ai hooks.

Every hook reads one JSON object from stdin and, when it has something to say, writes
one JSON object to stdout. Bad input never breaks the session: it is treated as empty.
"""
from __future__ import annotations

import json
import os
import sys
import tempfile
from typing import Any, Dict, Optional, TextIO

# Folder where maestro-ai keeps its own state (preferences, markers, counters).
STATE_FOLDER_NAME = ".maestro-ai"


def read_input(stream: Optional[TextIO] = None) -> Dict[str, Any]:
    """Returns the hook payload as a dict; anything that is not a JSON object gives {}."""
    try:
        data = json.load(stream if stream is not None else sys.stdin)
    except Exception:
        return {}
    return data if isinstance(data, dict) else {}


def env_int(name: str, default: int, environ: Optional[Dict[str, str]] = None) -> int:
    """Reads a positive integer from the environment; missing, invalid or <= 0 gives `default`."""
    env = os.environ if environ is None else environ
    try:
        value = int(env.get(name, default))
    except (TypeError, ValueError):
        return default
    return value if value > 0 else default


def hook_output(event: str, **fields: Any) -> Dict[str, Any]:
    """Builds the `hookSpecificOutput` object Claude Code expects from a hook."""
    return {"hookSpecificOutput": dict({"hookEventName": event}, **fields)}


def context_output(event: str, text: str) -> Dict[str, Any]:
    """Output that adds `text` to the model's context."""
    return hook_output(event, additionalContext=text)


def permission_output(decision: str, reason: str) -> Dict[str, Any]:
    """PreToolUse output that allows, asks or denies the tool call."""
    return hook_output("PreToolUse", permissionDecision=decision, permissionDecisionReason=reason)


def write_output(output: Optional[Dict[str, Any]], stream: Optional[TextIO] = None) -> None:
    """Prints the output as JSON; None prints nothing (the hook stays silent)."""
    if output is not None:
        print(json.dumps(output), file=stream if stream is not None else sys.stdout)


def state_folder(home: Optional[str] = None) -> str:
    """~/.maestro-ai, or the same folder under `home`."""
    return os.path.join(home if home is not None else os.path.expanduser("~"), STATE_FOLDER_NAME)


def write_json_atomic(path: str, data: Any) -> None:
    """Writes JSON through a temporary file and `os.replace`, creating the folder as 0700.

    A reader never sees a half-written file, and an existing symlink at `path` is replaced,
    not followed. Raises OSError when the file cannot be written.
    """
    folder = os.path.dirname(path)
    os.makedirs(folder, mode=0o700, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=folder, prefix=".tmp-")
    try:
        with os.fdopen(fd, "w") as f:
            json.dump(data, f)
        os.replace(tmp, path)
    except OSError:
        try:
            os.remove(tmp)
        except OSError:
            pass
        raise


def read_small_json(path: str, max_bytes: int = 4096) -> Optional[Dict[str, Any]]:
    """Reads a small JSON object from a regular file (no symlink); anything else gives None."""
    try:
        if os.path.islink(path) or not os.path.isfile(path) or os.path.getsize(path) > max_bytes:
            return None
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError):
        return None
    return data if isinstance(data, dict) else None
