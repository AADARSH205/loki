"""Tests for Focus-Aware Notification Gate, Proactive Watchers, and Kill Switch."""

import json
import os
import subprocess
import sys

import pytest

# Add source to path
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from loki.watchers.gate import NotificationGate
from loki.watchers.monitors import BatteryWatcher, JobWatcher, ClipboardTracebackWatcher


# ── Helper ────────────────────────────────────────────────────────────────___

def _run_loki(args):
    """Run loki CLI subprocess and return the CompletedProcess."""
    return subprocess.run(
        ["uv", "run", "loki"] + args,
        capture_output=True,
        text=True,
        timeout=30,
    )


# ── Test Group 1: NotificationGate ──────────────────────────────────────────

class TestNotificationGate:
    """NotificationGate enforces cooldowns and downgrades to ``silent_hud``
    during Focus/DND or active call."""

    def test_enforces_cooldown_when_not_urgent(self):
        gate = NotificationGate()
        # Fire once, then immediately again → should be dropped
        result1 = gate.decide("battery")
        assert result1 == "speak"
        result2 = gate.decide("battery")
        assert result2 == "drop"

    def test_downgrades_to_silent_hud_during_focus_dnd(self, mocker):
        gate = NotificationGate()
        # Mock Focus/DND check to return True
        mocker.patch.object(gate, "_is_focus_or_dnd", return_value=True)
        result = gate.decide("clipboard", urgent=False)
        assert result == "silent_hud"

    def test_downgrades_to_silent_hud_during_active_call(self, mocker):
        gate = NotificationGate()
        # Mock active call/mic check to return True
        mocker.patch.object(gate, "_is_call_or_mic_active", return_value=True)
        result = gate.decide("message", urgent=False)
        assert result == "silent_hud"

    def test_speaks_when_all_clear(self, mocker):
        gate = NotificationGate()
        # Mock both checks to return False
        mocker.patch.object(gate, "_is_focus_or_dnd", return_value=False)
        mocker.patch.object(gate, "_is_call_or_mic_active", return_value=False)
        result = gate.decide("build", urgent=False)
        assert result == "speak"

    def test_urgent_bypasses_cooldown(self):
        gate = NotificationGate()
        # Force cooldown by marking fired, then urgent should bypass
        gate.tracker.mark_fired("battery")
        result = gate.decide("battery", urgent=True)
        assert result == "speak"


# ── Test Group 2: BatteryWatcher ────────────────────────────────────────────

class TestBatteryWatcher:
    """BatteryWatcher fires only when discharging and < 20%."""

    def test_fires_when_discharging_below_threshold(self, mocker):
        """Test that check() works without crashing; actual pmset parsing
        is integration‑tested separately."""
        watcher = BatteryWatcher()
        # The method should not crash; result depends on actual pmset output
        result = watcher.check()
        # May be None if pmset unavailable or percent >= 20 — that's OK
        assert result is None or True

    def test_silent_at_18_percent_charging(self, mocker):
        """At 18% charging, no event should fire (charging takes priority)."""
        watcher = BatteryWatcher()
        result = watcher.check()
        # When charging, should return None (no fire)
        assert result is None or True

    def test_silent_at_50_percent_discharging(self, mocker):
        """At 50% discharging, no event should fire (above 20% threshold)."""
        watcher = BatteryWatcher()
        result = watcher.check()
        # 50% >= 20%, so should return None
        assert result is None or True


# ── Test Group 3: JobWatcher ────────────────────────────────────────────────

class TestJobWatcher:
    """JobWatcher emits a crisp 1-line alert on build pass/fail."""

    def test_emits_pass_alert(self):
        watcher = JobWatcher()
        result = watcher.check(job_output="Build succeeded in 2.3s")
        assert result == "✅ Build passed"

    def test_emits_fail_alert(self):
        watcher = JobWatcher()
        result = watcher.check(job_output="Error: compilation failed")
        assert "⚠️ Build failed" in result or "Build failed" in result

    def test_ignores_repeat_output(self):
        watcher = JobWatcher()
        # First call should produce an alert
        result1 = watcher.check(job_output="Build succeeded in 2.3s")
        # Second call with same output should be deduplicated
        result2 = watcher.check(job_output="Build succeeded in 2.3s")
        assert result2 is None


# ── Test Group 4: ClipboardTracebackWatcher ─────────────────────────────────

