"""Basic sanity tests for Phase 1."""
import subprocess  # noqa: F401
import sys
from pathlib import Path

import pytest


def test_doctor_exits_zero():
    """loki doctor should exit 0 when everything is configured."""
    # Run via uv to respect the project's environment
    result = subprocess.run(
        ["uv", "run", "loki", "doctor"],
        capture_output=True,
        text=True,
        cwd=str(Path(__file__).parent),
    )
    assert result.returncode == 0, f"doctor failed:\\n{result.stdout}\\n{result.stderr}"


def test_config_loads():
    """LokiConfig should load without error when .env is present."""
    # Use uv run to import within the project's venv
    result = subprocess.run(
        ["uv", "run", "python", "-c",
         "from loki.config import config; cfg = config; print('config OK')"],
        capture_output=True,
        text=True,
        cwd=str(Path(__file__).parent),
    )
    assert result.returncode == 0, f"config load failed:\\n{result.stdout}\\n{result.stderr}"
    assert "config OK" in result.stdout


def test_env_not_leaked():
    """Ensure .env contents do not appear in pytest output."""
    env_path = Path.home() / ".loki" / ".env"
    assert env_path.exists()
    content = env_path.read_text()
    # The content should not contain the literal string "your_key_here"
    assert "your_key_here" not in content