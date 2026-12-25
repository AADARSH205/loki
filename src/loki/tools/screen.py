"""Screen control tools for Layer 2 & 3 (Native Screen Control).

Provides:
- ui_inspect: inspects UI elements and returns ToolResult
- ui_click: clicks at position or on element, returns ToolResult
- ui_type: types text via keyboard events, returns ToolResult
- ui_vision_locate: Gemini Vision fallback for element location, returns ToolResult
"""

from __future__ import annotations

import re
from pathlib import Path

from ..core.guardrails import ToolResult, cap_output


# ============================================================================
# ui_inspect - Inspect visible UI elements via Accessibility API
# ============================================================================

def ui_inspect() -> ToolResult:
    """Inspect the frontmost AXUIElement and return a compact JSON list of interactive elements.

    Returns
    -------
    ToolResult
        ok=True with JSON output list of elements, or ok=False on error.
    """
    import subprocess
    import json

    binary = Path(__file__).parent.parent.parent / "bin" / "loki-ax"
    if not binary.exists():
        return ToolResult(
            ok=False,
            output="",
            error_type="binary_not_found",
            fix_hint=f"loki-ax binary not found at {binary}. Run scripts/build_ax.sh first.",
        )

    try:
        result = subprocess.run(
            [str(binary), "tree"],
            capture_output=True,
            text=True,
            timeout=10,
        )
        if result.returncode != 0:
            return ToolResult(
                ok=False,
                output="",
                error_type="loki_ax_error",
                fix_hint=f"loki-ax tree command failed: {result.stderr}",
            )

        output = result.stdout
        # Truncate output via guardrails cap
        display, _ = cap_output(output)

        # Parse the JSON output from loki-ax tree
        try:
            elements = json.loads(display)
        except json.JSONDecodeError as e:
            return ToolResult(
                ok=False,
                output="",
                error_type="json_parse_error",
                fix_hint=f"Failed to parse loki-ax tree output: {e}\nRaw output: {display[:200]}",
            )

        return ToolResult(ok=True, output=display)

    except subprocess.TimeoutExpired:
        return ToolResult(
            ok=False,
            output="",
            error_type="timeout",
            fix_hint="ui_inspect timed out while running loki-ax tree",
        )
    except Exception as e:
        return ToolResult(
            ok=False,
            output="",
            error_type="execution_error",
            fix_hint=f"ui_inspect unexpected error: {e}",
        )


# ============================================================================
# ui_click - Click at screen position or on identified element
# ============================================================================

def ui_click(x: int | None = None, y: int | None = None, target: str | None = None) -> ToolResult:
    """Click at screen position (x, y) via CGEvent, or on a target element.

    Parameters
    ----------
    x : int, optional
        X coordinate for the click
    y : int, optional
        Y coordinate for the click
    target : str, optional
        Identifier of the element to click (e.g., role name, title)

    Returns
    -------
    ToolResult
        ok=True if click was posted, or ok=False on error.
    """
    binary = Path(__file__).parent.parent.parent / "bin" / "loki-ax"
    if not binary.exists():
        return ToolResult(
            ok=False,
            output="",
            error_type="binary_not_found",
            fix_hint=f"loki-ax binary not found at {binary}. Run scripts/build_ax.sh first.",
        )

    try:
        if x is not None and y is not None:
            # Click at specified coordinates
            result = subprocess.run(
                [str(binary), "click", "--x", str(x), "--y", str(y)],
                capture_output=True,
                text=True,
                timeout=5,
            )
        elif target is not None:
            # For target-based clicking, we'd need tree inspection first
            # Fall back to coordinate click with a note
            return ToolResult(
                ok=False,
                output="",
                error_type="not_implemented",
                fix_hint=f"Target-based clicking not yet implemented. Use --x and --y coordinates instead.",
            )
        else:
            return ToolResult(
                ok=False,
                output="",
                error_type="missing_args",
                fix_hint="Either --x and --y coordinates or target identifier must be provided",
            )

        if result.returncode != 0:
            return ToolResult(
                ok=False,
                output="",
                error_type="loki_ax_error",
                fix_hint=f"loki-ax click command failed: {result.stderr}",
            )

        output = result.stdout
        display, _ = cap_output(output)

        return ToolResult(ok=True, output=display)

    except subprocess.TimeoutExpired:
        return ToolResult(
            ok=False,
            output="",
            error_type="timeout",
            fix_hint="ui_click timed out while running loki-ax click",
        )
    except Exception as e:
        return ToolResult(
            ok=False,
            output="",
            error_type="execution_error",
            fix_hint=f"ui_click unexpected error: {e}",
        )


