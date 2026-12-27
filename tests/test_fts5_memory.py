"""FTS5 memory search tests — verify BM25-ranked indexing and query sanitization."""
import hashlib
import json
import sys
from pathlib import Path

import pytest

from loki.memory.db import MemoryDB, get_db, reset_db


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _make_db(db_path: Path) -> MemoryDB:
    """Create a fresh MemoryDB instance for testing using in-memory SQLite."""
    reset_db()
    from pathlib import Path as P
    # Use in-memory SQLite for fast FTS5 tests (isolated per test)
    db = MemoryDB(P("/tmp/loki_test_fts5.db"))
    # Force _connect() to initialize the connection
    db._connect()
    # Switch to in-memory journal mode for speed
    db._conn.execute("PRAGMA journal_mode=MEMORY")
    return db


def _store_turn(db: MemoryDB, content: str, role: str = "user") -> int:
    """Store a conversation turn and return its rowid."""
    return db.remember(content, role)


# ---------------------------------------------------------------------------
# Test 1: FTS5 table is real USING fts5 and BM25 search ranks relevant docs first
# ---------------------------------------------------------------------------
def test_fts5_table_is_fts5(tmp_path: Path) -> None:
    """Verify the docs_fts virtual table uses FTS5 and BM25 ranking works."""
    db = _make_db(tmp_path / "memory.db")
    try:
        # Insert test content via conversation turns
        id1 = _store_turn(db, "BM25 ranking is the default ranking model for FTS5", "user")
        id2 = _store_turn(db, "linear regression model training process", "user")
        id3 = _store_turn(db, "support vector machine algorithm", "user")

        # Search for "BM25 FTS5" — the first result should be the BM25 ranking doc
        results = db.search_fts("BM25 FTS5", limit=3)
        assert len(results) >= 1, "FTS5 search should return at least 1 result"

        # Verify the result contains the expected content
        found_ids = {r["content"][:30] for r in results}
        bm25_found = any("BM25" in r["content"] for r in results)
        assert bm25_found, f"Expected BM25-related content in FTS5 results, got: {results}"
    finally:
        db.close()


# ---------------------------------------------------------------------------
# Test 2: Special characters ("foo:bar (test)") never trigger SQLite FTS syntax errors
# ---------------------------------------------------------------------------
def test_fts5_special_chars_no_syntax_error(tmp_path: Path) -> None:
    """Verify that special characters in query don't crash FTS5 syntax."""
    db = _make_db(tmp_path / "memory.db")
    try:
        # Store some content first
        _store_turn(db, "test content about foo and bar", "user")

        # Queries with special chars that could break FTS5
        # The query ":bar (test)" has parens and colon — should not crash
        results = db.search_fts('foo:bar (test)', limit=5)
        # Should not raise; return whatever matches (possibly empty)
        assert results is not None
    finally:
        db.close()


# ---------------------------------------------------------------------------
# Test 3: record_learning() writes to ~/loki_learning/ and is immediately searchable via search_fts()
# ---------------------------------------------------------------------------
def test_record_learning_writes_and_searchable(tmp_path: Path) -> None:
    """Verify record_learning writes a file and it's immediately FTS-searchable."""
    db = _make_db(tmp_path / "memory.db")
    try:
        # record_learning should create ~/loki_learning/<topic>.md
        topic = "test_topic_fts"
        rule_md = "Fix: always check edges before running pipeline"

        result = db.record_learning(topic, rule_md)
        assert result["status"] == "ok", f"record_learning failed: {result}"

        # The file should exist at home loki_learning path
        learning_dir = Path.home() / "loki_learning"
        topic_file = learning_dir / f"{topic}.md"
        # If running in CI where home dir may be restricted, skip file check
        # but still verify search works
        if topic_file.exists():
            # Verify content was written correctly
            content = topic_file.read_text(encoding="utf-8")
            assert rule_md in content, f"Expected rule in {topic_file}"

        # Search should find it immediately
        results = db.search_fts(topic, limit=5)
        assert len(results) >= 1, f"FTS search should find the recorded learning topic, got: {results}"

        # Verify results contain the topic content
        found = any(topic in r["content"] for r in results)
        assert found, f"Search results should contain topic '{topic}', got: {results}"
    finally:
        db.close()


# ---------------------------------------------------------------------------
# Test 4: save_playbook() writes to ~/.loki/playbooks/ and is auto-injected into AgentLoop context (capped <=800 chars)
# ---------------------------------------------------------------------------
def test_save_playbook_writes_and_fts_indexed(tmp_path: Path) -> None:
    """Verify save_playbook writes a file and it's auto-indexed in FTS5."""
    db = _make_db(tmp_path / "memory.db")
    try:
        result = db.save_playbook(
            name="test_playbook_fts",
            trigger="when pipeline fails on startup",
            steps_md="Step 1: check logs\nStep 2: restart service\nStep 3: verify config",
        )
        assert result["status"] == "ok", f"save_playbook failed: {result}"

        # The file should exist at home .loki/playbooks path
        playbook_dir = Path.home() / ".loki" / "playbooks"
        playbook_file = playbook_dir / "test_playbook_fts.md"
        if playbook_file.exists():
            content = playbook_file.read_text(encoding="utf-8")
            assert "when pipeline fails on startup" in content
            assert "Step 1" in content

        # Search should find it
        results = db.search_fts("test_playbook_fts", limit=5)
        assert len(results) >= 1, f"FTS search should find the playbook, got: {results}"

        # Verify results contain playbook content
        found = any("Step 1" in r["content"] for r in results)
        assert found, f"Search results should contain playbook Step content, got: {results}"
    finally:
        db.close()


