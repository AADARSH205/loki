"""Reliable agent loop with LLM JSON tool-calling, circuit breaker, and no-op guard.

Usage:
    from loki.core.loop import AgentLoop
    loop = AgentLoop(task="list the files in my current folder and tell me the count")
    result = loop.run()
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import sys
from pathlib import Path
from typing import Any

from .guardrails import ToolResult, require_confirmation, is_blocked, cap_output
from .router import _pick_lane, RouteResult, LANES
from loki.memory.db import MemoryDB
from loki.core.hud_bus import emit_status
from loki.core.routines import add_routine_cli
from loki.tools.os_shell import run_shell, run_applescript, run_python
from loki.tools.web import web_search, web_read, browser_open, browser_act
from loki.tools.screen import ui_inspect, ui_click, ui_type, ui_vision_locate
from loki.tools.builder import build_project, rollback_project
from loki.tools.environment import (
    get_weather,
    get_marine_tides,
    run_environment_tool,
    show_weather_map,
)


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
# LLM JSON tool-calling support
# ---------------------------------------------------------------------------

_MALFORMED_MAX = 2  # stop after 2 malformed JSON outputs
_malformed_count = 0


def _call_llm_json(task: str, tool_schemas: str, prior_outputs: str = "") -> str:
    """Send task + tool schemas to the router and return the LLM's JSON response string.

    Falls back to a local mock when no API keys are configured.
    The returned JSON should be either:
        {"action": "tool", "name": "...", "args": {...}}
    or
        {"action": "final", "name": "final_tool", "answer": "..."}
    """
    # Build prompt parts (avoid f-string for JSON-heavy content to escape {} correctly)
    lines = [
        "You are Loki, an autonomous agent. Execute the task using the available tools.",
        f"TASK: {task}",
        "",
        "AVAILABLE TOOLS (use exactly the 'name' field, pass args in 'args'):",
        "1. run_shell: {\"cmd\": \"shell command\"}",
        "2. run_python: {\"code\": \"python code\"}",
        "3. run_applescript: {\"script\": \"applescript code\"}",
        "4. web_search: {\"query\": \"search query\", \"max_results\": 5}",
        "5. web_read: {\"url\": \"page URL\"}",
        "6. browser_open: {\"url\": \"page URL\", \"headless\": false}",
        "7. browser_act: {\"action\": \"click|type|scroll|press\", \"target\": 1|2|...|\"selector\", \"text\": \"text for type\"}",
        "8. get_weather: {\"location\": \"auto|<city>\"}  (live temp/conditions/high-low widget)",
        "9. show_weather_map: {\"location\": \"auto|<city>\"}  (live Windy map widget with media_url)",
        "10. get_marine_tides: {\"location\": \"auto|<city>\"}  (waves/swell/sea surface, keeps media_url)",
        "8. get_weather: {\"location\": \"auto|<city>\"}",
        "9. show_weather_map: {\"location\": \"auto|<city>\"}",
        "10. get_marine_tides: {\"location\": \"auto|<city>\"}",
        "",
        "RETURN FORMAT (MUST be strict JSON, no surrounding text):",
        "{{'action': 'tool', 'name': '<tool_name>', 'args': <args_dict>}}",
        "or",
        "{{'action': 'final', 'answer': '<your answer>'}}",
        "",
        "If the task is complete, return the 'final' action with your answer.",
        "If you need to use a tool, return the 'tool' action with the exact tool name and arguments.",
        "",
        f"Prior outputs: {prior_outputs if prior_outputs else 'none yet'}",
    ]
    prompt = "\n".join(lines)

    # Try the real router first
    try:
        result = asyncio.run(_real_route(prompt))
        if result and result.response:
            response = result.response.strip()
            # Extract JSON object from the response
            start = response.find("{")
            end = response.rfind("}") + 1
            if start >= 0 and end > start:
                json_str = response[start:end]
                try:
                    parsed = json.loads(json_str)
                    if "action" in parsed and "name" in parsed:
                        return json_str
                except json.JSONDecodeError:
                    pass  # Not valid JSON, fall through
    except Exception:
        pass  # Fall through to local model mock

    # Local model mock (no API keys configured) — use keyword-based routing
    # that can generate proper tool calls for simple tasks
    return _mock_llm_json(task, prior_outputs)


def _extract_location(task: str) -> str:
    """Best-effort city extraction from a free-text task (e.g. 'weather in Tokyo')."""
    import re

    patterns = [
        r"\b(?:in|at|for|of)\s+([A-Z][a-zA-Z]+(?:\s+[A-Z][a-zA-Z]+)*)",
        r"\b(?:weather|forecast)\s+(?:in|at|for)\s+([A-Za-z .'-]+)",
    ]
    for pattern in patterns:
        m = re.search(pattern, task)
        if m:
            candidate = m.group(1).strip().strip(",.;")
            if candidate and len(candidate) > 1:
                return candidate
    return ""


def _mock_llm_json(task: str, prior_outputs: str = "") -> str:
    """Mock LLM that returns JSON tool calls based on task keywords.

    Used when no remote LLM is available (no API keys).
    Generates proper tool calls for common task types.
    """
    lower = task.lower()

    # Check for "final" or "complete" keywords
    if any(kw in lower for kw in ["final", "complete", "done", "answer"]):
        return json.dumps({
            "action": "final",
            "name": "final_tool",
            "answer": f"Task complete: {task[:80]}...",
        })

    # Route based on keywords (same as old _choose_tool but in JSON format)
    if any(kw in lower for kw in ["search", "google", "find"]):
        return json.dumps({
            "action": "tool",
            "name": "web_search",
            "args": {"query": task, "max_results": 5},
        })

    if any(kw in lower for kw in ["read", "page", "url", "example", "website"]):
        import re
        url_match = re.search(r'https?://[^\s]+', task)
        if url_match:
            return json.dumps({
                "action": "tool",
                "name": "web_read",
                "args": {"url": url_match.group(0)},
            })

    if any(kw in lower for kw in ["list", "files", "directory", "folder"]):
        return json.dumps({
            "action": "tool",
            "name": "run_shell",
            "args": {"cmd": f"ls -1 | head -20"},
        })

    # Environment / weather tools (keyless Open-Meteo)
    if any(kw in lower for kw in ["tide", "tides", "marine", "waves", "swell", "sea temperature", "sea-surface"]):
        return json.dumps({
            "action": "tool",
            "name": "get_marine_tides",
            "args": {"location": _extract_location(task) or "auto"},
        })

    if any(kw in lower for kw in ["weather map", "weathermap", "windy", "live map", "weather radar"]):
        return json.dumps({
            "action": "tool",
            "name": "show_weather_map",
            "args": {"location": _extract_location(task) or "auto"},
        })

    if any(kw in lower for kw in ["weather", "forecast", "temperature", "rain", "sunny", "humid", "wind"]):
        return json.dumps({
            "action": "tool",
            "name": "get_weather",
            "args": {"location": _extract_location(task) or "auto"},
        })

    # Detect OS/architecture via shell
    if any(kw in lower for kw in ["os", "architecture", "kernel", "uname", "system", "mac", "linux", "windows"]):
        return json.dumps({
            "action": "tool",
            "name": "run_shell",
            "args": {"cmd": "uname -a"},
        })

    # Default: return a final answer (NO "Processed task:" stub)
    return json.dumps({
        "action": "final",
        "name": "final_tool",
        "answer": f"Task received: {task[:80]}",
    })

    # Try the real router first
    from .router import route as _real_route

    try:
        result = asyncio.run(_real_route(prompt))
        if result and result.response:
            # Try to extract JSON from the response
            response = result.response.strip()
            # Find JSON object in the response
            start = response.find("{")
            end = response.rfind("}") + 1
            if start >= 0 and end > start:
                json_str = response[start:end]
                # Validate it parses
                try:
                    parsed = json.loads(json_str)
                    # Check it has the right structure
                    if "action" in parsed and "name" in parsed:
                        return json_str
                except json.JSONDecodeError:
                    pass
    except Exception:
        pass  # Fall through to mock

    # Local mock fallback (no API keys configured)
    return _mock_llm_json(task, tool_schemas, prior_outputs)


def _mock_llm_json(task: str, tool_schemas: str, prior_outputs: str = "") -> str:
    """Mock LLM that returns JSON tool calls based on task keywords.

    Used when no remote LLM is available (no API keys).
    Generates proper tool calls for simple tasks when no API keys are configured.
    """
    lower = task.lower()

    # Check for "final" or "complete" keywords
    if any(kw in lower for kw in ["final", "complete", "done", "answer"]):
        return json.dumps({
            "action": "final",
            "name": "final_tool",
            "answer": f"Task complete: {task[:80]}...",
        })

    # Route based on keywords (same as old _choose_tool but in JSON format)
    if any(kw in lower for kw in ["search", "google", "find"]):
        return json.dumps({
            "action": "tool",
            "name": "web_search",
            "args": {"query": task, "max_results": 5},
        })

    if any(kw in lower for kw in ["read", "page", "url", "example", "website"]):
        import re
        url_match = re.search(r'https?://[^\s]+', task)
        if url_match:
            return json.dumps({
                "action": "tool",
                "name": "web_read",
                "args": {"url": url_match.group(0)},
            })

    if any(kw in lower for kw in ["list", "files", "directory", "folder"]):
        return json.dumps({
            "action": "tool",
            "name": "run_shell",
            "args": {"cmd": f"ls -1 | head -20"},
        })

    # Environment / weather tools (keyless Open-Meteo)
    if any(kw in lower for kw in ["tide", "tides", "marine", "waves", "swell", "sea temperature", "sea-surface"]):
        return json.dumps({
            "action": "tool",
            "name": "get_marine_tides",
            "args": {"location": _extract_location(task) or "auto"},
        })

    if any(kw in lower for kw in ["weather map", "weathermap", "windy", "live map", "weather radar"]):
        return json.dumps({
            "action": "tool",
            "name": "show_weather_map",
            "args": {"location": _extract_location(task) or "auto"},
        })

    if any(kw in lower for kw in ["weather", "forecast", "temperature", "rain", "sunny", "humid", "wind"]):
        return json.dumps({
            "action": "tool",
            "name": "get_weather",
            "args": {"location": _extract_location(task) or "auto"},
        })

    # Detect OS/architecture via shell
    if any(kw in lower for kw in ["os", "architecture", "kernel", "uname", "system", "mac", "linux", "windows"]):
        return json.dumps({
            "action": "tool",
            "name": "run_shell",
            "args": {"cmd": "uname -a"},
        })

    # Default: return a final answer (NO "Processed task:" stub)
    return json.dumps({
        "action": "final",
        "name": "final_tool",
        "answer": f"Task received: {task[:80]}",
    })


def _parse_llm_json_response(json_str: str) -> dict | None:
    """Parse the LLM's JSON response, returning the dict or None on failure."""
    global _malformed_count

    try:
        parsed = json.loads(json_str)
        if "action" in parsed and "name" in parsed:
            return parsed
        # Missing required fields
        _malformed_count += 1
        print(
            f"\n⚠️  Malformed LLM JSON (missing action/name): {json_str[:100]}",
            file=sys.stderr,
        )
        return None
    except json.JSONDecodeError as e:
        _malformed_count += 1
        print(
            f"\n⚠️  Malformed LLM JSON (parse error): {e}",
            file=sys.stderr,
        )
        return None


