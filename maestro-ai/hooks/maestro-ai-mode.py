#!/usr/bin/env python3
"""SessionStart: tells the main session when to use the maestro-ai agents.

The mode comes from, in this order:
  1. the override file ~/.maestro-ai/preferences.json (written by /maestro-ai:mode),
  2. the plugin option `maestro_mode` (asked when the plugin is enabled, editable in /config;
     Claude Code exports it to hooks as CLAUDE_PLUGIN_OPTION_MAESTRO_MODE),
  3. the default, "complex".

Modes:
  complex  use the agents only for complex tasks (default)
  always   use the agents for every development task
  ask      on a new session, ask once with buttons whether to use them
  manual   do not use them unless the user asks

Command line (used by /maestro-ai:mode):
  maestro-ai-mode.py --show | --set <mode> | --reset
"""
from __future__ import annotations

import os
import sys
import time
from typing import List, Optional, Tuple

sys.dont_write_bytecode = True  # keep the installed plugin folder free of __pycache__
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _common import (  # noqa: E402
    context_output,
    read_input,
    read_small_json,
    state_folder,
    write_json_atomic,
    write_output,
)

MODES = ("complex", "always", "ask", "manual")
DEFAULT = "complex"
ENV_NAME = "CLAUDE_PLUGIN_OPTION_MAESTRO_MODE"
USAGE = "usage: maestro-ai-mode.py --show | --set <mode> | --reset"

TEXT = {
    "complex": (
        "maestro-ai mode: complex. Use the maestro-ai orchestration skill and delegate to the maestro-ai "
        "agents only for complex tasks (changes across more than two files, research that needs sources, "
        "or review of non-trivial code). For simple questions and small edits, work directly without delegating."
    ),
    "always": (
        "maestro-ai mode: always. Use the maestro-ai orchestration skill and its agents for every "
        "development task, following its delegation rules."
    ),
    "ask": (
        "maestro-ai mode: ask. Once the user's first task in this conversation is clear and is not trivial, "
        "ask once with the AskUserQuestion tool (one question, options: 'Use maestro-ai', 'Work directly') "
        "whether to use the maestro-ai orchestration skill and agents here, then follow the answer until the "
        "user says otherwise. For simple questions and small edits, skip the question and work directly."
    ),
    "manual": (
        "maestro-ai mode: manual. Do not use the maestro-ai orchestration skill or delegate to the maestro-ai "
        "agents unless the user asks (a /maestro-ai: command, or words like 'use maestro-ai')."
    ),
}


def prefs_path(home: Optional[str] = None) -> str:
    """The override written by /maestro-ai:mode."""
    return os.path.join(state_folder(home), "preferences.json")


def last_path(home: Optional[str] = None) -> str:
    """What the last session start decided, for --show."""
    return os.path.join(state_folder(home), "mode-last.json")


def override(home: Optional[str] = None) -> Optional[str]:
    prefs = read_small_json(prefs_path(home))
    mode = prefs.get("mode") if prefs else None
    return mode if mode in MODES else None


def effective(home: Optional[str] = None) -> Tuple[str, str]:
    """(mode, source) where source is override, config or default."""
    mode = override(home)
    if mode:
        return mode, "override"
    value = os.environ.get(ENV_NAME, "").strip().lower()
    if value in MODES:
        return value, "config"
    return DEFAULT, "default"


def notice(mode: str, event: str) -> Optional[str]:
    # In "ask" mode the question belongs to a brand-new conversation. After /clear (auto-resume),
    # compact or resume it stays silent: the user already answered, or is mid-task.
    if mode == "ask" and event != "startup":
        return None
    return TEXT[mode]


def cli(args: List[str]) -> int:
    if args[0] == "--show":
        last = read_small_json(last_path()) or {}
        print("override: %s" % (override() or "none"))
        print("mode at last session start: %s (%s)" % (last.get("mode", "unknown"), last.get("source", "unknown")))
        print("valid modes: %s" % ", ".join(MODES))
        return 0
    if args[0] == "--set":
        mode = args[1].strip().lower() if len(args) > 1 else ""
        if mode not in MODES:
            print("invalid mode: use one of %s" % ", ".join(MODES))
            return 2
        try:
            write_json_atomic(prefs_path(), {"mode": mode})
        except OSError as error:
            print("could not save the preference: %s" % error)
            return 1
        print("mode set to %s (override)" % mode)
        return 0
    if args[0] == "--reset":
        try:
            if os.path.exists(prefs_path()):
                os.remove(prefs_path())
        except OSError as error:
            print("could not remove the override: %s" % error)
            return 1
        print("override removed; the plugin option (or the default, %s) applies again" % DEFAULT)
        return 0
    print(USAGE)
    return 2


def hook() -> int:
    data = read_input()
    event = str(data.get("source") or "startup")
    mode, source = effective()
    try:
        write_json_atomic(last_path(), {"mode": mode, "source": source, "at": int(time.time())})
    except OSError:
        pass
    text = notice(mode, event)
    if text:
        write_output(context_output("SessionStart", text))
    return 0


def main(argv: List[str]) -> int:
    if len(argv) > 1 and argv[1].startswith("--"):
        return cli(argv[1:])
    return hook()


if __name__ == "__main__":
    sys.exit(main(sys.argv))
