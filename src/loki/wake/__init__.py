from __future__ import annotations

from .detect import WakeWordDetector

# Import from parent stage package (sibling to wake)
from ..stage import (
    SHUTDOWN_PHRASES,
    OfflineWakeListener,
    StageSession,
    detect_shutdown,
    is_wake_word,
    run_stage,
)

__all__ = [
    "detect",
    "WakeWordDetector",
    "StageSession",
    "OfflineWakeListener",
    "detect_shutdown",
    "is_wake_word",
    "SHUTDOWN_PHRASES",
    "run_stage",
]