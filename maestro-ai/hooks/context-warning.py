#!/usr/bin/env python3
"""UserPromptSubmit: warns when the conversation has become long, and keeps reminding.

The hook counts the user's prompts in each session and, when it can read the transcript
(`transcript_path`), also measures its size. It warns when either limit is reached:
  - the transcript is at least MAESTRO_AI_LIMIT_KB (default 1500), or
  - the session has MAESTRO_AI_LIMIT_MSGS prompts (default 40).

After a warning it reminds again, even if the user answered "Not now", when either:
  - MAESTRO_AI_REMIND_MSGS more prompts have passed (default 30), or
  - the transcript has grown by another MAESTRO_AI_LIMIT_KB since the last warning.

The counters live in ~/.maestro-ai/state/warning-<key>.json, written atomically. The key
is the `session_id`; without it, a hash of the working directory is used (the state is
then shared between sessions of the same project, which is imprecise but stable).
"""
from __future__ import annotations

import hashlib
import os
import sys
from dataclasses import asdict, dataclass
from typing import Any, Dict, Mapping, Optional

sys.dont_write_bytecode = True  # keep the installed plugin folder free of __pycache__
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _common import (  # noqa: E402
    context_output,
    env_int,
    read_input,
    read_small_json,
    state_folder,
    write_json_atomic,
    write_output,
)

NOTICE = (
    "maestro-ai notice: the conversation is already long (%s), which raises the cost of every "
    "new reply. At the end of your current reply, ask the user once with the AskUserQuestion tool "
    "(one question, options: 'Save context and clear', 'Not now'); if that tool is not available, "
    "suggest it in one or two lines instead. If the user chooses 'Save context and clear', run the "
    "/maestro-ai:save-context command with a name you propose (use the Skill tool). Then, if a tool named "
    "clear_conversation is available (it may appear as mcp__<plugin>__clear_conversation), call it so the "
    "conversation is cleared when your reply ends; otherwise tell the user to type /clear, since you "
    "cannot run it for them. After the clear the session resumes the saved context by itself (the "
    "start-of-session hook finds it); if the user typed /clear, any first message continues it, or "
    "/maestro-ai:resume <name> does. If /clear is not available, a new conversation works too. "
    "This notice is new: ask once for it, even if you asked before in this session and the user said "
    "'Not now'. Do not interrupt the work in progress."
)


@dataclass(frozen=True)
class Limits:
    kb: int = 1500
    msgs: int = 40
    remind_msgs: int = 30

    @classmethod
    def from_env(cls, environ: Optional[Mapping[str, str]] = None) -> "Limits":
        env = dict(os.environ if environ is None else environ)
        return cls(
            kb=env_int("MAESTRO_AI_LIMIT_KB", cls.kb, env),
            msgs=env_int("MAESTRO_AI_LIMIT_MSGS", cls.msgs, env),
            remind_msgs=env_int("MAESTRO_AI_REMIND_MSGS", cls.remind_msgs, env),
        )


@dataclass
class State:
    n: int = 0  # prompts seen in this session
    warned_n: int = 0  # prompt count at the last warning (0 = never warned)
    warned_kb: float = 0.0  # transcript size at the last warning


def state_key(data: Dict[str, Any]) -> str:
    """A file-name-safe key for this session."""
    session = "".join(c for c in str(data.get("session_id") or "") if c.isalnum() or c in "-_")
    if session:
        return session
    cwd = str(data.get("cwd") or os.getcwd())
    return "cwd" + hashlib.md5(cwd.encode("utf-8")).hexdigest()[:12]


def state_path(key: str, home: Optional[str] = None) -> str:
    return os.path.join(state_folder(home), "state", "warning-%s.json" % key)


def load_state(path: str) -> State:
    raw = read_small_json(path)
    if raw is None:
        return State()
    try:
        return State(
            n=int(raw.get("n", 0)),
            warned_n=int(raw.get("warned_n", 0)),
            warned_kb=float(raw.get("warned_kb", 0)),
        )
    except (TypeError, ValueError):
        return State()


def save_state(path: str, state: State) -> None:
    try:
        write_json_atomic(path, asdict(state))
    except OSError:
        pass  # without saved state the hook only warns later; never break the prompt


def transcript_kb(data: Dict[str, Any]) -> Optional[float]:
    """Size of the transcript in KB, or None when it cannot be read."""
    transcript = data.get("transcript_path")
    if not isinstance(transcript, str) or not os.path.isfile(transcript):
        return None
    try:
        return os.path.getsize(transcript) / 1024
    except OSError:
        return None


def is_due(state: State, size_kb: Optional[float], limits: Limits) -> bool:
    """Whether this prompt (already counted in `state.n`) should get a warning."""
    if state.warned_n == 0:
        return state.n >= limits.msgs or (size_kb is not None and size_kb >= limits.kb)
    return state.n - state.warned_n >= limits.remind_msgs or (
        size_kb is not None and size_kb - state.warned_kb >= limits.kb
    )


def describe(n: int, size_kb: Optional[float]) -> str:
    detail = "%d message%s" % (n, "" if n == 1 else "s")
    if size_kb is not None:
        detail += ", transcript of ~%d KB" % int(size_kb)
    return detail


def step(state: State, size_kb: Optional[float], limits: Limits) -> Optional[str]:
    """Counts one prompt and updates `state`; returns the notice text when a warning is due."""
    state.n += 1
    if not is_due(state, size_kb, limits):
        return None
    state.warned_n = state.n
    state.warned_kb = size_kb if size_kb is not None else 0.0
    return NOTICE % describe(state.n, size_kb)


def main() -> int:
    data = read_input()
    path = state_path(state_key(data))
    state = load_state(path)
    text = step(state, transcript_kb(data), Limits.from_env())
    save_state(path, state)
    if text:
        write_output(context_output("UserPromptSubmit", text))
    return 0


if __name__ == "__main__":
    sys.exit(main())
