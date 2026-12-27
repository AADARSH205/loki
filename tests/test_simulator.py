"""Tests for the Loki Mission Simulator."""

import os
import json
import shutil
import pytest
from pathlib import Path
from unittest.mock import patch, MagicMock
from loki.sim.simulator import MissionSimulator, is_denylisted

@pytest.fixture
def simulator():
    sim = MissionSimulator(mode="demo", max_apps=5)
    sim._setup_sandbox()
    yield sim
    sim._cleanup_sandbox()

def test_denylist_protection():
    """Verify that sensitive apps are never allowed to be launched/quit."""
    assert is_denylisted("Finder") is True
    assert is_denylisted("Terminal") is True
    assert is_denylisted("Disk Utility") is True
    assert is_denylisted("Xcode") is True
    assert is_denylisted("MyInstaller") is True
    assert is_denylisted("Calculator") is False
    assert is_denylisted("Notes") is False

def test_simulator_sandbox_isolation(simulator):
    """Verify sandbox creation and cleanup."""
    assert simulator.sandbox_dir.exists()
    test_file = simulator.sandbox_dir / "isolation_test.txt"
    test_file.write_text("secure")
    assert test_file.exists()
    
    # Simulate run cleanup
    simulator._cleanup_sandbox()
    assert not simulator.sandbox_dir.exists()

@patch("subprocess.run")
def test_full_mission_count_1200(mock_run, simulator):
    """Verify that --mode full runs exactly 1,200 missions (mocked)."""
    import asyncio
    from unittest.mock import MagicMock
    
    # Mock successful runs
    mock_run.return_value = MagicMock(returncode=0, stdout='{"ok":true, "elements":[]}')
    
    simulator.mode = "full"
    
    # Mock the expensive category simulations to run instantly
    def mock_simulate_category(cat_idx, cat_name, count, live_apps):
        return count, 0  # All pass
    
    with patch.object(MissionSimulator, 'run_live_app_mission', return_value={"launched": True, "ax_elements": 10, "ms": 50, "error": None}):
        with patch.object(MissionSimulator, 'simulate_category', side_effect=mock_simulate_category):
            with patch("loki.sim.simulator.emit_status", return_value=True):
                results = simulator.run()
                
                # Categories check
                assert len(results["categories"]) == 12
                assert results["total_passed"] + results["total_failed"] == 1200
                for cat, data in results["categories"].items():
                    assert data["passed"] + data["failed"] == 100

def test_report_generation(simulator):
    """Verify latest.json and latest.md are generated."""
    simulator.results["total_passed"] = 100
    simulator.results["total_failed"] = 0
    simulator.results["categories"]["test"] = {"passed": 100, "failed": 0, "status": "PASS"}
    simulator.app_audit_records.append({"app": "Test", "launched": True, "ax_elements": 5, "frontmost_title": "Test", "ms": 10, "error": None})
    
    with patch("loki.sim.simulator.emit_reply", return_value=True):
        simulator._write_reports()
        
    json_report = simulator.reports_dir / "latest.json"
    md_report = simulator.reports_dir / "latest.md"
    
    assert json_report.exists()
    assert md_report.exists()
    
    data = json.loads(json_report.read_text())
    assert data["total_passed"] == 100
    assert "# Loki Mission Simulation Report" in md_report.read_text()

@patch("subprocess.run")
def test_pre_open_app_protection(mock_run, simulator):
    """Verify that pre-opened apps are not quit by the simulator."""
    simulator.pre_opened_apps = ["Safari"]
    
    with patch("loki.sim.simulator.emit_status", return_value=True):
        # run_live_app_mission should not call quit for Safari
        record = simulator.run_live_app_mission("Safari")
        
        # Check if osascript ... quit was called
        quit_calls = [call for call in mock_run.call_args_list if "quit" in str(call)]
        assert len(quit_calls) == 0
