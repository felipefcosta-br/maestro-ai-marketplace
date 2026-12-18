#!/usr/bin/env python3
"""PreToolUse: asks the user to confirm whenever a subagent is called with the Fable model."""
from __future__ import annotations

import os
import sys
from typing import Any, Dict, Optional

sys.dont_write_bytecode = True  # keep the installed plugin folder free of __pycache__
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _common import permission_output, read_input, write_output  # noqa: E402

REASON = (
    "This call uses the Fable model (more expensive). "
    "Approve to continue; if you deny, the agent should run on Opus."
)


def uses_fable(data: Dict[str, Any]) -> bool:
    """True when the subagent call asks for a Fable model."""
    tool_input = data.get("tool_input")
    if not isinstance(tool_input, dict):
        return False
    return "fable" in str(tool_input.get("model") or "").lower()


def decide(data: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    """The hook output for this payload, or None to let the call through."""
    return permission_output("ask", REASON) if uses_fable(data) else None


def main() -> int:
    write_output(decide(read_input()))
    return 0


if __name__ == "__main__":
    sys.exit(main())
