"""Base tool contract for all Loki downstream tools.

Every tool must implement `execute()` and return a `ToolResult`.
The `ToolResult` is defined in `src.loki.core.guardrails`.
"""

from __future__ import annotations

import abc
import shlex
import subprocess
from pathlib import Path
from typing import Any

from .core.guardrails import ToolResult, require_confirmation, cap_output, TOOL_OUTPUT_DIR


class BaseTool(abc.ABC):
    """Abstract base class for all Loki tools."""

    name: str
    description: str = ""

    @abc.abstractmethod
    def execute(self, **kwargs: Any) -> ToolResult:
        """Execute the tool and return a validated ToolResult."""
        ...

    def _run_shell(self, cmd: str, timeout: int = 30) -> ToolResult:
        """Run a shell command through the permission gate + 1,500-char cap.

        Subclasses should not call this directly; use the tool entry points
        in `src.loki.tools.os_shell` instead.
        """
        # Permission gate
        parsed = shlex.split(cmd)
        if not parsed:
            return ToolResult(ok=False, output="", error_type="empty_command")

        command_name = parsed[0].lower()
        if require_confirmation(command_name, parsed[1:]):
            # User confirmed; still check blocking rules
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

    def _run_applescript(self, script: str) -> ToolResult:
        """Run an AppleScript via osascript through the gate."""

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

    def _run_python(self, code: str) -> ToolResult:
        """Run a one-off Python script via `uv run python -c`."""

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
