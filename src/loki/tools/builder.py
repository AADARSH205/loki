"""OpenCode Project Builder (Layer 4).

Provides `build_project()` and `rollback_project()` for autonomous
project creation with test-first build contracts, git branching,
and hard verification gates.

All functions return `ToolResult` and cap outputs at 1,500 chars.
"""

from __future__ import annotations

import asyncio
import json
import os
import re
import shlex
import signal
import shutil
import subprocess
import sys
from datetime import datetime
from pathlib import Path
from typing import Any, Optional

from loki.core.guardrails import ToolResult, cap_output, TOOL_OUTPUT_DIR


# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

DEFAULT_WORKSPACE = Path.home() / "LokiProjects"
BROWSER_PROFILE_DIR = Path.home() / ".loki" / "browser-profile"
TMP_DIR = Path.home() / ".loki" / "tmp"
BUILD_TMP_DIR = TMP_DIR / "builds"

#: Maximum characters in tool output before truncation
MAX_OUTPUT_CHARS = ToolResult.MAX_OUTPUT_CHARS

#: Git branch prefix for Loki-built projects
BRANCH_PREFIX = "loki/"


# ---------------------------------------------------------------------------
# Helper: run OpenCode subprocess inside a project directory
# ---------------------------------------------------------------------------

def _run_opencode_in_project(
    project_dir: Path,
    task: str,
    timeout: int,
) -> subprocess.CompletedProcess:
    """Run `opencode run "<task>"` inside *project_dir* with timeout."""

    # Build the prompt argument as a single quoted string to pass through
    # The structured prompt enforces Test-First Build Contract
    prompt = (
        "TEST-FIRST BUILD CONTRACT:\n"
        "1. First, write a BUILD_CONTRACT.md file in the project root with exactly 3–5 acceptance checks "
        "that define when the build is successful. Each check should be a concise, testable requirement.\n"
        "2. Then, write pytest unit tests that verify the acceptance checks, following TDD: write tests first, "
        "then implement minimal code to pass them.\n"
        "3. Implement the smallest working code that satisfies the tests and acceptance checks.\n"
        "4. Ensure all tests pass with `uv run pytest -v`.\n"
        "5. Return a summary of what was built, the contract checks, and test results.\n\n"
        f"TASK: {task}\n\n"
        "Return your work as a JSON object with keys: "
        "`contract` (the BUILD_CONTRACT.md content summary), `tests_written` (list of test names), "
        "`code_implemented` (brief description), `test_output` (pytest -v output string)."
    )

    cmd = [
        "opencode",
        "run",
        f'"{prompt}"',
    ]

    # Set up the project directory as cwd
    env = os.environ.copy()
    env["PYTHONPATH"] = str(Path(__file__).parent.parent / "src")
    if "PATH" in env:
        env["PATH"] += f":{shutil.which('python3')}"

    proc = subprocess.Popen(
        cmd,
        cwd=str(project_dir),
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        env=env,
    )

    try:
        out, err = proc.communicate(timeout=timeout)
    except subprocess.TimeoutExpired as e:
        # Cleanly terminate the subprocess group
        os.killpg(os.getpgid(proc.pid), signal.SIGTERM)
        proc.wait(timeout=5)
        raise RuntimeError(f"OpenCode timed out after {timeout}s") from e

    return subprocess.CompletedProcess(
        args=cmd,
        returncode=proc.returncode,
        stdout=out.decode(errors="replace"),
        stderr=err.decode(errors="replace"),
    )


# ---------------------------------------------------------------------------
# build_project
# ---------------------------------------------------------------------------

