"""Hands-free wake-to-shutdown conversation stage.

Flow
----
1. Idle stage runs ONLY a local offline wake listener (no cloud audio streaming).
   Logs: ``[wake] armed (local, offline)``
2. On wake detection (or manual ``loki stage`` launch) the stage opens:
   ``emit_stage_mode(True, greeting)`` -> brief greeting matching ``SOUL.md``.
3. Continuous multi-turn VAD loop:
   ``listening`` -> emit user transcript -> run AgentLoop -> emit assistant
   transcript -> ``audio_level`` pulses during TTS (barge-in aware) -> back to
   ``listening``.
4. Shutdown phrases ("shut it down", "power down", "go to sleep", "dismiss",
   "bye loki") -> concise farewell -> ``emit_stage_mode(False)`` -> drop back
   to silent offline wake-word listening.

The module is fully mockable: ``StageSession`` accepts injected
``stt``/``tts``/``agent``/``emitter`` callables and an ``audio_pump`` so it
works headless in CI with no microphone or wake model.
"""

from __future__ import annotations

import logging
import re
import time
from dataclasses import dataclass, field
from typing import Any, Callable, Optional

logger = logging.getLogger("loki.stage")

# ---------------------------------------------------------------------------
# Shutdown phrases
# ---------------------------------------------------------------------------

SHUTDOWN_PHRASES: tuple[str, ...] = (
    "shut it down",
    "shut down",
    "power down",
    "go to sleep",
    "go offline",
    "dismiss",
    "bye loki",
    "see you loki",
    "turn off",
)

# Phrases that merely mention shutdown but are not commands (so a normal
# question like "how do I shut it down?" does not trigger a shutdown).
SHUTDOWN_CONTEXT_CUES: tuple[str, ...] = (
    "how do i",
    "how to",
    "what if",
    "tutorial",
    "instructions",
    "example",
)

_FAREWELL = "Powering down. Until next time."
_GREETING_DEFAULT = "Loki Stage 2.0 online. How may I help?"


def normalize_text(text: str) -> str:
    """Lower-case, collapse whitespace/punctuation for phrase matching."""
    if not text:
        return ""
    cleaned = re.sub(r"[^\w\s]", " ", text.lower())
    return re.sub(r"\s+", " ", cleaned).strip()


def detect_shutdown(text: str) -> bool:
    """Return True if *text* is a voice shutdown command.

    Uses normalised substring matching on :data:`SHUTDOWN_PHRASES`. Context
    cues that clearly indicate a non-command (e.g. "how do I shut it down?")
    are excluded.
    """
    norm = normalize_text(text)
    if not norm:
        return False
    # If the user is asking *how* to shut down, that is not a command.
    if any(cue in norm for cue in SHUTDOWN_CONTEXT_CUES):
        return False
    return any(phrase in norm for phrase in SHUTDOWN_PHRASES)


def is_wake_word(text: str) -> bool:
    """True when the transcript contains the wake word "loki" (case-insensitive)."""
    norm = normalize_text(text)
    return bool(norm) and "loki" in norm.split()


# ---------------------------------------------------------------------------
# Session
# ---------------------------------------------------------------------------


