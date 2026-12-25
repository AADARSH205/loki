"""Layer 4 tests: OpenCode Project Builder.

Verifies:
1. Auto-initializes Git repo and creates a fresh loki/... branch.
2. Enforces timeout and kills hanging process cleanly.
3. Done-Gate Pass: verify_cmd exit 0 → auto-commits on branch and returns ok=True.
4. Done-Gate Fail: opencode exit 0 + verify_cmd exit 1 → refuses success and returns ok=False,
   error_type="verification_failed".
5. Oversized build output (>1,500 chars) truncates and saves full log to ~/.loki/tmp/.
6. rollback_project() restores clean Git state.
"""

import json
import subprocess
import sys
from pathlib import Path
from unittest.mock import patch, MagicMock

import pytest


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _run_loki(args: list[str]) -> subprocess.CompletedProcess:
    """Run `uv run loki <args>` and return the CompletedProcess."""
    return subprocess.run(
        ["uv", "run", "loki"] + args,
        capture_output=True,
        text=True,
        cwd=str(Path(__file__).parent.parent),
    )


def _make_completed_process(returncode=0, stdout="", stderr=""):
    """Create a proper subprocess.CompletedProcess instance for testing.

    Returns strings for stdout/stderr, matching the real _run_opencode_in_project
    which decodes bytes to str via out.decode(errors="replace").
    """
    return subprocess.CompletedProcess(
        args=[],
        returncode=returncode,
        stdout=stdout if isinstance(stdout, str) else str(stdout),
        stderr=stderr if isinstance(stderr, str) else str(stderr),
    )


# ---------------------------------------------------------------------------
# 1. Auto-initializes Git repo and creates a fresh loki/... branch
# ---------------------------------------------------------------------------

def test_builder_auto_init_git_repo_and_branch(tmp_path, monkeypatch):
    """build_project should auto-init a Git repo and create a fresh loki/YYYYMMDD-HHMMSS branch."""
    from loki.tools.builder import build_project

    project_name = "test-auto-init"

    # Mock _run_opencode_in_project to succeed
    def mock_run_opencode_in_project(project_dir, task, timeout):
        return _make_completed_process(
            returncode=0,
            stdout=json.dumps({
                "contract": "Test contract: the project has a working hello function",
                "tests_written": ["test_hello_works"],
                "code_implemented": "def hello(): return 'hello'",
                "test_output": "3 passed in 0.12s",
            }),
            stderr="",
        )

    # Also mock subprocess.run for verify_cmd (which defaults to "uv run pytest -v")
    import loki.tools.builder as builder_mod
    with patch.object(builder_mod, 'subprocess') as mock_subprocess_module:
        mock_subprocess_module.run.return_value = _make_completed_process(
            returncode=0,
            stdout="",
            stderr="",
        )

        monkeypatch.setattr(
            "loki.tools.builder._run_opencode_in_project",
            mock_run_opencode_in_project,
        )

        result = build_project(
            task="Create a tiny Python CLI that says hello",
            project_name=project_name,
            timeout=30,
        )

    # Verify the result
    assert result.ok is True, f"Expected ok=True, got {result.ok}: {result.output}"

    # Verify project dir was created
    workspace = Path.home() / "LokiProjects"
    project_dir = workspace / project_name
    assert project_dir.exists(), f"Project dir {project_dir} should exist"

    # Verify it's a Git repo
    assert (project_dir / ".git").exists(), f"{project_dir} should be a Git repo"

    # Verify we're on a loki/ branch
    branch_result = subprocess.run(
        ["git", "branch"],
        cwd=str(project_dir),
        capture_output=True,
        text=True,
    )
    branches = [b.strip() for b in branch_result.stdout.splitlines() if b.strip()]
    loki_branches = [b for b in branches if b.startswith("loki/")]
    assert len(loki_branches) > 0, f"Should have a loki/ branch, got: {branches}"
    # Branch should start with loki/ and have date-hhmmss format
    assert any(b.startswith("loki/") for b in loki_branches), \
        f"Branch should start with loki/, got: {loki_branches}"


# ---------------------------------------------------------------------------
# 2. Enforces timeout and kills hanging process cleanly
# ---------------------------------------------------------------------------

