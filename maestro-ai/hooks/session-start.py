#!/usr/bin/env python3
"""SessionStart: resumes (after a clear) or offers to resume a saved context.

After `/clear` (source "clear") the session continues the context the user just
saved, without asking: the user chose "Save context and clear". The context is
found by, in order:
  1. the marker `~/.maestro-ai/pending-resume.json` written by `save-context`
     (name + full path, fresh for MAESTRO_AI_FRESH_MIN minutes, default 15);
  2. the newest context file modified in the last MAESTRO_AI_FRESH_MIN minutes in
     the working folder (`.maestro-ai/`, also one folder down), `~/.maestro-ai/`
     or the common folder (`~/Documents/maestro-ai/`, also its subject folders).
The marker is consumed (deleted) when used, so it runs once.

On a fresh start (source "startup") or when nothing fresh exists, it only offers
the latest contexts (at most one per subject, up to three), as before. Common
folder contexts are offered only when recent (MAESTRO_AI_RECENT_DAYS, default 7).

Costs no tokens when there is nothing to offer. Does not fire when a conversation
is resumed or compacted.
"""
from __future__ import annotations

import glob
import json
import os
import re
import sys
import time
from dataclasses import dataclass
from typing import Any, Dict, List, Mapping, Optional, Tuple

sys.dont_write_bytecode = True  # keep the installed plugin folder free of __pycache__
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _common import context_output, env_int, read_input, state_folder, write_output  # noqa: E402

HANDLED_SOURCES = ("startup", "clear")
FILE_RE = re.compile(r"^context-([A-Za-z0-9._-]{1,80})\.md$")
MAX_BYTES = 512 * 1024
MAX_OFFERS = 3
DAY = 86400
MARKER_NAME = "pending-resume.json"

RESUME_TEXT = (
    "maestro-ai notice: this session was just cleared on purpose after the user chose 'Save context and "
    "clear', so the work continues from the saved context `%s` (file: `%s`). Continue it now, in your next "
    "reply, without asking for confirmation and without asking what is being worked on: follow "
    "/maestro-ai:resume for that file (use that exact path, do not search or list other contexts). Skip this "
    "if the user's message already is /maestro-ai:resume. Resume's own checks still apply: only ask before "
    "editing if the files or Git state diverge from the context."
)
OFFER_TEXT = (
    "maestro-ai notice: saved contexts found: %s. In your first reply, mention it in one "
    "line and offer `/maestro-ai:resume %s`. Do not read any context file unless the user agrees."
)

Target = Tuple[str, str]  # (context name, absolute path)


@dataclass(frozen=True)
class Env:
    """Everything the hook depends on besides the files themselves, so tests can pass their own."""

    now: float
    home: str
    cwd: str
    fresh_seconds: int
    recent_days: int

    @property
    def base(self) -> str:
        """The common folder, ~/Documents/maestro-ai."""
        return os.path.join(self.home, "Documents", "maestro-ai")

    @property
    def marker_path(self) -> str:
        return os.path.join(state_folder(self.home), MARKER_NAME)

    @classmethod
    def from_payload(cls, data: Dict[str, Any], environ: Optional[Mapping[str, str]] = None) -> "Env":
        env = dict(os.environ if environ is None else environ)
        return cls(
            now=time.time(),
            home=os.path.expanduser("~"),
            cwd=str(data.get("cwd") or os.getcwd()),
            fresh_seconds=env_int("MAESTRO_AI_FRESH_MIN", 15, env) * 60,
            recent_days=env_int("MAESTRO_AI_RECENT_DAYS", 7, env),
        )


def name_of(path: str) -> str:
    """The context name from a `context-<name>.md` file name, or '' when the name is not valid."""
    m = FILE_RE.match(os.path.basename(path))
    return m.group(1) if m else ""


def trusted(path: str, base: str) -> bool:
    """True only for a real context file in a place maestro-ai itself writes to.

    The marker and the file names are data on disk, so they are checked before
    anything from them reaches the model: strict file name, regular file (no
    symlink), reasonable size, and a `.maestro-ai` folder or the common folder.
    """
    try:
        if not path or not os.path.isabs(path) or os.path.islink(path):
            return False
        if not name_of(path) or not os.path.isfile(path):
            return False
        if os.path.getsize(path) > MAX_BYTES:
            return False
        folder = os.path.dirname(os.path.realpath(path))
        if os.path.basename(folder) == ".maestro-ai":
            return True
        real_base = os.path.realpath(base)
        return folder == real_base or os.path.dirname(folder) == real_base
    except OSError:
        return False


