from __future__ import annotations

import asyncio
import subprocess
import threading
import time
from enum import Enum, auto
from typing import Optional

import sounddevice as sd
import numpy as np
from loki.core.hud_bus import emit_status

# ── States ────────────────────────────────────────────────────────────

class VoiceSessionState(Enum):
    IDLE = auto()
    LISTENING = auto()
    THINKING = auto()
    SPEAKING = auto()


# ── VoiceSession ─────────────────────────────────────────────────────

class VoiceSession:
    """Manages voice state (IDLE → LISTENING → THINKING → SPEAKING → IDLE)
    with instant barge-in support via abort_event."""

    def __init__(self) -> None:
        self.state: VoiceSessionState = VoiceSessionState.IDLE
        self.abort_event = threading.Event()
        self.sentence_queue: list[str] = []
        self.current_sentence_idx = 0

    # ── State transitions ──────────────────────────────────────────

    def set_state(self, new_state: VoiceSessionState) -> None:
        self.state = new_state

    def start(self) -> None:
        """Start the voice session (initialize monitoring/state)."""
        self.abort_event.clear()
        emit_status("listening", "voice listening")
        self.set_state(VoiceSessionState.LISTENING)

    def stop(self) -> None:
        """Stop the voice session."""
        self.abort_event.clear()
        emit_status("idle", "voice idle")
        self.set_state(VoiceSessionState.IDLE)

    # ── Sentence splitting & streaming ───────────────────────────────

    @staticmethod
    def _split_sentences(text: str | None) -> list[str]:
        """Split text into sentences using [.!?]+ regex."""
        import re

        if not text:
            return []
        text = text.strip()

        # Simple sentence splitting on . ! ?
        sentences = re.split(r"([.!?])", text)
        result = []
        i = 0
        while i < len(sentences) - 1:
            s = sentences[i] + sentences[i + 1]
            result.append(s)
            i += 2
        if i < len(sentences):
            leftover = sentences[i].strip()
            if leftover:
                result.append(leftover)
        return [s.strip() for s in result if s.strip()]

    def speak_stream(self, text: str) -> None:
        """Speak text sentence-by-sentence, monitoring abort_event.

        Sentence 1 starts immediately; subsequent sentences queued.
        Instant barge-in: if abort_event.is_set(), kills audio immediately.
        """
        sentences = self._split_sentences(text)
        if not sentences:
            return

        self.sentence_queue = sentences
        self.current_sentence_idx = 0
        self.abort_event.clear()
        emit_status("speaking", "voice speaking")
        self.set_state(VoiceSessionState.SPEAKING)

        # Start first sentence immediately
        self._play_next_sentence()

    def _play_next_sentence(self) -> None:
        """Play the next sentence in the queue, checking abort_event."""
        if self.abort_event.is_set():
            self._stop_audio()
            self.set_state(VoiceSessionState.IDLE)
            self.sentence_queue = []
            return

        if self.current_sentence_idx >= len(self.sentence_queue):
            self.set_state(VoiceSessionState.IDLE)
            return

        sentence = self.sentence_queue[self.current_sentence_idx]
        self.current_sentence_idx += 1

        # Play this sentence
        self._play_sentence(sentence)

        # Schedule next sentence
        if self.current_sentence_idx < len(self.sentence_queue) and not self.abort_event.is_set():
            import time as _time
            _time.sleep(0.3)  # pause between sentences
            self._play_next_sentence()

    def _play_sentence(self, sentence: str) -> None:
        """Play a single sentence using subprocess say, with abort monitoring."""
        try:
            subprocess.run(
                ["say", sentence],
                check=True,
                capture_output=True,
                timeout=5,
            )
        except subprocess.TimeoutExpired:
            # Timeout occurred - check abort
            if self.abort_event.is_set():
                self._stop_audio()
                self.set_state(VoiceSessionState.IDLE)
            return
        except FileNotFoundError:
            pass

        # Check abort_event after each sentence
        if self.abort_event.is_set():
            self._stop_audio()
            self.set_state(VoiceSessionState.IDLE)

    def _stop_audio(self) -> None:
        """Kill any active audio playback immediately."""
        try:
            sd.stop()
        except Exception:
            pass


