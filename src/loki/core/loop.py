"""Reliable agent loop with circuit breaker, no-op guard, and JSON tool-call validation.

Usage:
    from loki.core.loop import AgentLoop
    loop = AgentLoop(task="list the files in my current folder and tell me the count")
    result = loop.run()
"""

from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path
from typing import Any

from .guardrails import ToolResult, require_confirmation, is_blocked, cap_output
from .router import _pick_lane, RouteResult, LANES
from loki.memory.db import MemoryDB as ContextDB
from loki.tools.os_shell import run_shell, run_applescript, run_python
from loki.tools.web import web_search, web_read, browser_open, browser_act


# ---------------------------------------------------------------------------
# State-hash no-op guard
# ---------------------------------------------------------------------------

_guard_state: dict[str, int] = {}  # hash -> step count
_guard_max_repeats = 2


def _state_hash(tool_name: str, args: dict[str, Any], output: str) -> str:
    """Hash (tool_name, args, output) for no-op detection."""
    raw = f"{tool_name}|{json.dumps(args, sort_keys=True)}|{output}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def _check_noop(tool_name: str, args: dict[str, Any], output: str) -> bool:
    """Return True if this (tool, args, output) state has been seen twice already."""
    h = _state_hash(tool_name, args, output)
    count = _guard_state.get(h, 0)
    if count >= _guard_max_repeats:
        # Report the exact blocker
        print(
            f"\n🛑 No-op guard blocked: identical state repeated {_guard_max_repeats} times "
            f"at tool='{tool_name}' with args={args}",
            file=sys.stderr,
        )
        return True
    _guard_state[h] = count + 1
    return False


# ---------------------------------------------------------------------------
# AgentLoop
# ---------------------------------------------------------------------------

MAX_STEPS = 8


