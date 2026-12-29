#!/usr/bin/env python3
"""PreToolUse: blocks access to secrets and destructive commands.

This is a speed bump against mistakes and obvious prompt-injection attempts, not
a security boundary: a shell can always find another way. For real isolation use
the permission rules in `templates/settings.json` and a sandbox.
"""
from __future__ import annotations

import os
import re
import sys
from typing import Any, Dict, List, NamedTuple, Optional, Pattern

sys.dont_write_bytecode = True  # keep the installed plugin folder free of __pycache__
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _common import permission_output, read_input, write_output  # noqa: E402

FILE_TOOLS = ("Read", "Edit", "Write", "NotebookEdit", "Grep", "Glob")
PATH_KEYS = ("file_path", "path", "notebook_path")
BLOCKED_PREFIX = "Command blocked by maestro-ai: "

# Sensitive files (.env.example and similar are allowed)
SENSITIVE_PATH = re.compile(
    r"(^|/)(\.env(\.(?!example|sample|template)[\w.-]+)?"
    r"|id_(rsa|dsa|ecdsa|ed25519)"
    r"|credentials(\.\w+)?"
    r"|secrets?\.(json|ya?ml|properties|toml)"
    r"|[\w.-]+\.(pem|key|p12|pfx|jks|keystore)"
    r"|\.netrc|\.pgpass|\.npmrc|\.pypirc|\.git-credentials"
    r"|\.aws/(credentials|config)"
    r"|\.ssh/[^/]+"
    r"|\.kube/config"
    r"|\.docker/config\.json"
    r"|\.config/gh/hosts\.yml"
    r"|\.claude/\.credentials\.json"
    r"|\.claude\.json)$",
    re.IGNORECASE,
)


class Rule(NamedTuple):
    """One destructive-command pattern and the reason shown when it matches."""

    pattern: Pattern[str]
    reason: str


def rule(pattern: str, reason: str) -> Rule:
    return Rule(re.compile(pattern, re.IGNORECASE), reason)


# Destructive commands, matched on the command with quotes and backslashes removed.
DESTRUCTIVE: List[Rule] = [
    # --- Git: rewriting or discarding work ---
    # `push --force`, `--force-with-lease`, `-f` or a `+refspec` overwrite the remote history.
    rule(r"\bgit\s+push\b.*(--force\b|--force-with-lease\b|\s-f\b|\s\+[\w./-]+)", "git push --force is blocked"),
    # Throws away uncommitted changes and moves the branch.
    rule(r"\bgit\s+reset\s+--hard\b", "git reset --hard is blocked"),
    # `clean` with -f, -d or -x deletes untracked (and ignored) files.
    rule(r"\bgit\s+clean\b.*-[a-zA-Z]*[fdx]", "destructive git clean is blocked"),
    # `checkout .` and `checkout -- .` discard every unstaged change.
    rule(
        r"\bgit\s+checkout\b.*\s--\s+\.(\s|$)|\bgit\s+checkout\s+\.(\s|$)",
        "git checkout . discards all changes and is blocked",
    ),
    rule(r"\bgit\s+restore\b.*\s\.(\s|$)", "git restore . discards all changes and is blocked"),
    # Upper-case -D deletes an unmerged branch; `(?-i:...)` keeps the case although rules ignore it.
    rule(r"\bgit\s+branch\b.*\s(?-i:-D)\b", "git branch -D is blocked"),
    # --- Data and disks ---
    rule(r"\bdrop\s+(database|table|schema)\b", "DROP on a database is blocked"),
    rule(r"\bmkfs(\.\w+)?\b|\bdd\s+if=", "destructive disk command is blocked"),
    rule(r"\bchmod\s+(-\w+\s+)*-R\s+777\b|\bchmod\s+-R\s+777\b", "chmod -R 777 is blocked"),
    # --- Recursive deletes other than rm (rm itself is parsed by rm_is_recursive_force) ---
    rule(r"\bfind\b.*\s-delete\b|\bfind\b.*-exec\s+rm\b", "find ... -delete / -exec rm is blocked"),
    rule(r"\b(rmtree|shutil\.rmtree)\b", "recursive delete through a script (rmtree) is blocked"),
    # --- Download and run ---
    rule(
        r"\b(curl|wget)\b[^|;&]*\|\s*(sudo\s+)?(env\s+)?(ba|z|da|k)?sh\b",
        "download-and-run (curl | sh) is blocked",
    ),
    rule(
        r"\b(curl|wget)\b[^|;&]*\|\s*(sudo\s+)?(python[\d.]*|perl|ruby|node)\b",
        "download-and-run (curl | interpreter) is blocked",
    ),
    rule(
        r"\b(ba|z|da|k)?sh\s+<\(\s*(curl|wget)\b|\.\s+<\(\s*(curl|wget)\b|\bsource\s+<\(\s*(curl|wget)\b",
        "run of a downloaded script is blocked",
    ),
    rule(r"\beval\b.*\b(curl|wget)\b|\b(curl|wget)\b.*\beval\b", "eval of downloaded content is blocked"),
    # --- Dumping the environment (tokens and keys live there) ---
    # `printenv`, a bare `env` or `env | ...` at the start of a command; `env VAR=x cmd` is allowed.
    rule(
        r"(^|[;&|(]\s*)(sudo\s+)?printenv\b"
        r"|(^|[;&|(]\s*)(sudo\s+)?env\s*($|[;&|)])"
        r"|(^|[;&|(]\s*)(sudo\s+)?env\s*\|",
        "dumping the environment is blocked",
    ),
    rule(r"/proc/[\w$]+/environ", "reading process environment is blocked"),
]