def context_files(env: Env) -> List[str]:
    """Trusted context files in every place maestro-ai looks, without duplicates."""
    patterns = [
        os.path.join(env.cwd, ".maestro-ai", "context-*.md"),
        os.path.join(env.cwd, "*", ".maestro-ai", "context-*.md"),
        os.path.join(state_folder(env.home), "context-*.md"),
        os.path.join(env.base, "context-*.md"),
        os.path.join(env.base, "*", "context-*.md"),
    ]
    found: List[str] = []
    for pattern in patterns:
        found.extend(glob.glob(pattern))
    return [f for f in dict.fromkeys(found) if trusted(f, env.base)]


def remove_quietly(path: str) -> None:
    try:
        os.remove(path)
    except OSError:
        pass


def read_marker(env: Env) -> Optional[Target]:
    """Returns (name, path) of a fresh marker, or None. Removes markers older than a day."""
    path = env.marker_path
    if not os.path.isfile(path):
        return None
    try:
        age = env.now - os.path.getmtime(path)
        with open(path, encoding="utf-8") as f:
            marker = json.load(f)
    except (OSError, ValueError):
        return None
    if age > env.fresh_seconds:
        if age > DAY:
            remove_quietly(path)
        return None
    if not isinstance(marker, dict):
        return None
    context = os.path.expanduser(str(marker.get("path") or ""))
    if trusted(context, env.base):
        # the name always comes from the (validated) file name, never from the marker text
        return (name_of(context), context)
    return None


def newest_fresh(files: List[str], env: Env) -> Optional[Target]:
    """The newest context saved in the last `fresh_seconds`, or None."""
    fresh = [f for f in files if env.now - os.path.getmtime(f) <= env.fresh_seconds]
    if not fresh:
        return None
    newest = max(fresh, key=os.path.getmtime)
    return (name_of(newest), newest)


def resume_target(files: List[str], env: Env) -> Optional[Target]:
    """After a clear: the marker first, else the context saved just now."""
    return read_marker(env) or newest_fresh(files, env)


def offer_items(files: List[str], env: Env) -> List[str]:
    """Up to three 'name (age)' labels, newest first, at most one per subject folder.

    Contexts in the common folder older than `recent_days` are left out.
    """
    base_prefix = env.base + os.sep
    recent = [
        f for f in files
        if not (f.startswith(base_prefix) and env.now - os.path.getmtime(f) > env.recent_days * DAY)
    ]
    recent.sort(key=os.path.getmtime, reverse=True)
    seen_names = set()
    seen_folders = set()
    items: List[str] = []
    for f in recent:
        name = name_of(f)
        folder = os.path.dirname(f)
        is_subject = os.path.dirname(folder) == env.base
        if name in seen_names or (is_subject and folder in seen_folders):
            continue
        seen_names.add(name)
        if is_subject:
            seen_folders.add(folder)
        days = int((env.now - os.path.getmtime(f)) // DAY)
        items.append("%s (%s)" % (name, "today" if days <= 0 else "%dd ago" % days))
        if len(items) == MAX_OFFERS:
            break
    return items


def notice(source: str, env: Env) -> Optional[str]:
    """The text for the model, or None to stay silent. Consumes the marker when it resumes."""
    if source not in HANDLED_SOURCES:
        return None
    files = context_files(env)
    if source == "clear":
        target = resume_target(files, env)
        if target is not None:
            remove_quietly(env.marker_path)
            return RESUME_TEXT % target
    # Offer only: fresh start, or nothing fresh to resume.
    items = offer_items(files, env)
    if not items:
        return None
    return OFFER_TEXT % (", ".join(items), items[0].split(" ")[0])


def main() -> int:
    data = read_input()
    source = str(data.get("source") or "startup")
    text = notice(source, Env.from_payload(data))
    if text:
        write_output(context_output("SessionStart", text))
    return 0


if __name__ == "__main__":
    sys.exit(main())