# ============================================================================
# ui_type - Type text via keyboard events
# ============================================================================

def ui_type(text: str) -> ToolResult:
    """Type the given text via CGEvent keyboard events.

    Parameters
    ----------
    text : str
        The text to type

    Returns
    -------
    ToolResult
        ok=True if typing was initiated, or ok=False on error.
    """
    binary = Path(__file__).parent.parent.parent / "bin" / "loki-ax"
    if not binary.exists():
        return ToolResult(
            ok=False,
            output="",
            error_type="binary_not_found",
            fix_hint=f"loki-ax binary not found at {binary}. Run scripts/build_ax.sh first.",
        )

    try:
        # Truncate long text to avoid excessive events
        truncated_text = text
        if len(text) > 500:
            truncated_text = text[:500] + "...[truncated to 500 chars]"

        result = subprocess.run(
            [str(binary), "type", "--text", truncated_text],
            capture_output=True,
            text=True,
            timeout=10,
        )

        if result.returncode != 0:
            return ToolResult(
                ok=False,
                output="",
                error_type="loki_ax_error",
                fix_hint=f"loki-ax type command failed: {result.stderr}",
            )

        output = result.stdout
        display, _ = cap_output(output)

        return ToolResult(ok=True, output=display)

    except subprocess.TimeoutExpired:
        return ToolResult(
            ok=False,
            output="",
            error_type="timeout",
            fix_hint="ui_type timed out while running loki-ax type",
        )
    except Exception as e:
        return ToolResult(
            ok=False,
            output="",
            error_type="execution_error",
            fix_hint=f"ui_type unexpected error: {e}",
        )


# ============================================================================
# ui_vision_locate - Gemini Vision fallback for element location
# ============================================================================

def ui_vision_locate(prompt: str, image_path: str) -> ToolResult:
    """Use Gemini Vision to locate UI elements in a screenshot.

    This is the Layer 3 fallback when Layer 2 (ui_inspect/ui_click) tools
    cannot find the desired elements through direct AX inspection.

    Parameters
    ----------
    prompt : str
        Description of what element to locate/ interact with
    image_path : str
        Path to the screenshot image file

    Returns
    -------
    ToolResult
        ok=True with vision results, or ok=False on error.
    """
    image_file = Path(image_path)
    if not image_file.exists():
        return ToolResult(
            ok=False,
            output="",
            error_type="file_not_found",
            fix_hint=f"Image file not found: {image_path}",
        )

    # Check if Gemini is available by trying to import
    try:
        # Try to use the router's complete_vision method
        from src.loki.core.router import complete_vision

        # Use the router's vision capability
        result = complete_vision(prompt, str(image_file))

        if result and "ok" in result and result["ok"]:
            return ToolResult(ok=True, output=json.dumps(result))
        else:
            return ToolResult(
                ok=False,
                output="",
                error_type="vision_failed",
                fix_hint=result.get("error", "Gemini Vision failed to locate elements") if result else "Gemini Vision failed",
            )

    except ImportError:
        # Gemini not available - return a structured result indicating limitation
        return ToolResult(
            ok=False,
            output="",
            error_type="vision_unavailable",
            fix_hint="Gemini Vision is not available. Install required dependencies or use ui_inspect/ui_click instead.",
        )
    except Exception as e:
        return ToolResult(
            ok=False,
            output="",
            error_type="execution_error",
            fix_hint=f"ui_vision_locate unexpected error: {e}",
        )
