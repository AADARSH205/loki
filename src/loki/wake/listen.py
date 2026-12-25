from __future__ import annotations

import asyncio
from typing import Optional, Callable

from .detect import detect, listen_with_wake


def start_wake_detector(on_wake: Callable[[], None], *, check_interval: float = 0.5) -> WakeWordDetector:
    """Create and start a :class:`WakeWordDetector` with the given callback."""
    detector = WakeWordDetector(on_wake=on_wake, check_interval=check_interval)
    asyncio.ensure_future(detector.start())
    return detector


def stop_wake_detector(detector: WakeWordDetector) -> None:
    """Stop the wake word detector."""
    asyncio.ensure_future(detector.stop())


# ---------------------------------------------------------------------------
# Convenience: blocking helper for CLI use
# ---------------------------------------------------------------------------

def listen_for_wake(timeout: int = 5) -> Optional[str]:
    """Blocking version: prompt user, check for wake word.

    Returns transcribed text if no wake word, else None.
    """
    user = input("Loki> ").strip()
    if detect(user):
        return None  # wake word detected
    return user if user else None