@dataclass
class StageSession:
    """Mockable hands-free stage session.

    Parameters
    ----------
    greeting:
        Spoken greeting emitted when the stage opens.
    farewell:
        Spoken farewell emitted on shutdown.
    stt:
        Callable ``() -> Optional[str]`` returning the next transcript
        (``None`` when silence/timeout). Defaults to :func:`_default_stt`.
    tts:
        Callable ``(text: str) -> None`` that speaks text. Defaults to
        :func:`_default_tts`.
    agent:
        Callable ``(task: str) -> str`` returning the assistant answer.
        Defaults to an :class:`loki.core.loop.AgentLoop` run.
    emit:
        Callable ``(kind: str, **kwargs) -> bool`` for HUD events. Defaults to
        :func:`_default_emit`.
    audio_pump:
        Callable ``(seconds: float) -> None`` that emits ``audio_level``
        pulses while TTS runs. Defaults to :func:`_default_audio_pump`.
    max_turns:
        Safety cap on turns before auto-shutdown.
    on_state:
        Optional callback invoked with the current stage state
        (``listening``/``thinking``/``speaking``).
    """

    greeting: str = _GREETING_DEFAULT
    farewell: str = _FAREWELL
    stt: Optional[Callable[[], Optional[str]]] = None
    tts: Optional[Callable[[str], None]] = None
    agent: Optional[Callable[[str], str]] = None
    emit: Optional[Callable[..., bool]] = None
    audio_pump: Optional[Callable[[float], None]] = None
    max_turns: int = 200
    on_state: Optional[Callable[[str], None]] = None
    max_stage_seconds: float = 0.0  # 0 = unlimited

    # Runtime state
    turns: int = 0
    stage_open: bool = False
    shutdown_requested: bool = False
    events: list[dict[str, Any]] = field(default_factory=list, repr=False)

    def __post_init__(self) -> None:
        if self.stt is None:
            self.stt = _default_stt
        if self.tts is None:
            self.tts = _default_tts
        if self.agent is None:
            self.agent = _default_agent
        if self.emit is None:
            self.emit = _default_emit
        if self.audio_pump is None:
            self.audio_pump = _default_audio_pump

    # -- Public API ------------------------------------------------------ #

    def open(self) -> None:
        """Open the stage and speak the greeting."""
        self.stage_open = True
        self._emit("stage", active=True, greeting=self.greeting)
        self._speak(self.greeting)
        self._state("listening")

    def close(self) -> None:
        """Close the stage and emit the shutdown event."""
        self.stage_open = False
        self.shutdown_requested = True
        self._emit("stage", active=False)
        self._speak(self.farewell)

    def run(self) -> str:
        """Run the multi-turn loop until shutdown / max turns / idle.

        Returns one of: ``"shutdown"``, ``"max_turns"``, ``"idle"``.
        """
        self.open()
        start = time.time()
        while self.turns < self.max_turns:
            if self.shutdown_requested:
                return "shutdown"
            if self.max_stage_seconds and (time.time() - start) >= self.max_stage_seconds:
                logger.info("Stage time cap reached — closing.")
                self.close()
                return "max_turns"

            self._state("listening")
            try:
                text = self.stt()
            except Exception as e:  # mic/headless unavailable
                logger.warning("STT unavailable or failed: %s", e)
                # In headless/CI, a clean exit rather than a crash.
                return "idle"

            if not text:
                # Silence / timeout — keep listening (headless returns idle).
                if self.stt is _default_stt:
                    return "idle"
                continue

            self.turns += 1

            # Shutdown check BEFORE processing the turn.
            if detect_shutdown(text):
                self._state("speaking")
                self.close()
                return "shutdown"

            # Echo user transcript to the HUD.
            self._emit("transcript", role="user", text=text)
            self._state("thinking")

            try:
                answer = self.agent(text) or ""
            except Exception as e:  # agent failure must not crash the stage
                logger.error("Agent failed: %s", e)
                answer = "Sorry, I hit a snag. Try again?"

            if self.shutdown_requested:
                return "shutdown"

            # Emit assistant transcript and speak with audio pulses.
            self._emit("transcript", role="assistant", text=answer)
            self._state("speaking")
            self._speak_with_audio(answer)
            self._state("listening")

        self.close()
        return "max_turns"

    # -- Internals -------------------------------------------------------- #

    def _emit(self, kind: str, **kwargs: Any) -> bool:
        if self.emit is None:
            return False
        try:
            result = self.emit(kind, **kwargs)
        except Exception as e:
            logger.debug("emit(%s) failed: %s", kind, e)
            return False
        if isinstance(result, bool):
            self.events.append({"kind": kind, "kwargs": dict(kwargs), "ok": result})
        else:
            self.events.append({"kind": kind, "kwargs": dict(kwargs), "ok": True})
        return bool(result)

    def _is_headless_stt(self) -> bool:
        """Heuristic: default STT returns None immediately (no mic/model)."""
        return self.stt is _default_stt

    def _speak(self, text: str) -> None:
        try:
            self.tts(text or "")
        except Exception as e:  # TTS missing (headless) — degrade gracefully
            logger.debug("TTS unavailable: %s", e)

    def _speak_with_audio(self, text: str) -> None:
        """Speak while emitting audio_level pulses for the orb."""
        duration = max(0.3, 0.35 * max(1, len(text) / 14.0))
        try:
            self.audio_pump(duration)
        except Exception:
            pass
        self._speak(text)

    def _state(self, state: str) -> None:
        if self.on_state is not None:
            try:
                self.on_state(state)
            except Exception:
                pass


# ---------------------------------------------------------------------------
# Default implementations (real hardware / graceful degradation)
# ---------------------------------------------------------------------------