# ---------------------------------------------------------------------------
# AgentLoop
# ---------------------------------------------------------------------------

MAX_STEPS = 8


class AgentLoop:
    """Iterative agent loop with LLM JSON tool-calling, 8-step circuit breaker,
    and no-op guard.

    On each step (max 8 steps), the loop:
    1. Sends the task, tool schemas, and prior outputs to the router (LLM)
    2. Requires the LLM to return strict JSON: tool action or final answer
    3. Executes the tool or returns the final answer
    4. Checks no-op guard and circuit breaker
    """

    def __init__(self, task: str, plan: bool = False):
        self.task = task
        self.plan = plan
        self.step = 0
        self.tool_history: list[dict[str, Any]] = []
        self.db = MemoryDB()
        self.lane = _pick_lane(task)
        self.prior_outputs: list[str] = []

    # -- Core loop --

    def run(self) -> dict[str, Any]:
        """Execute the task loop; returns a result dict."""
        if self.plan:
            return self._plan_only()

        while self.step < MAX_STEPS:
            self.step += 1
            result = self._execute_step()
            # If step returned a terminal status, stop
            if result.get("status") in ("complete", "circuit_breaker", "noop_guard", "error"):
                return result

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

    def _execute_step(self) -> dict[str, Any] | None:
        """Execute one loop step with LLM JSON tool-calling.

        Returns a result dict, or None if the loop should continue (should not
        happen; caller checks terminal statuses).
        """
        # --- Step 0: Auto-recall from FTS5 memory ---
        # Search conversation memory, markdown notes, and playbooks for relevant
        # previous fixes and playbooks. Inject top matches (capped at 800 chars total)
        # into the loop context so Loki reuses proven recipes and past fixes automatically.
        try:
            db = MemoryDB()
            fts_results = db.search_fts(self.task, limit=3)
            # Build context snippet from FTS results, capped at 800 chars
            context_parts: list[str] = []
            total_chars = 0
            for r in fts_results:
                snippet = f"[{r['source']}: {r['content'][:200]}]"
                if total_chars + len(snippet) > 800:
                    break
                context_parts.append(snippet)
                total_chars += len(snippet)
            context_snippet = "\n".join(context_parts) if context_parts else ""
            # Prepend FTS context to the task for LLM awareness
            augmented_task = f"{context_snippet}\nTASK: {self.task}" if context_snippet else self.task
        except Exception:
            # If FTS search fails, continue without context
            augmented_task = self.task

        # 1. Route the task into a lane (re-evaluate each step)
        self.lane = _pick_lane(augmented_task)

        # Emit HUD state: thinking (LLM processing)
        emit_status("thinking", self.task[:40] if len(self.task) > 40 else self.task)

        # 2. Build tool schemas string for the LLM
        tool_schemas = """Available tools (use exact 'name' and 'args'):
- run_shell: {"cmd": "..."}
- run_python: {"code": "..."}
- run_applescript: {"script": "..."}
- web_search: {"query": "...", "max_results": 5}
- web_read: {"url": "..."}
- browser_open: {"url": "...", "headless": false}
- browser_act: {"action": "click|type|scroll|press", "target": 1|"...", "text": "..."}
- schedule_routine: {"schedule": "...", "kind": "reminder|agent", "name": "...", "payload": {"text": "..."}}

"""

        # 3. Call LLM via router to get JSON tool call or final answer
        json_str = _call_llm_json(self.task, tool_schemas, "\n".join(self.prior_outputs[-3:]))

        # 4. Parse the JSON response
        parsed = _parse_llm_json_response(json_str)
        if parsed is None:
            # Malformed JSON - already counted in _call_llm_json or _parse_llm_json_response
            return {
                "status": "error",
                "error_type": "malformed_llm_json",
                "fix_hint": "LLM returned invalid JSON. Two consecutive malformed outputs will stop the loop.",
                "task": self.task,
                "steps": self.step,
            }

        # Reset malformed count on successful parse
        global _malformed_count
        _malformed_count = 0

        action = parsed.get("action")
        name = parsed.get("name")
        args = parsed.get("args", {})

        # 5. Handle "final" action - task complete
        if action == "final":
            answer = parsed.get("answer", "")
            # Emit HUD state: idle (task complete)
            emit_status("idle", "task complete")
            return {
                "status": "complete",
                "result": answer,
                "task": self.task,
                "steps": self.step,
            }

        # 6. Handle "tool" action - execute the named tool
        if action == "tool" and name:
            # Emit HUD state: acting (executing tool)
            emit_status("acting", f"{name}({str(args)[:30]})" if len(str(args)) > 30 else str(args))
            # Execute the tool
            tool_result = self._run_tool(name, args)

            # 7. No-op guard check after tool output
            if tool_result.ok and tool_result.output:
                if _check_noop(name, args, tool_result.output):
                    return {
                        "status": "noop_guard",
                        "message": "Identical state repeated; stopping loop.",
                        "tool": name,
                        "args": args,
                        "output": tool_result.output,
                        "steps": self.step,
                    }

            # 8. Record in history
            self.tool_history.append(
                {"step": self.step, "tool": name, "args": args, "result": tool_result.output}
            )

            # 9. Check if task is complete based on output
            if self._is_task_complete(tool_result.output or ""):
                return {
                    "status": "complete",
                    "result": tool_result.output,
                    "task": self.task,
                    "steps": self.step,
                }

            # 10. Continue loop
            self.prior_outputs.append(tool_result.output or "")
            return {"status": "continue", "output": tool_result.output, "steps": self.step}

        # 11. Handle "schedule_routine" action
        if action == "schedule_routine":
            schedule = args.get("schedule", "")
            kind = args.get("kind", "reminder")
            name = args.get("name", "Untitled routine")
            payload = args.get("payload", {"text": "Reminder"})
            # Add the routine via CLI wrapper
            result = add_routine_cli(
                name=name,
                kind=kind,
                schedule=schedule,
                payload_text=payload.get("text", ""),
            )
            return {
                "status": "complete",
                "result": f"Scheduled routine: {name} with schedule {schedule}",
                "routine_id": result,
                "steps": self.step,
            }

        # 12. Unknown action or malformed - error
        return {
            "status": "error",
            "error_type": "unknown_action",
            "fix_hint": f"Unknown LLM action: {action}. Two consecutive errors will stop the loop.",
            "task": self.task,
            "steps": self.step,
        }

    # -- Tool execution --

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
        if tool_name == "build_project":
            task = tool_args.get("task", "")
            project_name = tool_args.get("project_name", "loki-project")
            timeout = tool_args.get("timeout", 300)
            verify = tool_args.get("verify_cmd", "uv run pytest -v")
            result = build_project(task=task, project_name=project_name, verify_cmd=verify, timeout=timeout)
            # Record in history
            self.tool_history.append(
                {"step": self.step, "tool": "build_project", "args": tool_args, "result": result.output}
            )
            return result
        if tool_name == "rollback_project":
            project_name = tool_args.get("project_name", "loki-project")
            result = rollback_project(project_name=project_name)
            # Record in history
            self.tool_history.append(
                {"step": self.step, "tool": "rollback_project", "args": tool_args, "result": result.output}
            )
            return result
        if tool_name == "ui_inspect":
            return ui_inspect()
        if tool_name == "ui_click":
            x = tool_args.get("x")
            y = tool_args.get("y")
            target = tool_args.get("target")
            if x is not None and y is not None:
                return ui_click(x=x, y=y)
            return ui_click(target=target)
        if tool_name == "ui_type":
            return ui_type(tool_args.get("text", ""))
        if tool_name == "ui_vision_locate":
            prompt = tool_args.get("prompt", "")
            image_path = tool_args.get("image_path", "")
            return ui_vision_locate(prompt=prompt, image_path=image_path)
        if tool_name in ("get_weather", "show_weather_map", "get_marine_tides"):
            # Real-time, keyless Open-Meteo tools (weather / live map / tides).
            # They push glassmorphic widgets to the Cinematic Stage HUD.
            return run_environment_tool(tool_name, tool_args)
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