"""Screen control tools for Layer 2 & 3 (Native Screen Control).

Provides:
- ui_inspect: inspects UI elements and returns ToolResult
- ui_click: clicks at position or on element, returns ToolResult
- ui_type: types text via keyboard events, returns ToolResult
- ui_vision_locate: Gemini Vision fallback for element location, returns ToolResult
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import uuid
from pathlib import Path
from typing import Optional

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

SENSITIVE_KEYWORDS = {
    "Passwords",
    "Keychain",
    ".env",
    "1Password",
    "Bitwarden",
    "Bank",
    "Privacy & Security",
}


def _is_sensitive_window(window_title: str) -> bool:
    """Check if a window title contains sensitive keywords."""
    title_lower = window_title.lower()
    return any(kw.lower() in title_lower for kw in SENSITIVE_KEYWORDS)


def ui_vision_locate(prompt: str, image_path: str | None = None) -> ToolResult:
    """Use Gemini Vision to locate UI elements in a screenshot.

    This is the Layer 3 fallback when Layer 2 (ui_inspect/ui_click) tools
    cannot find the desired elements through direct AX inspection.

    Parameters
    ----------
    goal : str
        Description of what element to locate/interact with
    image_path : str, optional
        Path to the screenshot image file. If None, captures screen first.

    Returns
    -------
    ToolResult
        ok=True with vision results, or ok=False on error.
    """
    # ── If image_path is None, capture screen first ─────────────────────
    if image_path is None:
        try:
            # Check for sensitive windows first using AX inspection
            binary = Path(__file__).parent.parent.parent / "bin" / "loki-ax"
            if binary.exists():
                result = subprocess.run(
                    [str(binary), "tree"],
                    capture_output=True,
                    text=True,
                    timeout=5,
                )
                if result.returncode == 0:
                    try:
                        tree_data = json.loads(result.stdout)
                        # Check window titles for sensitive keywords
                        for element in tree_data if isinstance(tree_data, list) else []:
                            if isinstance(element, dict) and "title" in element:
                                if _is_sensitive_window(element["title"]):
                                    return ToolResult(
                                        ok=False,
                                        output="",
                                        error_type="privacy_blocked",
                                        fix_hint=f"Sensitive window detected: {element['title']}. Operation blocked for privacy.",
                                    )
                    except (json.JSONDecodeError, KeyError):
                        pass
        except Exception:
            pass

        # Capture screen using screencapture
        tmp_dir = Path.home() / ".loki" / "tmp"
        tmp_dir.mkdir(parents=True, exist_ok=True)
        screenshot_path = tmp_dir / f"screen_{uuid.uuid4().hex[:8]}.png"

        try:
            subprocess.run(
                ["screencapture", "-x", str(screenshot_path)],
                check=True,
                timeout=5,
            )

            # Call complete_vision with the captured image
            from ..core.router import complete_vision

            result = complete_vision(goal, str(screenshot_path))

            # Delete temp PNG in finally-style
            try:
                screenshot_path.unlink(missing_ok=True)
            except Exception:
                pass

            if result and result.get("ok"):
                return ToolResult(ok=True, output=json.dumps(result))
            else:
                return ToolResult(
                    ok=False,
                    output="",
                    error_type="vision_failed",
                    fix_hint=result.get("error", "Gemini Vision failed to locate elements") if result else "Gemini Vision failed",
                )
        except Exception as e:
            # Clean up temp file on error
            try:
                screenshot_path.unlink(missing_ok=True)
            except Exception:
                pass
            return ToolResult(
                ok=False,
                output="",
                error_type="execution_error",
                fix_hint=f"ui_vision_locate error during screen capture: {e}",
            )

    # ── If image_path provided, check sensitive windows and use vision ────
    else:
        image_file = Path(image_path)
        if not image_file.exists():
            return ToolResult(
                ok=False,
                output="",
                error_type="file_not_found",
                fix_hint=f"Image file not found: {image_path}",
            )

        # Check for sensitive window keywords in the goal
        goal_lower = goal.lower()
        for kw in SENSITIVE_KEYWORDS:
            if kw.lower() in goal_lower:
                return ToolResult(
                    ok=False,
                    output="",
                    error_type="privacy_blocked",
                    fix_hint=f"Sensitive keyword detected in goal: '{kw}'. Operation blocked for privacy.",
                )

        # Use router's complete_vision
        try:
            from ..core.router import complete_vision

            result = complete_vision(goal, str(image_file))

            if result and result.get("ok"):
                return ToolResult(ok=True, output=json.dumps(result))
            else:
                return ToolResult(
                    ok=False,
                    output="",
                    error_type="vision_failed",
                    fix_hint=result.get("error", "Gemini Vision failed to locate elements") if result else "Gemini Vision failed",
                )
        except ImportError:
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