def _default_emit(kind: str, **kwargs: Any) -> bool:
    """Emit a HUD event through the Cinematic Stage helpers."""
    from ..core.hud_bus import (
        emit_audio_level,
        emit_stage_mode,
        emit_transcript,
    )

    if kind == "stage":
        return emit_stage_mode(bool(kwargs.get("active", False)), kwargs.get("greeting", ""))
    if kind == "transcript":
        return emit_transcript(kwargs.get("role", "user"), kwargs.get("text", ""))
    if kind == "audio_level":
        return emit_audio_level(float(kwargs.get("level", 0.0)), bool(kwargs.get("speaking", True)))
    return False


def _default_stt() -> Optional[str]:
    """Default STT: returns None when no mic/wake model is available.

    Never raises — headless/CI must not crash the stage.
    """
    try:
        import numpy as np  # noqa: F401
        import sounddevice as sd  # noqa: F401
    except Exception:
        logger.info("No microphone backend available — stage listening returns idle.")
        return None
    try:
        # If a microphone exists, fall through to the real voice listener.
        from ..voice.stt import listen as _listen

        text = _listen(timeout=3.0)
        return text
    except Exception as e:
        logger.info("STT unavailable (%s) — stage listening returns idle.", e)
        return None


def _default_tts(text: str) -> None:
    """Default TTS: use the project's ``say`` helper, degrade if absent."""
    try:
        from ..voice import say as _say

        _say(text)
    except Exception as e:
        logger.debug("TTS unavailable: %s", e)


def _default_agent(task: str) -> str:
    """Default agent: run the real AgentLoop (mock-safe when no LLM keys)."""
    from ..core.loop import AgentLoop

    try:
        result = AgentLoop(task=task).run()
        if isinstance(result, dict):
            return str(result.get("result") or result.get("answer") or "")
        return str(result)
    except Exception as e:
        logger.warning("AgentLoop failed: %s", e)
        return f"Sorry, I couldn't process that ({e})."


def _default_audio_pump(seconds: float) -> None:
    """Emit ``audio_level`` pulses for *seconds* (simulating RMS)."""
    level = 0.35
    interval = 0.12
    steps = max(1, int(seconds / interval))
    for _i in range(steps):
        try:
            from ..core.hud_bus import emit_audio_level

            emit_audio_level(level, speaking=True)
        except Exception:
            pass
        time.sleep(interval)
    try:
        from ..core.hud_bus import emit_audio_level

        emit_audio_level(0.0, speaking=False)
    except Exception:
        pass


# ---------------------------------------------------------------------------
# Offline wake listener (zero cloud audio streaming)
# ---------------------------------------------------------------------------


class OfflineWakeListener:
    """Local-only wake-word listener.

    Runs a pure-in-process loop that checks transcripts from a local (or
    mocked) source for the wake word. It never streams audio to the cloud.
    """

    def __init__(
        self,
        *,
        on_wake: Optional[Callable[[], None]] = None,
        poll: Optional[Callable[[], Optional[str]]] = None,
        wake_interval: float = 0.5,
    ) -> None:
        self._on_wake = on_wake
        self._poll = poll or _default_stt
        self._wake_interval = wake_interval
        self._running = False
        self._thread: Optional[Any] = None

    def start(self) -> None:
        self._running = True
        logger.info("[wake] armed (local, offline)")
        import threading

        self._thread = threading.Thread(target=self._loop, daemon=True)
        self._thread.start()

    def _loop(self) -> None:
        while self._running:
            try:
                text = self._poll()
            except Exception as e:
                logger.debug("wake poll error: %s", e)
                text = None
            if text and is_wake_word(text) and self._on_wake:
                logger.info("[wake] detected — opening stage")
                self._on_wake()
                # Do not exit: keep armed for the next wake.
            time.sleep(self._wake_interval)

    def stop(self) -> None:
        self._running = False
        if self._thread is not None:
            self._thread.join(timeout=2.0)
            self._thread = None


# ---------------------------------------------------------------------------
# CLI helpers
# ---------------------------------------------------------------------------


def run_stage(max_turns: int = 200, headless: bool = False) -> int:
    """Run the hands-free stage loop in the foreground (CLI).

    Returns an exit code (0 on clean shutdown/idle).
    """
    session = StageSession(max_turns=max_turns)
    if headless:
        # Deterministic mode for demos/CI: no mic, respond to piped input.
        import sys as _sys

        def _stt_pipe() -> Optional[str]:
            line = _sys.stdin.readline()
            return line.strip() or None

        session.stt = _stt_pipe

    result = session.run()
    print(f"[stage] {result}")
    return 0 if result in ("shutdown", "idle") else 1


__all__ = [
    "SHUTDOWN_PHRASES",
    "StageSession",
    "OfflineWakeListener",
    "detect_shutdown",
    "is_wake_word",
    "normalize_text",
    "run_stage",
]

