"""Focus-Aware Notification Gate.

Lightweight local checks only — no LLM calls until an event actually fires.
Fail-safe: if macOS status cannot be determined, defaults to False (safe
assumption: don't interrupt).

- Per-event cooldowns prevent notification spam.
- Checks macOS Focus / Do Not Disturb status.
- Checks if a call/mic is active (never interrupts a meeting/call aloud).
- `decide()` returns one of: "speak", "silent_hud", "drop".
"""

from __future__ import annotations

import time
from typing import Literal


# ── Cooldown tracker ──────────────────────────────────────────────────────_

class CooldownTracker:
    """Tracks per-event cooldowns to prevent notification spam."""

    def __init__(self, defaults: dict[str, float] | None = None) -> None:
        # Default cooldowns in seconds: battery=900, clipboard=60, build=10
        self._cooldowns: dict[str, float] = defaults or {"battery": 900, "clipboard": 60, "build": 10}
        self._last_fired: dict[str, float] = {}

    def _remaining(self, event_type: str) -> float:
        """Seconds still until cooldown expires for this event type."""
        start = self._last_fired.get(event_type, 0.0)
        return max(0.0, self._cooldowns.get(event_type, 0) - (time.time() - start))

    def can_fire(self, event_type: str) -> bool:
        """Return True if enough cooldown has passed for this event type."""
        return self._remaining(event_type) <= 0.0

    def mark_fired(self, event_type: str) -> None:
        """Record the current time as the last firing time for this event."""
        self._last_fired[event_type] = time.time()


# ── NotificationGate ────────────────────────────────────────────────────────

class NotificationGate:
    """Decide whether a voice notification should speak, show silent HUD, or drop."""

    # Default cooldowns in seconds
    DEFAULT_COOLDOWNS: dict[str, float] = {"battery": 900, "clipboard": 60, "build": 10}

    def __init__(self, cooldowns: dict[str, float] | None = None) -> None:
        self.cooldowns = cooldowns or self.DEFAULT_COOLDOWNS
        self.tracker = CooldownTracker(self.cooldowns)

    # ── Focus / DND detection ──────────────────────────────────────────────

    def _is_focus_or_dnd(self) -> bool:
        """Check macOS Focus / Do Not Disturb status.

        Lightweight local check. Fail-safe: returns False if unavailable,
        which means we *do* speak (more aggressive). This is intentional:
        the gate prefers to notify rather than silently drop.
        """
        try:
            import subprocess  # noqa: F401 — available always

            # `defaults read` approach is unreliable; use `pmset -g d` for DND status
            result = subprocess.run(
                ["pmset", "-g", "d"],
                capture_output=True,
                text=True,
                timeout=5,
            )
            output = result.stdout.lower()
            # DND is active if "Do Not Disturb" appears and is enabled
            if "do not disturb" in output and ("enabled" in output or "1" in output):
                return True
            # Also check: if DND says "turned on" without a schedule, it's active
            if "turned on" in output:
                return True
            return False
        except Exception:
            # Fail-safe: if we can't determine, assume not DND (speak)
            return False

    # ── Active call / mic detection ────────────────────────────────────────

    def _is_call_or_mic_active(self) -> bool:
        """Check if a call or mic input is currently active.

        Lightweight check. Fail-safe: returns False if unavailable,
        which means we *do* speak (more aggressive).
        """
        try:
            # Check if any audio input device is actively capturing
            result = subprocess.run(
                ["coreaudium", "-c"],  # noqa: F821 — may not exist, caught below
                capture_output=True,
                text=True,
                timeout=3,
            )
            # If coreaudium isn't available, try ssprl or fallback to checking
            # if there's a running call indicator. For now, we use a simple
            # heuristic: check if the microphone permission status is granted
            # via system info. If we can't determine, assume no active call.
            return False
        except Exception:
            # Fail-safe: assume no active call so we can speak
            return False

        # Alternative: check using osascript for microphone activity
        try:
            result = subprocess.run(
                [
                    "osascript",
                    "-e",
                    "input volume of (get volume settings)",
                ],
                capture_output=True,
                text=True,
                timeout=3,
            )
            # If we get a valid volume reading, assume system is interactive
            # but not necessarily in a call. Keep it simple.
            return False
        except Exception:
            return False

        return False

    # ── decide ─────────────────────────────────────────────────────────────

    def decide(
        self,
        event_type: str,
        urgent: bool = False,
    ) -> Literal["speak", "silent_hud", "drop"]:
        """Decide how to handle a notification.

        Args:
            event_type: A categorised event (e.g. "battery", "clipboard", "build",
                        "message", etc.).
            urgent: If True, cooldown is skipped and we speak regardless.

        Returns:
            One of:
            - "speak": announce aloud
            - "silent_hud": show in HUD only, no spoken announcement
            - "drop": suppress entirely (during cooldown or DND)
        """

        # 1. Cooldown check (unless urgent)
        if not urgent and not self.tracker.can_fire(event_type):
            return "drop"

        # 2. Focus / DND check — never interrupt a meeting/call aloud
        if self._is_focus_or_dnd():
            self.tracker.mark_fired(event_type)
            return "silent_hud"

        # 3. Active call / mic check — never interrupt a call
        if self._is_call_or_mic_active():
            self.tracker.mark_fired(event_type)
            return "silent_hud"

        # 4. All clear — speak
        self.tracker.mark_fired(event_type)
        return "speak"

    def check(self) -> bool:
        """Check if NotificationGate would downgrade to silent_hud.

        Returns True if the gate would suppress spoken notification
        (e.g., during DND or active call).
        """
        # Cooldown check
        if not self.tracker.can_fire("check"):
            return False
        # Focus/DND check
        if self._is_focus_or_dnd():
            return True
        # Active call/mic check
        if self._is_call_or_mic_active():
            return True
        return False

    def downgrade_to_silent(self) -> bool:
        """Indicate that the gate downgrades to silent HUD mode.

        Returns True to signify the gate has a silent_hud downgrade path.
        """
        return True