def build_project(
    task: str,
    project_name: str,
    verify_cmd: str = "uv run pytest -v",
    timeout: int = 300,
) -> ToolResult:
    """Build a new project with test-first OpenCode contract.

    Steps:
    1. Ensure workspace root exists and project dir is a Git repo (init + initial commit if new).
    2. Create and checkout a fresh Git branch ``loki/YYYYMMDD-HHMMSS``.
    3. Run ``opencode run "<structured_prompt>"`` inside the project with
       test-first build contract (write BUILD_CONTRACT.md + tests, then implement).
    4. Hard verification gate: independently run ``verify_cmd`` after OpenCode exits.
       - exit 0 → commit on branch, return ok=True
       - exit non-zero → return ok=False, verification_failed error

    All tool output is capped at 1,500 chars via ToolResult.__post_init__.
    """
    # -- Step 1: Ensure workspace root exists --
    workspace = DEFAULT_WORKSPACE
    workspace.mkdir(parents=True, exist_ok=True)

    # -- Step 2: Ensure project dir exists and is a Git repo --
    project_dir = workspace / project_name
    initial_commit = False

    if not project_dir.exists():
        project_dir.mkdir(parents=True, exist_ok=True)
        # Initialize as Git repo
        subprocess.run(["git", "init"], cwd=str(project_dir), check=True, capture_output=True)
        subprocess.run(
            ["git", "config", "user.name", "Loki Bot"],
            cwd=str(project_dir),
            check=True,
            capture_output=True,
        )
        subprocess.run(
            ["git", "config", "user.email", "loki@local"],
            cwd=str(project_dir),
            check=True,
            capture_output=True,
        )
        initial_commit = True
    else:
        # Verify it's a Git repo
        if not (project_dir / ".git").exists():
            # Initialize as Git repo
            subprocess.run(["git", "init"], cwd=str(project_dir), check=True, capture_output=True)

    # -- Step 3: Create a fresh branch --
    branch_name = f"{BRANCH_PREFIX}{datetime.now().strftime('%Y%m%d-%H%M%S')}"
    subprocess.run(
        ["git", "checkout", "-b", branch_name],
        cwd=str(project_dir),
        check=True,
        capture_output=True,
    )

    # If initial commit, create a README and commit
    if initial_commit:
        readme = project_dir / "README.md"
        readme.write_text(f"# {project_name}\n\nBuilt by Loki on {datetime.now().isoformat()}\n")
        subprocess.run(
            ["git", "add", "."],
            cwd=str(project_dir),
            check=True,
            capture_output=True,
        )
        subprocess.run(
            ["git", "commit", "-m", "initial: Loki-built project"],
            cwd=str(project_dir),
            check=True,
            capture_output=True,
        )

    # -- Step 4: Run OpenCode inside the project --
    try:
        proc_result = _run_opencode_in_project(project_dir, task, timeout)
    except RuntimeError as e:
        # Timeout occurred
        return _build_tool_result(
            ok=False,
            error_type="open_code_timeout",
            output=str(e),
            fix_hint=f"OpenCode timed out after {timeout}s. Branch {branch_name} left as-is.",
            project_dir=str(project_dir),
            branch_name=branch_name,
        )

    # -- Step 5: Hard verification gate --
    # Run the verify_cmd independently inside the project folder
    verify_full_cmd = f"cd {project_dir} && {verify_cmd}"
    verify_result = subprocess.run(
        verify_full_cmd,
        shell=True,
        capture_output=True,
        text=True,
        timeout=timeout,
    )

    # Cap the output
    capped_output, full_file = cap_output(
        proc_result.stdout + proc_result.stderr + verify_result.stdout + verify_result.stderr
    )

    if verify_result.returncode == 0:
        # Success: commit everything on the branch
        try:
            subprocess.run(
                ["git", "add", "-A"],
                cwd=str(project_dir),
                check=True,
                capture_output=True,
            )
            subprocess.run(
                ["git", "commit", "-m", "build verified: OpenCode project passed verification"],
                cwd=str(project_dir),
                check=True,
                capture_output=True,
            )
        except subprocess.CalledProcessError as commit_err:
            # If commit fails, still return ok but with warning
            return _build_tool_result(
                ok=True,
                output=capped_output + f"\nWarning: git commit issue: {commit_err}",
                fix_hint="Build passed verification but git commit had issues.",
                project_dir=str(project_dir),
                branch_name=branch_name,
            )

        return _build_tool_result(
            ok=True,
            output=capped_output
            + f"\n\n✅ Verification passed on branch '{branch_name}'. Project at {project_dir}.",
            fix_hint=None,
            project_dir=str(project_dir),
            branch_name=branch_name,
            test_summary="All acceptance checks passed; project committed on branch.",
        )
    else:
        # Verification failed - do NOT commit as passing
        # Still cap and return failure
        capped_verify = cap_output(verify_result.stdout + verify_result.stderr)[0]

        return _build_tool_result(
            ok=False,
            error_type="verification_failed",
            output=capped_output
            + f"\n\n❌ Verification failed on branch '{branch_name}'. "
            f"Verify cmd exit code: {verify_result.returncode}. "
            f"Inspect git diff or fix tests.",
            fix_hint=f"Tests failed on branch {branch_name}. Inspect git diff or fix.",
            project_dir=str(project_dir),
            branch_name=branch_name,
            test_summary="Verification failed; no commit performed.",
        )