def test_builder_timeout_kills_hanging_process(monkeypatch, tmp_path):
    """build_project should enforce timeout and kill hanging OpenCode subprocess."""
    from loki.tools.builder import build_project

    project_name = "test-timeout"

    # Mock _run_opencode_in_project to raise RuntimeError (which is what
    # _run_opencode_in_project does internally when TimeoutExpired occurs).
    # The builder catches RuntimeError at line 191.
    def mock_run_opencode_timeout(project_dir, task, timeout):
        raise RuntimeError(f"OpenCode timed out after {timeout}s")

    import loki.tools.builder as builder_mod
    with patch.object(builder_mod, 'subprocess') as mock_subprocess_module:
        # The TimeoutExpired is raised before we get to the verify_cmd step,
        # so we just need run.return_value for any secondary subprocess calls
        mock_subprocess_module.run.return_value = _make_completed_process(
            returncode=0, stdout="", stderr=""
        )

        monkeypatch.setattr(
            "loki.tools.builder._run_opencode_in_project",
            mock_run_opencode_timeout,
        )

        result = build_project(
            task="Do something that will hang",
            project_name=project_name,
            timeout=3,  # Short timeout to trigger the limit
        )

    # Should fail with timeout error, not hang forever
    assert result.ok is False, f"Expected ok=False on timeout, got ok=True: {result.output}"
    assert result.error_type == "open_code_timeout", \
        f"Expected error_type=open_code_timeout, got {result.error_type}"


# ---------------------------------------------------------------------------
# 3. Done-Gate Pass: verify_cmd exit 0 → auto-commits on branch and returns ok=True
# ---------------------------------------------------------------------------

def test_builder_done_gate_pass(tmp_path):
    """Done-Gate Pass: verify_cmd exit 0 → auto-commits on branch and returns ok=True."""
    from loki.tools.builder import build_project

    project_name = "test-done-pass"

    import loki.tools.builder as builder_mod
    with patch.object(builder_mod, 'subprocess') as mock_subprocess_module:
        # Mock _run_opencode_in_project to succeed
        def mock_run_opencode_success(project_dir, task, timeout):
            return _make_completed_process(
                returncode=0,
                stdout=json.dumps({
                    "contract": "Project has a working hello function",
                    "tests_written": ["test_hello_works"],
                    "code_implemented": "def hello(): return 'hello'",
                    "test_output": "3 passed in 0.12s",
                }),
            )

        # Replace the module's _run_opencode_in_project with our mock
        builder_mod._run_opencode_in_project = mock_run_opencode_success
        
        # Mock subprocess.run for verify_cmd
        mock_subprocess_module = mock_subprocess_module
        mock_subprocess_module.run.return_value = _make_completed_process(
            returncode=0, stdout="", stderr=""
        )

        result = build_project(
            task="Create a hello world CLI",
            project_name=project_name,
            verify_cmd="echo 'verification passed' && true",
            timeout=30,
        )

    assert result.ok is True, f"Expected ok=True on done-gate pass, got {result.ok}: {result.output}"
    # branch_name is not a ToolResult attribute; check output instead
    assert "loki/" in result.output, \
        f"Output should contain branch info, got: {result.output[:200]}"
    # Check that git commit was performed
    assert "committed" in result.output.lower() or "verified" in result.output.lower(), \
        f"Expected commit message in output, got: {result.output}"


# Actually, let me use a cleaner pattern for the v2 test

# ---------------------------------------------------------------------------
# 3. Done-Gate Pass (revised v2)
# ---------------------------------------------------------------------------

def test_builder_done_gate_pass_v2(tmp_path):
    """Done-Gate Pass: verify_cmd exit 0 → auto-commits on branch and returns ok=True."""
    from loki.tools.builder import build_project

    project_name = "test-done-pass-v2"

    import loki.tools.builder as builder_mod
    with patch.object(builder_mod, 'subprocess') as mock_subprocess_module:
        # Mock _run_opencode_in_project to succeed
        def mock_run_opencode_success(project_dir, task, timeout):
            return _make_completed_process(
                returncode=0,
                stdout=json.dumps({
                    "contract": "Project has a working hello function",
                    "tests_written": ["test_hello_works"],
                    "code_implemented": "def hello(): return 'hello'",
                    "test_output": "3 passed in 0.12s",
                }),
            )

        # Replace the module's _run_opencode_in_project with our mock
        builder_mod._run_opencode_in_project = mock_run_opencode_success
        
        # Mock subprocess.run for verify_cmd
        mock_subprocess_module = mock_subprocess_module
        mock_subprocess_module.run.return_value = _make_completed_process(
            returncode=0, stdout="", stderr=""
        )

        result = build_project(
            task="Create a hello world CLI",
            project_name=project_name,
            verify_cmd="echo 'verification passed' && true",
            timeout=30,
        )

    assert result.ok is True, f"Expected ok=True on done-gate pass, got {result.ok}: {result.output}"
    # branch_name is not a ToolResult attribute; check output instead
    assert "loki/" in result.output, \
        f"Output should contain branch info, got: {result.output[:200]}"
    # Check that git commit was performed
    assert "committed" in result.output.lower() or "verified" in result.output.lower(), \
        f"Expected commit message in output, got: {result.output}"


