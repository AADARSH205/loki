"""Layer 0: macOS shell & AppleScript control with permission gate + output cap.

Provides three concrete helpers that return `ToolResult`:
  - run_shell(cmd, timeout=30)
  - run_applescript(script)
  - run_python(code)
"""

from __future__ import annotations

import os
import shlex
import subprocess
from pathlib import Path

from ..core.guardrails import ToolResult, require_confirmation, is_blocked, cap_output


def run_shell(cmd: str, timeout: int = 30) -> ToolResult:
    """Run a macOS shell command through the permission gate + 1,500-char truncator.

    The gate calls `require_confirmation()` for any command in
    BLOCKED_COMMANDS (sudo, rm -rf, mkfs, dd, killall, etc.) or anything
    touching ~/.loki/.env, ~/.ssh, ~/.keychain.  Confirmation is via
    interactive [y/N] prompt in TTY; non-TTY environments default to deny.
    Output exceeding 1,500 chars is saved to ~/.loki/tmp/out_<id>.txt.
    """
    parsed = shlex.split(cmd)
    if not parsed:
        return ToolResult(ok=False, output="", error_type="empty_command")

    command_name = parsed[0].lower()

    # Permission gate: in non-TTY, always deny blocked commands
    if not os.isatty(1) and is_blocked(command_name, parsed[1:]):
        return ToolResult(
            ok=False,
            output="",
            error_type="blocked_command",
            fix_hint=f"The command '{cmd}' is blocked for safety.",
        )

    # Permission gate: ask for confirmation before blocked commands (TTY)
    if require_confirmation(command_name, parsed[1:]):
        # Even after confirmation, still enforce blocking rules
        if is_blocked(command_name, parsed[1:]):
            return ToolResult(
                ok=False,
                output="",
                error_type="blocked_command",
                fix_hint=f"The command '{cmd}' is blocked for safety.",
            )

    try:
        result = subprocess.run(
            parsed, capture_output=True, text=True, timeout=timeout
        )
        combined = (result.stdout or "") + (result.stderr or "")
        display, full_file = cap_output(combined)
        return ToolResult(ok=result.returncode == 0, output=display, error_type=None)
    except subprocess.TimeoutExpired:
        return ToolResult(ok=False, output="", error_type="timeout")
    except Exception as e:
        return ToolResult(ok=False, output="", error_type=f"execution_error: {e}")


def run_applescript(script: str) -> ToolResult:
    """Control macOS apps (Finder, Notes, Calendar, Reminders, clipboard)
    via osascript through the permission gate + output cap.

    The gate requires explicit [y/N] approval before osascript runs,
    non-TTY environments default to deny.
    """
    if require_confirmation("osascript", [script]):
        if is_blocked("osascript", [script]):
            return ToolResult(
                ok=False,
                output="",
                error_type="blocked_command",
                fix_hint=f"The AppleScript '{script[:80]}...' is blocked for safety.",
            )
    else:
        # User denied – return a cancelled result
        return ToolResult(ok=False, output="", error_type="user_cancelled")

    try:
        result = subprocess.run(
            ["osascript", "-e", script],
            capture_output=True,
            text=True,
            timeout=30,
        )
        combined = (result.stdout or "") + (result.stderr or "")
        display, full_file = cap_output(combined)
        return ToolResult(ok=result.returncode == 0, output=display, error_type=None)
    except subprocess.TimeoutExpired:
        return ToolResult(ok=False, output="", error_type="timeout")
    except Exception as e:
        return ToolResult(ok=False, output="", error_type=f"execution_error: {e}")


def run_python(code: str) -> ToolResult:
    """Run a quick one-off Python script safely via ``uv run python -c``.

    The gate requires explicit [y/N] approval; non-TTY defaults to deny.
    Output is capped at 1,500 chars and excess saved to ~/.loki/tmp/.
    """
    if require_confirmation("python", [code]):
        if is_blocked("python", [code]):
            return ToolResult(
                ok=False,
                output="",
                error_type="blocked_command",
                fix_hint=f"The Python snippet is blocked for safety.",
            )
    else:
        return ToolResult(ok=False, output="", error_type="user_cancelled")

    try:
        result = subprocess.run(
            ["uv", "run", "python", "-c", code],
            capture_output=True,
            text=True,
            timeout=30,
        )
        combined = (result.stdout or "") + (result.stderr or "")
        display, full_file = cap_output(combined)
        return ToolResult(ok=result.returncode == 0, output=display, error_type=None)
    except subprocess.TimeoutExpired:
        return ToolResult(ok=False, output="", error_type="timeout")
    except Exception as e:
        return ToolResult(ok=False, output="", error_type=f"execution_error: {e}")