SHELL_SPLIT = re.compile(r"[;&|\n()`]+")
SHELL_TOKEN_SPLIT = re.compile(r"[\s;|&<>()=]+")


def normalize(command: str) -> str:
    """Removes quotes and backslashes so that `.e""nv` or `r\\m` cannot hide a match."""
    return command.replace('"', "").replace("'", "").replace("\\", "")


def is_sensitive_path(path: str) -> bool:
    return bool(SENSITIVE_PATH.search(path.replace("\\", "/")))


def rm_is_recursive_force(cmd: str) -> bool:
    """True when some `rm` has both a recursive and a force flag, in any spelling."""
    for segment in SHELL_SPLIT.split(cmd):
        words = segment.split()
        for i, word in enumerate(words):
            if word.rsplit("/", 1)[-1] != "rm":
                continue
            recursive = force = False
            for arg in words[i + 1:]:
                if arg == "--":
                    break
                if arg.startswith("--"):
                    recursive = recursive or arg == "--recursive"
                    force = force or arg == "--force"
                elif arg.startswith("-") and len(arg) > 1:
                    recursive = recursive or any(c in "rR" for c in arg[1:])
                    force = force or "f" in arg[1:]
            if recursive and force:
                return True
    return False


def check_file_tool(tool_input: Dict[str, Any]) -> Optional[str]:
    """Reason to deny a file tool call, or None."""
    for key in PATH_KEYS:
        path = tool_input.get(key)
        if isinstance(path, str) and is_sensitive_path(path):
            return "Access to a secrets file is blocked: " + path
    return None


def check_command(raw: str) -> Optional[str]:
    """Reason to deny a Bash command, or None."""
    cmd = normalize(raw)
    if rm_is_recursive_force(cmd):
        return BLOCKED_PREFIX + "rm -rf is blocked"
    for destructive in DESTRUCTIVE:
        if destructive.pattern.search(cmd):
            return BLOCKED_PREFIX + destructive.reason
    # reading secrets through the shell
    for token in SHELL_TOKEN_SPLIT.split(cmd):
        if token and SENSITIVE_PATH.search(token):
            return "Access to a secrets file through the shell is blocked: " + token
    return None


def check(data: Dict[str, Any]) -> Optional[str]:
    """Reason to deny this tool call, or None to let it through."""
    tool = data.get("tool_name", "")
    tool_input = data.get("tool_input") or {}
    if not isinstance(tool_input, dict):
        tool_input = {}
    if tool in FILE_TOOLS:
        return check_file_tool(tool_input)
    if tool == "Bash":
        raw = tool_input.get("command") or ""
        return check_command(raw) if isinstance(raw, str) else None
    return None


def main() -> int:
    reason = check(read_input())
    if reason:
        write_output(permission_output("deny", reason))
    return 0


if __name__ == "__main__":
    sys.exit(main())