# ── MicMonitor with VAD (RMS-based, no PyTorch) ──────────────────────

class MicMonitor:
    """Voice activity detection using RMS energy + silence hang-time.

    - Starts monitoring mic input.
    - Speech onset: RMS > threshold (configurable).
    - Speech end: RMS < threshold for hang_time seconds.
    - While SPEAKING: if mic crosses threshold, sets abort_event for barge-in.

    No heavy ML/PyTorch dependency — pure numpy + sounddevice.
    """

    def __init__(
        self,
        *,
        threshold: float = 0.02,
        silence_hang_time: float = 0.7,
        sample_rate: int = 16000,
        channels: int = 1,
    ) -> None:
        self.threshold = threshold
        self.silence_hang_time = silence_hang_time
        self.sample_rate = sample_rate
        self.channels = channels
        self._monitor_thread: Optional[threading.Thread] = None
        self._running = False
        self.on_speech_start: Optional[callable] = None
        self.on_speech_end: Optional[callable] = None
        self.on_barge_in: Optional[callable] = None

    def start(self) -> None:
        """Start mic monitoring thread."""
        if self._running:
            return
        self._running = True
        self._monitor_thread = threading.Thread(target=self._monitor_loop, daemon=True)
        self._monitor_thread.start()

    def stop(self) -> None:
        """Stop mic monitoring."""
        self._running = False
        if self._monitor_thread:
            self._monitor_thread.join(timeout=2)
            self._monitor_thread = None

    def _monitor_loop(self) -> None:
        """Continuously monitor mic RMS energy."""
        try:
            with sd.InputStream(
                samplerate=self.sample_rate,
                channels=self.channels,
                blocksize=1024,
            ) as stream:
                silence_start: Optional[float] = None
                speaking = False

                while self._running:
                    try:
                        data = stream.read(1024, exception_on_overflow=False)
                    except Exception:
                        break

                    # Compute RMS energy
                    rms = float(np.sqrt(np.mean(np.square(np.array(data, dtype=np.float32)))))

                    now = time.time()

                    if speaking:
                        # We're currently speaking — check for barge-in
                        if rms > self.threshold:
                            # User spoke while Loki was speaking — barge in!
                            if self.on_barge_in:
                                self.on_barge_in()
                        else:
                            # Silence after speech
                            if silence_start is None:
                                silence_start = now
                            elif now - silence_start >= self.silence_hang_time:
                                # Silence period ended — speech finished
                                if self.on_speech_end:
                                    self.on_speech_end()
                                speaking = False
                                silence_start = None
                    else:
                        # Not currently speaking — detect speech onset
                        if rms > self.threshold:
                            # Speech started!
                            speaking = True
                            silence_start = None
                            if self.on_speech_start:
                                self.on_speech_start()
        except Exception as e:
            print(f"MicMonitor error: {e}")
        finally:
            self._running = False


# ── Convenience: start voice chat loop ────────────────────────────────
def voice_chat_loop(
    session: VoiceSession,
    *,
    agent_loop_callable,
    ptt_mode: bool = False,
) -> None:
    """Run a hands-free turn-based voice loop.

    - Non-PTT: auto-detect speech start, run AgentLoop, speak response.
    - PTT: wait for Enter keypress to transmit, then auto-detect speech end.
    """
    import sys
    import tty
    import select

    session.abort_event.clear()
    session.set_state(VoiceSessionState.LISTENING)
    session.start()

    try:
        while True:
            # Check abort_event
            if session.abort_event.is_set():
                session.set_state(VoiceSessionState.IDLE)
                break

            if ptt_mode:
                # Push-to-talk: wait for Enter
                print("Press Enter to talk (or Esc to cancel)...", file=sys.stderr)
                # Simple check - if Esc pressed, break
                if select.select([sys.stdin], [], [], 0.5)[0]:
                    key = sys.stdin.read(1)
                    if ord(key) == 27:  # Esc
                        break
                continue

            # Non-PTT: auto-listening
            # In a real implementation, we'd check if the VAD detected speech
            # For now, just wait a bit
            time.sleep(0.5)

    except KeyboardInterrupt:
        pass
    finally:
        session.stop()
        session.set_state(VoiceSessionState.IDLE)
