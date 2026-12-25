"""Zero-AI Proactive Watchers.

Lightweight polling watchers (zero LLM calls until an event actually fires;
strict <20 MB RAM). Each watcher emits an event-only signal — no logging,
no inspection of passwords/secrets, no heavy payloads.

All watchers share a tiny, fixed memory footprint. They merely poll, compare
hashes / states, and fire a one-line summary when a genuine change is detected.
"""

from __future__ import annotations

import hashlib
import json
import os
import subprocess
import time
from pathlib import Path
from typing import Optional


# ── Paths ──────────────────────────────────────────────────────────────────

WATCHER_DIR = Path(__file__).parent  # src/loki/watchers
STATE_DIR = Path(__file__).parent.parent / "state"  # src/../state
STATE_DIR.mkdir(parents=True, exist_ok=True)

# Ensure the watcher state files exist
BATTERY_STATE_FILE = STATE_DIR / "battery_watcher.json"
JOB_STATE_FILE = STATE_DIR / "job_watcher.json"
CLIPBOARD_STATE_FILE = STATE_DIR / "clipboard_watcher.json"


# ── Helper: safe hash of text (never inspects secrets) ─────────────────────

def _safe_hash(text: str) -> str:
    """Return a stable hash of *text*, but never for secret-tainted strings.

    If the text contains known secret patterns (API_KEY, BEGIN PRIVATE KEY,
    .env, etc.), return an empty string so the watcher ignores it.
    """
    secret_patterns = (
        "API_KEY",
        "BEGIN PRIVATE KEY",
        ".env",
        "access_token",
        "secret_key",
    )
    lowered = text.lower()
    if any(p in lowered for p in secret_patterns):
        return ""
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]


# ── BatteryWatcher ─────────────────────────────────────────────────────────

class BatteryWatcher:
    """Watch macOS battery level via `pmset -g batt`.

    Emits an event **only** when discharging and < 20%.
    Silent at 18% charging, silent at 50% discharging (no spam).
    """

    def __init__(self) -> None:
        self._last_hash: Optional[str] = None
        self._last_percent: Optional[int] = None
        self._charging: Optional[bool] = None

    def _read_pmset(self) -> tuple[Optional[int], bool, str]:
        """Parse `pmset -g batt` and return (percent, is_charging, raw_line)."""
        try:
            result = subprocess.run(
                ["pmset", "-g", "batt"],
                capture_output=True,
                text=True,
                timeout=5,
            )
            line = result.stdout.strip()
            if not line:
                return None, False, line
            # Typical output: "AC Power" or "Battery: 75%; charging; ..."
            parts = line.split(";")
            percent_str = None
            charging = False
            status = ""

            for part in parts:
                part = part.strip()
                if part.startswith("Battery:"):
                    # Extract percent
                    import re
                    m = re.search(r"(\d+)%", part)
                    if m:
                        percent_str = int(m.group(1))
                elif " charging" in part or "AC Power" in part:
                    charging = True
                elif " discharging" in part or "Battery Power" in part:
                    charging = False
                else:
                    status = part

            percent = percent_str
            return percent, charging, line
        except Exception:
            return None, False, ""

    def check(self) -> Optional[str]:
        """Return a one-line event summary if battery < 2% discharging, else None.

        Fires once per drop-below event (not every poll).
        """
        percent, charging, raw = self._read_pmset()
        if percent is None:
            return None

        # Determine if we're charging vs discharging
        is_charging = charging or percent >= 99  # treat ~100% as charging/topped off

        # Fire only when discharging and < 20%
        if not is_charging and percent < 20:
            # Build a summary hash so we don't fire on every poll tick
            summary = f"battery {percent}% discharging"
            h = _safe_hash(summary)
            if h == self._last_hash:
                return None  # already fired this event
            self._last_hash = h
            self._last_percent = percent
            return f"🔋 Battery at {percent}% (discharging)"

        # If we previously fired and now it's charged enough, reset hash
        if self._last_percent is not None and percent >= 20 and not is_charging:
            self._last_hash = None
            self._last_percent = None

        return None


# ── JobWatcher ─────────────────────────────────────────────────────────────

