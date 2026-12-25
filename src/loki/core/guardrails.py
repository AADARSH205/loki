"""Strict guardrails for tool execution and output capping.

- ToolResult Pydantic model: ok, output, error_type, fix_hint
- 1,500-character output cap: truncate + save full text to ~/.loki/tmp/out_<id>.txt
- require_confirmation() gate: blocks sudo, rm -rf, mkfs, dd, killall,
  and anything touching ~/.loki/.env or SSH/keychain secrets.
"""

import hashlib
import json
import os
import re
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

# ---------------------------------------------------------------------------
# Pydantic ToolResult
# ---------------------------------------------------------------------------

TOOL_OUTPUT_DIR = Path.home() / ".loki" / "tmp"
TOOL_OUTPUT_DIR.mkdir(parents=True, exist_ok=True)


@dataclass
class ToolResult:
    """Result of a tool execution, validated via Pydantic-like dataclass."""

    ok: bool
    output: str
    error_type: Optional[str] = None
    fix_hint: Optional[str] = None

    # Enforce 1,500-char output cap at the model level
    MAX_OUTPUT_CHARS = 1_500

    def __post_init__(self):
        if self.output and len(self.output) > self.MAX_OUTPUT_CHARS:
            # Save full output to temp file
            file_id = uuid.uuid4().hex[:8]
            out_path = TOOL_OUTPUT_DIR / f"out_{file_id}.txt"
            TOOL_OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
            out_path.write_text(self.output, encoding="utf-8")
            # Replace output with summary + file path
            self.output = (
                f"---\n"
                f"Full output ({len(self.output)} chars) truncated. "
                f"Saved to: {out_path}\n"
                f"---\n"
                f"{self.output[:200]}...\n"
                f"---\n"
            )


# ---------------------------------------------------------------------------
# Permission gate
# ---------------------------------------------------------------------------

BLOCKED_COMMANDS = {
    "sudo",
    "rm",
    "rmdir",
    "mkfs",
    "dd",
    "killall",
    "chmod",
    "chown",
    "netstat",
    "ifconfig",
    "iwconfig",
    "bluetoothctl",
    "systemctl",
    "launchctl",
}

BLOCKED_PATHS = {
    str(Path.home() / ".loki" / ".env"),
    str(Path.home() / ".ssh"),
    str(Path.home() / ".keychain"),
}


def require_confirmation(command: str, args: list[str]) -> bool:
    """Ask the user for explicit [y/N] approval before running a blocked command.

    Returns True if the user confirms, False otherwise.
    """
    cmd_display = f"{command} {' '.join(args)}"
    # For non-interactive environments, deny by default
    if not os.isatty(1):
        return False

    prompt = f"⚠️  approve: {cmd_display} [y/N]: "
    try:
        response = input(prompt).strip().lower()
    except (EOFError, KeyboardInterrupt):
        return False
    return response in ("y", "yes")


_guard_max_repeats = 2
_guard_state: dict[str, int] = {}  # hash -> step count


def _state_hash(tool_name: str, args: dict[str, Any], output: str) -> str:
    """Hash (tool_name, args, output) for no-op detection."""
    raw = f"{tool_name}|{json.dumps(args, sort_keys=True)}|{output}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def _check_noop(tool_name: str, args: dict[str, Any], output: str) -> bool:
    """Check if this (tool, args, output) state has been seen twice already.

    Uses the module-level _guard_state dict and _guard_max_repeats threshold.
    Returns True if blocked, False otherwise.
    """
    h = _state_hash(tool_name, args, output)
    count = _guard_state.get(h, 0)
    if count + 1 >= _guard_max_repeats:
        return True
    _guard_state[h] = count + 1
    return False


def is_blocked(command: str, args: list[str]) -> bool:
    """Check if a command touches a blocked category or path."""
    cmd_lower = command.lower().split()[0]

    # Check blocked command names
    if cmd_lower in BLOCKED_COMMANDS:
        return True

    # Check if any arg touches a blocked path
    for arg in args:
        abs_arg = Path(arg).resolve()
        for blocked in BLOCKED_PATHS:
            try:
                abs_blocked = Path(blocked).resolve()
                if abs_arg.is_relative_to(abs_blocked):
                    return True
            except Exception:
                pass

    return False


# ---------------------------------------------------------------------------
# Output cap helper used by tools
# ---------------------------------------------------------------------------

def cap_output(output: str) -> tuple[str, Optional[Path]]:
    """Truncate output at 1,500 chars and save excess to a temp file.

    Returns (display_text, full_file_path_or_None).
    """
    MAX_CHARS = getattr(ToolResult, "MAX_OUTPUT_CHARS", 1_500)
    if not output or len(output) <= MAX_CHARS:
        return output, None

    file_id = uuid.uuid4().hex[:8]
    out_path = TOOL_OUTPUT_DIR / f"out_{file_id}.txt"
    TOOL_OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    out_path.write_text(output, encoding="utf-8")

    truncated = output[:500] + f"\n\n... (full output {len(output)} chars saved to {out_path})"
    return truncated, out_path
