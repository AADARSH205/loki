from __future__ import annotations

import logging
from typing import Callable

logger = logging.getLogger("loki.wake")


def detect(text: str) -> bool:
    """Check if *text* contains the wake word "loki" (case-insensitive)."""
    return "loki" in text.lower().strip()


class WakeWordDetector:
    """Detects the "Loki" wake word from audio input.

    Provides a synchronous one-shot check for CLI/demo purposes.
    In production this would use MLX Whisper or a dedicated
    wake-word engine (e.g. Porcupine, Snowboy) running asynchronously.
    """

    def __init__(self, on_wake: Callable[[], None] | None = None, check_interval: float = 0.5) -> None:
        self._on_wake = on_wake
        self._check_interval = check_interval
        self._running = False

    def check(self, text: str) -> bool:
        """Check if *text* contains the wake word, and trigger callback if so."""
        if detect(text) and self._on_wake:
            self._on_wake()
            return True
        return False

    def start(self) -> None:
        """Begin listening for the wake word (synchronous one-shot for CLI)."""
        self._running = True
        logger.info("Wake word detector started (CLI one-shot mode)")

    def stop(self) -> None:
        """Stop listening for the wake word."""
        self._running = False
        logger.info("Wake word detector stopped")