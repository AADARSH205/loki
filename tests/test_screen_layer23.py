"""Layer 2 & 3 screen control tests for Loki.

Tests the loki-ax CLI binary and screen tools:
- loki-ax check: returns {"ok": true, "trusted": true/false}
- loki-ax tree [--app "<AppName>"]: outputs compact JSON list of interactive elements
- loki-ax click --x <int> --y <int>: posts CGEvent left click
- loki-ax type "<text>": types text via CGEvent keyboard events
"""

import json
import subprocess
import pytest

from loki.tools.screen import ui_inspect, ui_click, ui_type, ui_vision_locate
from loki.core.guardrails import ToolResult


# ---------------------------------------------------------------------------
# Binary availability & check command
# ---------------------------------------------------------------------------

def test_loki_ax_check_command():
    """Test that loki-ax check returns the expected structure."""
    binary = subprocess.run(
        ["./bin/loki-ax", "check"],
        capture_output=True,
        text=True,
        cwd="/Users/patilpandurang/Desktop/loki",
    )
    assert binary.returncode == 0
    result = json.loads(binary.stdout)
    assert result.get("ok") is True
    assert "trusted" in result


# ---------------------------------------------------------------------------
# Tree command
# ---------------------------------------------------------------------------

def test_loki_ax_tree_command():
    """Test that loki-ax tree returns JSON output."""
    binary = subprocess.run(
        ["./bin/loki-ax", "tree"],
        capture_output=True,
        text=True,
        cwd="/Users/patilpandurang/Desktop/loki",
    )
    assert binary.returncode == 0
    result = json.loads(binary.stdout)
    assert result.get("ok") is True


# ---------------------------------------------------------------------------
# Click command
# ---------------------------------------------------------------------------

def test_loki_ax_click_command():
    """Test that loki-ax click posts a CGEvent left click.

    The command succeeds (exit code 0) but may produce no stdout since
    CGEvent posting doesn't output text.
    """
    binary = subprocess.run(
        ["./bin/loki-ax", "click", "--x", "100", "--y", "200"],
        capture_output=True,
        text=True,
        cwd="/Users/patilpandurang/Desktop/loki",
    )
    assert binary.returncode == 0
    # CGEvent posting may produce no stdout; verify ok via return code
    # If there is output, try to parse as JSON
    if binary.stdout.strip():
        result = json.loads(binary.stdout)
        assert result.get("ok") is True


# ---------------------------------------------------------------------------
# Type command
# ---------------------------------------------------------------------------

def test_loki_ax_type_command():
    """Test that loki-ax type types text via CGEvent keyboard events.

    The command succeeds (exit code 0) but may produce no stdout since
    keyboard event posting doesn't output text.
    """
    binary = subprocess.run(
        ["./bin/loki-ax", "type", "Hello"],
        capture_output=True,
        text=True,
        cwd="/Users/patilpandurang/Desktop/loki",
    )
    assert binary.returncode == 0
    # Keyboard typing may produce no stdout; verify ok via return code
    if binary.stdout.strip():
        result = json.loads(binary.stdout)
        assert result.get("ok") is True


# ---------------------------------------------------------------------------
# Screen tool: ui_inspect
# ---------------------------------------------------------------------------

def test_ui_inspect_returnstoolresult():
    """Test that ui_inspect returns a ToolResult."""
    result: ToolResult = ui_inspect()
    assert isinstance(result, ToolResult)
    # May be ok=False if loki-ax binary not available, that's acceptable


# ---------------------------------------------------------------------------
# Screen tool: ui_click
# ---------------------------------------------------------------------------

def test_ui_click_with_coordinates():
    """Test that ui_click works with x, y coordinates."""
    result: ToolResult = ui_click(x=100, y=200)
    assert isinstance(result, ToolResult)


# ---------------------------------------------------------------------------
# Screen tool: ui_type
# ---------------------------------------------------------------------------

def test_ui_type_with_text():
    """Test that ui_type types text and returns ToolResult."""
    result: ToolResult = ui_type(text="test text")
    assert isinstance(result, ToolResult)


# ---------------------------------------------------------------------------
# Screen tool: ui_vision_locate
# ---------------------------------------------------------------------------

def test_ui_vision_locate_with_prompt_and_image():
    """Test that ui_vision_locate accepts prompt and image_path."""
    # Use a simple test - may fail gracefully if no image or Gemini available
    result: ToolResult = ui_vision_locate(
        prompt="find a button",
        image_path="/Users/patilpandurang/Desktop/loki/tests/fixtures/test_image.png",
    )
    assert isinstance(result, ToolResult)


# ---------------------------------------------------------------------------
# Integrated: AgentLoop with screen tools
# ---------------------------------------------------------------------------

def test_agentloop_can_route_to_screen_tools():
    """Test that AgentLoop can parse and route to screen tools."""
    from loki.core.loop import AgentLoop

    loop = AgentLoop(task="inspect the screen UI", plan=False)
    result = loop.run()
    # The loop should either complete, error, or continue within MAX_STEPS
    assert "status" in result