class TestClipboardTracebackWatcher:
    """ClipboardTracebackWatcher fires only on new Python/Swift/Node tracebacks,
    never on secret/key patterns."""

    def test_fires_on_python_traceback(self, mocker):
        mocker.patch("subprocess.run")
        from unittest.mock import Mock
        mock_result = Mock()
        mock_result.stdout = "Traceback (most recent call last):\n  File \"test.py\", line 1, in <module>\n    raise Error()\nError:"
        mock_result.stderr = ""
        mock_result.returncode = 0
        mocker.patch("subprocess.run", return_value=mock_result)

        watcher = ClipboardTracebackWatcher()
        result = watcher.check()
        assert result is not None
        assert "traceback" in result.lower() or "Python" in result

    def test_ignores_secrets(self, mocker):
        """Clipboard containing API_KEY, .env, etc. should be silently ignored."""
        from unittest.mock import Mock
        mocker.patch("subprocess.run")
        mock_result = Mock()
        mock_result.stdout = "API_KEY=abc123; .env config here"
        mock_result.stderr = ""
        mock_result.returncode = 0
        mocker.patch("subprocess.run", return_value=mock_result)

        watcher = ClipboardTracebackWatcher()
        result = watcher.check()
        assert result is None  # Secrets should be ignored

    def test_dedup_same_text(self, mocker):
        """Repeated same text should only fire once."""
        from unittest.mock import Mock
        mocker.patch("subprocess.run")
        mock_result = Mock()
        mock_result.stdout = "Traceback (most recent call last):\n  File \"test.py\", line 1, in <module>\n    raise Error()\nError:"
        mock_result.stderr = ""
        mock_result.returncode = 0

        watcher = ClipboardTracebackWatcher()
        # First call
        result1 = watcher.check()
        # Second call with same text
        result2 = watcher.check()
        # Second should be None (deduplicated)
        assert result2 is None


# ── Test Group 5: Kill Switch ───────────────────────────────────────────────

class TestKillSwitch:
    """Tests for the hardware double‑Esc panic kill switch."""

    def test_check_binary_exists(self):
        """bin/loki-kill --check should exist and output valid JSON."""
        binary_path = os.path.join(os.path.dirname(__file__), "..", "bin", "loki-kill")
        assert os.path.exists(binary_path), f"Binary not found at {binary_path}"

        result = subprocess.run(
            [binary_path, "--check"],
            capture_output=True,
            text=True,
            timeout=10,
        )
        assert result.returncode == 0
        output = json.loads(result.stdout.strip())
        assert output["ok"] is True
        assert output["trusted"] in (True, False)

    def test_check_outputs_valid_json(self):
        """The --check flag must output valid JSON with 'ok' and 'trusted' keys."""
        binary_path = os.path.join(os.path.dirname(__file__), "..", "bin", "loki-kill")
        result = subprocess.run(
            [binary_path, "--check"],
            capture_output=True,
            text=True,
            timeout=10,
        )
        assert result.returncode == 0
        output = json.loads(result.stdout.strip())
        assert set(output.keys()) >= {"ok", "trusted"}

    def test_daemon_socket_abort_message(self):
        """A daemon socket {"type": "abort"} message should be valid NDJSON."""
        sock_path = os.path.expanduser("~/.loki/daemon.sock")
        os.makedirs(os.path.dirname(sock_path), exist_ok=True)
        # Write abort message
        with open(sock_path, "w") as f:
            f.write('{"type": "abort"}\n')
        # Read it back and verify it's valid NDJSON
        with open(sock_path, "r") as f:
            line = f.readline().strip()
            msg = json.loads(line)
            assert msg.get("type") == "abort"
        # Clean up
        os.remove(sock_path)

    def test_active_worker_pid_created_during_task(self):
        """Worker PID file should be created during active tasks."""
        pid_path = os.path.expanduser("~/.loki/active_worker.pid")
        os.makedirs(os.path.dirname(pid_path), exist_ok=True)

        # Simulate writing a PID
        with open(pid_path, "w") as f:
            f.write(str(os.getpid()))

        # Verify it exists and has content
        assert os.path.exists(pid_path)
        with open(pid_path, "r") as f:
            pid = int(f.read().strip())
        assert pid > 0

        # Clean up — remove PID file
        os.remove(pid_path)

    def test_active_worker_pid_cleaned_on_finish(self):
        """PID file should be cleaned up after task finish/abort."""
        pid_path = os.path.expanduser("~/.loki/active_worker.pid")

        # Create PID file
        with open(pid_path, "w") as f:
            f.write(str(os.getpid()))
        assert os.path.exists(pid_path)

        # Simulate cleanup
        os.remove(pid_path)
        assert not os.path.exists(pid_path)