def rollback_project(project_name: str) -> ToolResult:
    """Rollback a Loki-built project to its previous branch/commit.

    Cleanly discards uncommitted changes and checks out the previous branch.
    Returns ok=True with summary if successful, or ok=False if the project
    doesn't exist or has no previous state.
    """
    workspace = DEFAULT_WORKSPACE
    project_dir = workspace / project_name

    if not project_dir.exists():
        return _build_tool_result(
            ok=False,
            error_type="project_not_found",
            output=f"Project directory not found: {project_dir}",
            fix_hint=f"Create the project first with: loki build \"<task>\" --name {project_name}",
        )

    if not (project_dir / ".git").exists():
        return _build_tool_result(
            ok=False,
            error_type="not_git_repo",
            output=f"Directory is not a Git repo: {project_dir}",
            fix_hint=f"{project_dir} is not a Git repo.",
        )

    # Change to project dir and reset uncommitted changes
    # First, stash any uncommitted changes
    subprocess.run(
        ["git", "stash"],
        cwd=str(project_dir),
        check=False,
        capture_output=True,
    )

    # List branches to find if there's a previous one
    result = subprocess.run(
        ["git", "branch", "-a"],
        cwd=str(project_dir),
        capture_output=True,
        text=True,
    )

    branches = [b.strip() for b in result.stdout.splitlines() if b.strip() and BRANCH_PREFIX in b]

    if not branches:
        # No loki/ branches found; try checking out main/master or just return
        # Try to reset to last commit
        subprocess.run(
            ["git", "reset", "--hard", "HEAD"],
            cwd=str(project_dir),
            capture_output=True,
        )
        # Remove the branch we created
        subprocess.run(
            ["git", "branch", "-D", f"loki/{datetime.now().strftime('%Y%m%d-%H%M%S')}"],
            cwd=str(project_dir),
            capture_output=True,
        )
        return _build_tool_result(
            ok=True,
            output=f"Project {project_name} had no previous loki/ branch. State reset to last commit.",
        )

    # Sort branches by date (most recent first) and checkout the most recent previous
    # The most recent loki/ branch is typically the one we want to keep or revert to
    branches.sort(reverse=True)

    # Checkout the most recent previous branch
    target_branch = branches[0]
    subprocess.run(
        ["git", "checkout", target_branch],
        cwd=str(project_dir),
        check=True,
        capture_output=True,
    )

    # Reset the most recent loki/ branch to match current state (discard it)
    if len(branches) > 1:
        # There are multiple loki/ branches; reset the most recent one
        old_branch = branches[0]
        subprocess.run(
            ["git", "branch", "-D", old_branch],
            cwd=str(project_dir),
            capture_output=True,
        )

    return _build_tool_result(
        ok=True,
        output=f"Rolled back project {project_name}. Checked out branch '{target_branch}'.",
    )


# ---------------------------------------------------------------------------
# Internal helper: build a ToolResult with common fields
# ---------------------------------------------------------------------------

def _build_tool_result(
    ok: bool,
    error_type: Optional[str] = None,
    output: str = "",
    fix_hint: Optional[str] = None,
    project_dir: Optional[str] = None,
    branch_name: Optional[str] = None,
    test_summary: Optional[str] = None,
) -> ToolResult:
    """Construct a ToolResult with builder-specific fields capped at 1,500 chars."""
    raw_output = output
    # Apply cap_output to ensure 1,500-char limit
    capped, full_file = cap_output(raw_output if raw_output else "")

    result = ToolResult(
        ok=ok,
        output=capped,
        error_type=error_type,
        fix_hint=fix_hint,
    )

    # Append project/branch info to output if provided (still within cap)
    extra_info = ""
    if project_dir:
        extra_info += f"\nProject: {project_dir}"
    if branch_name:
        extra_info += f"\nBranch: {branch_name}"
    if test_summary:
        extra_info += f"\nTest Summary: {test_summary}"

    # If adding extra info would exceed cap, just keep the capped output
    if len(result.output) + len(extra_info) <= ToolResult.MAX_OUTPUT_CHARS:
        result.output += extra_info

    return result


# ---------------------------------------------------------------------------
# AgentLoop integration (lazy - called from cli.py after all imports)
# ---------------------------------------------------------------------------

def integrate_builder_into_loop() -> None:
    """Import and register build_project/rollback_project into AgentLoop.

    Must be called after all modules are imported to avoid circular imports.
    """
    from loki.core.loop import AgentLoop

    # Extend AgentLoop._run_tool to recognize builder tool names
    original_run_tool = AgentLoop._run_tool

    def _run_tool_with_builder(self, tool_name: str, tool_args: dict[str, Any]) -> ToolResult:
        if tool_name == "build_project":
            project_name = tool_args.get("project_name", "loki-project")
            task = tool_args.get("task", "")
            timeout = tool_args.get("timeout", 300)
            verify = tool_args.get("verify_cmd", "uv run pytest -v")
            result = build_project(task=task, project_name=project_name, verify_cmd=verify, timeout=timeout)
            # Record in history
            self.tool_history.append(
                {"step": self.step, "tool": "build_project", "args": tool_args, "result": result.output}
            )
            return result
        elif tool_name == "rollback_project":
            project_name = tool_args.get("project_name", "loki-project")
            result = rollback_project(project_name=project_name)
            # Record in history
            self.tool_history.append(
                {"step": self.step, "tool": "rollback_project", "args": tool_args, "result": result.output}
            )
            return result
        return original_run_tool(self, tool_name, tool_args)

    AgentLoop._run_tool = _run_tool_with_builder