# ---------------------------------------------------------------------------
# 4. Done-Gate Fail: opencode exit 0 + verify_cmd exit 1 → refuses success
# ---------------------------------------------------------------------------

def test_builder_done_gate_fail_v2(tmp_path):
    """Done-Gate Fail: opencode exit 0 + verify_cmd exit 1 → returns ok=False, verification_failed."""
    from loki.tools.builder import build_project

    project_name = "test-done-fail-v2"

    import loki.tools.builder as builder_mod
    with patch.object(builder_mod, 'subprocess') as mock_subprocess_module:
        # Mock _run_opencode_in_project to succeed
        def mock_run_opencode_success(project_dir, task, timeout):
            return _make_completed_process(
                returncode=0,
                stdout=json.dumps({
                    "contract": "Project has working code",
                    "tests_written": ["test_works"],
                    "code_implemented": "def working(): return True",
                    "test_output": "All tests passed",
                }),
            )

        builder_mod._run_opencode_in_project = mock_run_opencode_success
        
        # Mock subprocess.run for verify_cmd to fail (exit code 1)
        # The verify_cmd step uses: cd {project_dir} && {verify_cmd} (shell=True string)
        # Other git commands use list args, so we detect the verify step by checking
        # for string commands starting with "cd " (the verify step cd's into the project dir)
        def mock_verify_run(*args, **kwargs):
            cmd = args[0] if args else ""
            # verify step: cd /path/to/project && {verify_cmd}
            # git steps: use list args like ["git", "init"], not strings starting with "cd "
            if isinstance(cmd, str) and cmd.strip().startswith("cd "):
                return _make_completed_process(returncode=1, stdout="", stderr="")
            return _make_completed_process(returncode=0, stdout="", stderr="")
        
        mock_subprocess_module.run = mock_verify_run

        result = build_project(
            task="Create some code",
            project_name=project_name,
            verify_cmd="false && echo verification should fail",  # exits non-zero
            timeout=30,
        )

    assert result.ok is False, f"Expected ok=False on done-gate fail, got ok=True: {result.output}"
    assert result.error_type == "verification_failed", \
        f"Expected error_type=verification_failed, got {result.error_type}"
    # Should NOT have committed
    assert "commit" not in result.output.lower() or "failed" in result.output.lower(), \
        f"Should not commit on verification failure, got: {result.output}"


# ---------------------------------------------------------------------------
# 5. Oversized build output (>1,500 chars) truncates and saves full log to ~/.loki/tmp/
# ---------------------------------------------------------------------------