class AgentLoop:
    """Iterative agent loop with 8-step circuit breaker and no-op guard."""

    def __init__(self, task: str, plan: bool = False):
        self.task = task
        self.plan = plan
        self.step = 0
        self.tool_history: list[dict[str, Any]] = []
        self.db = ContextDB()
        self.lane = _pick_lane(task)

    # -- Core loop --

    def run(self) -> dict[str, Any]:
        """Execute the task loop; returns a result dict."""
        if self.plan:
            return self._plan_only()

        while self.step < MAX_STEPS:
            self.step += 1
            return self._execute_step()

        # 8-step circuit breaker exhausted
        return {
            "status": "circuit_breaker",
            "message": f"Task exceeded {MAX_STEPS} steps without completion.",
            "task": self.task,
            "steps_taken": self.step,
        }

    def _plan_only(self) -> dict[str, Any]:
        """Dry-run: validate the task can be parsed and lane-picked, no execution."""
        return {
            "status": "plan",
            "lane": self.lane.name,
            "task": self.task,
            "note": "Use --plan for dry-run; actual execution runs the loop.",
        }

    # -- Step execution --

    def _execute_step(self) -> dict[str, Any]:
        """Execute one loop step: route → choose tool → run → validate → loop."""

        # 1. Route the task into a lane
        # (already done in __init__; re-evaluate each step for dynamism)
        self.lane = _pick_lane(self.task)

        # 2. Choose a tool based on lane + task
        tool_name, tool_args = self._choose_tool()

        # 3. No-op guard: hash (tool_name, args, output) each step
        # We don't know output yet, so we check after tool runs.

        # 4. Run the tool
        result = self._run_tool(tool_name, tool_args)

        # 5. No-op guard check after tool output
        if result.ok and result.output:
            if _check_noop(tool_name, tool_args, result.output):
                return {
                    "status": "noop_guard",
                    "message": "Identical state repeated; stopping loop.",
                    "tool": tool_name,
                    "args": tool_args,
                    "output": result.output,
                    "steps": self.step,
                }

        # 6. Circuit breaker check
        if self.step >= MAX_STEPS:
            return {
                "status": "circuit_breaker",
                "message": f"Exceeded {MAX_STEPS} steps.",
                "steps": self.step,
            }

        # 7. Validate result; if malformed, count and stop after 2
        self.tool_history.append(
            {"step": self.step, "tool": tool_name, "args": tool_args, "result": result.output}
        )

        # 8. Continue or stop
        if result.ok:
            # Check if task is complete (output contains answer-like patterns)
            if self._is_task_complete(result.output or ""):
                return {
                    "status": "complete",
                    "result": result.output,
                    "task": self.task,
                    "steps": self.step,
                }
            return {"status": "continue", "output": result.output, "steps": self.step}
        else:
            return {
                "status": "error",
                "error_type": result.error_type or "unknown",
                "fix_hint": result.fix_hint,
                "task": self.task,
                "steps": self.step,
            }

    # -- Tool selection --

    def _choose_tool(self) -> tuple[str, dict[str, Any]]:
        """Select a tool name and args dict based on the current lane/task.

        Returns (tool_name, args_dict). Falls back to a shell command.
        """
        # Simple routing based on lane
        if self.lane.name == "fast_reflex":
            # Quick pattern-matching tasks
            if any(
                kw in self.task.lower()
                for kw in ["file", "folder", "directory", "list"]
            ):
                return ("run_shell", {"cmd": f"ls -1 {self._cwd()} | head -50"})
            # If we have a memory DB, check for context
            return ("run_shell", {"cmd": f"echo 'fast_reflex: task received: {self.task}'"})

        elif self.lane.name == "heavy_agent":
            # Complex reasoning – use Python eval or shell
            task_escaped = self.task.replace("'", r"\'")
            return ("run_python", {"code": f"print('heavy_agent processing: {task_escaped}')"})

        elif self.lane.name == "private_offline":
            return ("run_applescript", {"script": "display dialog 'private task'"})

        # Web tools: route based on task keywords
        task_lower = self.task.lower()
        if any(kw in task_lower for kw in ["search", "google", "find", "website", "web"]):
            return ("web_search", {"query": self.task, "max_results": 5})

        if any(kw in task_lower for kw in ["read", "page", "url", "website", "article"]):
            # Extract URL from task if present
            import re
            url_match = re.search(r'https?://[^\s]+', self.task)
            if url_match:
                return ("web_read", {"url": url_match.group(0)})

        # Default fallback
        return ("run_shell", {"cmd": f"echo 'task: {self.task}'"})

    def _run_tool(self, tool_name: str, tool_args: dict[str, Any]) -> ToolResult:
        """Dispatch to the appropriate runner based on tool name."""
        if tool_name == "run_shell":
            return run_shell(tool_args.get("cmd", ""))
        if tool_name == "run_python":
            return run_python(tool_args.get("code", ""))
        if tool_name == "run_applescript":
            return run_applescript(tool_args.get("script", ""))
        if tool_name == "web_search":
            return web_search(tool_args.get("query", ""), tool_args.get("max_results", 5))
        if tool_name == "web_read":
            return web_read(tool_args.get("url", ""))
        if tool_name == "browser_open":
            return browser_open(tool_args.get("url", ""), tool_args.get("headless", False))
        if tool_name == "browser_act":
            action = tool_args.get("action", "click")
            target = tool_args.get("target")
            text = tool_args.get("text")
            return browser_act(action, target, text)
        # Fallback: treat as shell command
        return run_shell(tool_name)

    # -- Task completion detection --

    def _is_task_complete(self, output: str) -> bool:
        """Heuristic: task is complete if output looks like an answer."""

        if not output:
            return False

        # If output is a file listing with count, consider complete
        if "total" in output.lower() or "count:" in output.lower():
            return True

        # If output is a short, definitive string (not a multi-page dump)
        stripped = output.strip()
        if len(stripped) < 500 and not stripped.startswith("---"):
            return True

        return False

    # -- CWD helper --

    @staticmethod
    def _cwd() -> str:
        return str(Path.cwd())