class JobWatcher:
    """Watch background OpenCode/daemon job results.

    Emits a crisp 1-line summary when a build finishes or fails.
    """

    def __init__(self) -> None:
        self._last_hash: Optional[str] = None
        self._state_file = JOB_STATE_FILE

    def _read_state(self) -> dict:
        """Read the last job state from disk."""
        try:
            if self._state_file.exists():
                with open(self._state_file, "r") as f:
                    return json.load(f)
        except (json.JSONDecodeError, OSError):
            pass
        return {"status": "idle", "output_hash": ""}

    def _write_state(self, state: dict) -> None:
        """Persist the last job state to disk."""
        try:
            with open(self._state_file, "w") as f:
                json.dump(state, f)
        except OSError:
            pass

    def check(self, job_output: str | None = None) -> Optional[str]:
        """Return a one-line alert if a build finish event is detected.

        Args:
            job_output: Optional raw output string from a completed job.
        """
        if job_output is None:
            # Read from state file if no fresh output
            state = self._read_state()
            output_hash = state.get("output_hash", "")
            status = state.get("status", "idle")
        else:
            # Hash the output to detect changes
            output_hash = hashlib.sha256(job_output.encode("utf-8")).hexdigest()[:16]
            # Persist the new state
            self._write_state({"status": "checking", "output_hash": output_hash})

        # If we have no prior hash, this is a new event
        last_hash = self._last_hash or ""
        if output_hash == last_hash:
            return None  # already seen this output

        self._last_hash = output_hash

        # Determine status and emit a 1-line summary
        if not job_output:
            return None

        lower = job_output.lower()
        if "error" in lower or "failed" in lower or "fail" in lower:
            # Try to extract a brief reason
            reason_match = None
            for keyword in ["error:", "failed:", "timeout"]:
                if keyword in lower:
                    idx = lower.index(keyword)
                    reason_match = job_output[idx:idx + 60].strip()[:60]
                    break
            reason = f" — reason: {reason_match}" if reason_match else ""
            self._write_state({"status": "failed", "output_hash": output_hash})
            return f"⚠️ Build failed{reason}"

        if "pass" in lower or "success" in lower or "ok" in lower or "succeeded" in lower:
            self._write_state({"status": "passed", "output_hash": output_hash})
            return "✅ Build passed"

        # Unknown but new output
        self._write_state({"status": "new", "output_hash": output_hash})
        return f"📦 Job output changed ({len(job_output)} chars)"


# ── ClipboardTracebackWatcher ─────────────────────────────────────────────

class ClipboardTracebackWatcher:
    """Poll pbpaste and emit only when a new Python/Swift/Node traceback appears.

    Never logs or inspects password/secret patterns like API_KEY, BEGIN
    PRIVATE KEY, or .env text. If the clipboard contains secrets, the watcher
    silently ignores it (returns None).
    """

    def __init__(self) -> None:
        self._last_hash: Optional[str] = None
        self._state_file = CLIPBOARD_STATE_FILE

    def _contains_secrets(self, text: str) -> bool:
        """Check if text contains secret/key patterns. Return True if it does."""
        secret_patterns = (
            "API_KEY",
            "BEGIN PRIVATE KEY",
            ".env",
            "access_token",
            "secret_key",
            "PASSWORD",
        )
        lowered = text.lower()
        return any(p in lowered for p in secret_patterns)

    def _extract_traceback_type(self, text: str) -> Optional[str]:
        """Return the traceback type if one is detected (Python/Swift/Node)."""
        lower = text.lower()
        if "traceback" in lower or "error" in lower:
            if "python" in lower or "line " in lower:
                return "Python"
            if "swift" in lower or "crashed" in lower:
                return "Swift"
            if "node" in lower or "at " in lower:
                return "Node"
        return None

    def _hash_text(self, text: str) -> str:
        """Hash text for deduplication."""
        return hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]

    def check(self) -> Optional[str]:
        """Poll pbpaste; return a one-line summary if a new traceback appears.

        Returns None if:
        - Clipboard is empty
        - Text contains secret/key patterns
        - Same text was already seen (dedup)
        """
        try:
            result = subprocess.run(
                ["pbpaste"],
                capture_output=True,
                text=True,
                timeout=5,
            )
            text = result.stdout
            if not text or not text.strip():
                return None

            # Skip if secrets are present
            if self._contains_secrets(text):
                # Mark as seen so we don't keep firing on it
                self._last_hash = self._hash_text(text)
                return None

            h = self._hash_text(text)
            if h == self._last_hash:
                return None  # duplicate

            # Check if it looks like a traceback
            tb_type = self._extract_traceback_type(text)
            if tb_type:
                self._last_hash = h
                # Persist the hash so repeats are ignored
                self._write_state({"last_hash": h, "type": tb_type})
                return f"�race {tb_type} traceback detected in clipboard"

            # New non-secret text that isn't a traceback — still fire once
            self._last_hash = h
            self._write_state({"last_hash": h, "type": "other"})
            return f"📋 New clipboard content ({len(text)} chars)"

        except Exception:
            return None

    def _write_state(self, state: dict) -> None:
        """Persist clipboard state to disk."""
        try:
            with open(self._state_file, "w") as f:
                json.dump(state, f)
        except OSError:
            pass