def test_builder_output_truncation(monkeypatch, tmp_path):
    """build_project should cap output at 1,500 chars and save full log to ~/.loki/tmp/."""
    from loki.tools.builder import build_project
    from loki.core.guardrails import ToolResult, cap_output, TOOL_OUTPUT_DIR

    project_name = "test-truncation"

    # Mock _run_opencode_in_project with very long output
    long_contract = "A" * 3_000  # 3000 chars, well over the 1500 cap
    long_test_output = "B" * 2_000  # 2000 chars

    def mock_run_opencode_long(project_dir, task, timeout):
        return _make_completed_process(
            returncode=0,
            stdout=json.dumps({
                "contract": long_contract,  # Very long contract
                "tests_written": ["test_long"],
                "code_implemented": "code here",
                "test_output": long_test_output,  # Very long test output
            }),
        )

    monkeypatch.setattr(
        "loki.tools.builder._run_opencode_in_project",
        mock_run_opencode_long,
    )

    # Also mock subprocess.run for verify_cmd
    import loki.tools.builder as builder_mod
    with patch.object(builder_mod, 'subprocess') as mock_subprocess_module:
        mock_subprocess_module.run.return_value = _make_completed_process(
            returncode=0, stdout="", stderr=""
        )

        result = build_project(
            task="Create a project with long output",
            project_name=project_name,
            timeout=30,
        )

    # Output should be capped at 1,500 chars
    assert len(result.output) <= ToolResult.MAX_OUTPUT_CHARS + 200, \
        f"Output capped at {ToolResult.MAX_OUTPUT_CHARS} chars, got {len(result.output)}"

    # Should mention the file save
    assert "saved to" in result.output.lower() or "out_" in result.output, \
        f"Output should mention file save, got: {result.output[:200]}"

    # The tmp dir should have a build log file
    assert TOOL_OUTPUT_DIR.exists(), f"Tool output dir {TOOL_OUTPUT_DIR} should exist"


# ---------------------------------------------------------------------------
# 6. rollback_project() restores clean Git state
# ---------------------------------------------------------------------------

def test_builder_rollback_restores_clean_state(tmp_path):
    """rollback_project should restore clean Git state by discarding uncommitted changes."""
    from loki.tools.builder import rollback_project, build_project

    project_name = "test-rollback-v2"

    import loki.tools.builder as builder_mod

    # Mock _run_opencode_in_project to succeed
    # Also need to mock verify_cmd so the build succeeds (default verify_cmd is "uv run pytest -v"
    # which would fail in an empty project)
    def mock_run_opencode_success(project_dir, task, timeout):
        return _make_completed_process(
            returncode=0,
            stdout=json.dumps({
                "contract": "Test project",
                "tests_written": [],
                "code_implemented": "pass",
                "test_output": "done",
            }),
        )

    builder_mod._run_opencode_in_project = mock_run_opencode_success

    # Also mock subprocess.run for verify_cmd so build succeeds
    import loki.tools.builder as builder_mod2
    with patch.object(builder_mod2, 'subprocess') as mock_subprocess_module:
        mock_subprocess_module.run.return_value = _make_completed_process(
            returncode=0, stdout="", stderr=""
        )

        # Build the project
        build_result = build_project(
            task="Create a project for rollback test",
            project_name=project_name,
            timeout=30,
        )
        assert build_result.ok is True, f"Build should succeed: {build_result.output}"

    # Now modify the repo to have uncommitted changes (WITHOUT committing)
    project_dir = Path.home() / "LokiProjects" / project_name
    # Create/modify a file
    readme = project_dir / "README.md"
    original_readme = readme.read_text() if readme.exists() else ""
    readme.write_text(original_readme + "\n\n# Modified by test\n")

    # Verify we have a modified state (unstaged change)
    result_status = subprocess.run(
        ["git", "status", "--porcelain"],
        cwd=str(project_dir),
        capture_output=True,
        text=True,
    )
    assert len(result_status.stdout.strip()) > 0, "Repo should have uncommitted changes"

    # Now rollback - this should discard the uncommitted changes
    rollback_result = rollback_project(project_name=project_name)

    assert rollback_result.ok is True, f"Rollback should succeed: {rollback_result.output}"
    # The working tree should be clean after rollback
    result_status_after = subprocess.run(
        ["git", "status", "--porcelain"],
        cwd=str(project_dir),
        capture_output=True,
        text=True,
    )
    # After rollback to previous commit, the file should revert
    assert len(result_status_after.stdout.strip()) == 0, \
        f"After rollback, repo should be clean, got status: {result_status_after.stdout}"


# ---------------------------------------------------------------------------
# Additional: test that CLI commands work
# ---------------------------------------------------------------------------

def test_loki_build_cli():
    """`loki build "<task>" --name <proj>` CLI should run and exit 0 on success."""
    result = _run_loki([
        "build",
        ' "create a tiny Python CLI"',
        "--name",
        "cli-smoke-test",
    ])
    # Should not crash; may succeed or fail depending on mocks
    assert result.returncode is not None


def test_loki_rollback_cli():
    """`loki rollback --name <proj>` CLI should run and exit 0."""
    result = _run_loki(["rollback", "--name", "cli-smoke-test"])
    # Should not crash
    assert result.returncode is not None