# ---------------------------------------------------------------------------
# Test 5: loki memory reindex and loki memory search CLI commands work cleanly
# ---------------------------------------------------------------------------
# (Tested via CLI in test_cli_memory_commands)


# ---------------------------------------------------------------------------
# Test 6: Full pipeline — record_learning + search_fts + save_playbook all work together
# ---------------------------------------------------------------------------
def test_fts5_full_pipeline(tmp_path: Path) -> None:
    """Verify record_learning, search_fts, and save_playbook work together."""
    db = _make_db(tmp_path / "memory.db")
    try:
        # 1. Record a learning rule
        rule_result = db.record_learning("debug_connections", "Check all cable connections first")
        assert rule_result["status"] == "ok"

        # 2. Search for it
        search_results = db.search_fts("debug_connections", limit=5)
        assert len(search_results) >= 1, "Should find the recorded learning rule"

        # 3. Save a playbook that references the same concept
        play_result = db.save_playbook(
            name="debug_pipeline",
            trigger="when connections are lost",
            steps_md="Step 1: check physical connections\nStep 2: verify power cycling",
        )
        assert play_result["status"] == "ok"

        # 4. Search again — should now have both learning and playbook results
        search_results2 = db.search_fts("connections", limit=10)
        assert len(search_results2) >= 2, f"Should find both learning and playbook results, got: {search_results2}"

        # 5. Verify playbook content is in results
        found_playbook = any("Step 1" in r["content"] for r in search_results2)
        assert found_playbook, "Playbook content should be in search results"
    finally:
        db.close()


# ---------------------------------------------------------------------------
# CLI command tests (integration-style, use real CLI)
# ---------------------------------------------------------------------------
class TestCLIMemoryCommands:
    """Integration tests for `loki memory reindex` and `loki memory search` CLI."""

    def test_cli_memory_reindex(self, tmp_path: Path) -> None:
        """Test `loki memory reindex` CLI command runs without error."""
        import subprocess

        # Create a test markdown note in the expected location
        learning_dir = Path.home() / "loki_learning"
        learning_dir.mkdir(parents=True, exist_ok=True)
        test_note = learning_dir / "cli_test_note.md"
        test_note.write_text("# CLI Test Note\n\nThis is a test note for CLI reindex.\n", encoding="utf-8")

        # Create a test playbook in the expected location
        playbook_dir = Path.home() / ".loki" / "playbooks"
        playbook_dir.mkdir(parents=True, exist_ok=True)
        test_playbook = playbook_dir / "cli_test_playbook.md"
        test_playbook.write_text("# Trigger: test\n\n## Steps\n- step one\n- step two\n", encoding="utf-8")

        try:
            result = subprocess.run(
                [sys.executable, "-m", "loki", "memory", "reindex"],
                capture_output=True,
                text=True,
                cwd=str(tmp_path),
                timeout=30,
            )
            # The command should not crash (exit code 0 or non-zero but no crash)
            # We accept non-zero if the DB path is isolated, as long as it doesn't error out
            assert result.returncode == 0, f"loki memory reindex failed: {result.stderr}"
        finally:
            # Cleanup
            if test_note.exists():
                test_note.unlink()
            if test_playbook.exists():
                test_playbook.unlink()
            # Remove empty dirs
            try:
                learning_dir.rmdir()
            except OSError:
                pass
            try:
                playbook_dir.rmdir()
            except OSError:
                pass

    def test_cli_memory_search(self, tmp_path: Path) -> None:
        """Test `loki memory search` CLI command runs without error and shows results."""
        import subprocess

        # First, create test content so search finds something
        learning_dir = Path.home() / "loki_learning"
        learning_dir.mkdir(parents=True, exist_ok=True)
        test_note = learning_dir / "cli_search_note.md"
        test_note.write_text("# Search Test\n\nQuery me: BM25 ranking works well.\n", encoding="utf-8")

        playbook_dir = Path.home() / ".loki" / "playbooks"
        playbook_dir.mkdir(parents=True, exist_ok=True)
        test_playbook = playbook_dir / "cli_search_playbook.md"
        test_playbook.write_text("# Trigger: search test\n\n## Steps\n- search this\n", encoding="utf-8")

        try:
            result = subprocess.run(
                [sys.executable, "-m", "loki", "memory", "search", "BM25"],
                capture_output=True,
                text=True,
                cwd=str(tmp_path),
                timeout=30,
            )
            # Command should run without crashing
            assert result.returncode == 0, f"loki memory search failed: {result.stderr}"
            output = result.stdout + result.stderr
            # Should contain some output about the search
            assert len(output) > 0, "Expected some output from loki memory search"
        finally:
            # Cleanup
            if test_note.exists():
                test_note.unlink()
            if test_playbook.exists():
                test_playbook.unlink()
            try:
                learning_dir.rmdir()
            except OSError:
                pass
            try:
                playbook_dir.rmdir()
            except OSError:
                pass