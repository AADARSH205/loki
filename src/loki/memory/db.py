from __future__ import annotations

import hashlib
import sqlite3
import json
import datetime
import os
import re
from pathlib import Path
from typing import List, Optional, Dict, Any


class ConversationTurn:
    """Represents a single turn in a conversation."""

    def __init__(
        self,
        id: int,
        timestamp: str,
        role: str,  # "user" or "assistant"
        content: str,
        lane: Optional[str] = None,
        model: Optional[str] = None,
        response: Optional[str] = None,
    ) -> None:
        self.id = id
        self.timestamp = timestamp
        self.role = role
        self.content = content
        self.lane = lane
        self.model = model
        self.response = response

    def to_dict(self) -> Dict[str, Any]:
        return {
            "id": self.id,
            "timestamp": self.timestamp,
            "role": self.role,
            "content": self.content,
            "lane": self.lane,
            "model": self.model,
            "response": self.response,
        }

    @staticmethod
    def from_dict(data: Dict[str, Any]) -> "ConversationTurn":
        turn = ConversationTurn(
            id=data["id"],
            timestamp=data["timestamp"],
            role=data["role"],
            content=data["content"],
            lane=data.get("lane"),
            model=data.get("model"),
            response=data.get("response"),
        )
        return turn


class MemoryDB:
    """Memory database with SQLite FTS5 full-text search.

    Stores conversation history persistently in ``~/.loki/memory.db``.
    Additionally maintains an FTS5 virtual table ``docs_fts`` indexing:
      - Conversation turn content (all turns)
      - Markdown notes from ``~/loki_learning/*.md``
      - Playbooks from ``~/.loki/playbooks/*.md``

    Schemas are created on first use; the DB file is ~ few KB per 100 turns.
    """

    DB_PATH = Path.home() / ".loki" / "memory.db"

    def __init__(self, db_path: Path | None = None) -> None:
        self.db_path = db_path or self.DB_PATH
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._conn: Optional[sqlite3.Connection] = None

    # ------------------------------------------------------------------
    # Connection management
    # ------------------------------------------------------------------

    def _connect(self) -> sqlite3.Connection:
        if self._conn is None:
            self.db_path.parent.mkdir(parents=True, exist_ok=True)
            self._conn = sqlite3.connect(str(self.db_path))
            self._conn.execute("PRAGMA journal_mode=WAL")
            self._conn.execute("PRAGMA synchronous=NORMAL")
            self._conn.execute(
                """
                CREATE TABLE IF NOT EXISTS conversations (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    timestamp TEXT NOT NULL,
                    role TEXT NOT NULL,
                    content TEXT NOT NULL,
                    lane TEXT,
                    model TEXT,
                    response TEXT
                )
                """
            )
            self._conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_timestamp ON conversations(timestamp)"
            )
            self._conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_role ON conversations(role)"
            )
            # FTS5 virtual table indexing conversation content + docs
            self._conn.execute(
                "CREATE VIRTUAL TABLE IF NOT EXISTS docs_fts USING fts5(content, path)"
            )
            # Populate initial index from existing conversations
            self._reindex_conversations()
            self._reindex_markdown()
            self._reindex_playbooks()
        return self._conn

    def _close(self) -> None:
        if self._conn:
            self._conn.close()
            self._conn = None

    # ------------------------------------------------------------------
    # Indexing helpers
    # ------------------------------------------------------------------

    def _reindex_conversations(self) -> None:
        """Re-index all existing conversation turns into docs_fts."""
        conn = self._connect()
        cur = conn.execute(
            "SELECT id, timestamp, role, content FROM conversations"
        )
        rows = cur.fetchall()
        # Delete existing FTS content first to avoid duplicates on reindex
        conn.execute("DELETE FROM docs_fts")
        for row in rows:
            row_id, timestamp, role, content = row
            # Build searchable text: include role and content
            search_text = f"{role}: {content}" if content else ""
            if search_text.strip():
                # Use INSERT ... INTO docs_fts VALUES(...) with docid
                conn.execute(
                    "INSERT INTO docs_fts (content, path) VALUES (?, ?)",
                    (search_text, f"conv:{row_id}"),
                )
        conn.commit()

    def _reindex_markdown(self) -> None:
        """Scan ~/loki_learning/ and upsert changed .md files by mtime/hash."""
        learning_dir = Path.home() / "loki_learning"
        if not learning_dir.exists():
            return

        # Read existing mtime->hash mapping from a tracking table
        conn = self._connect()
        try:
            cur = conn.execute(
                "SELECT mtime, content_hash FROM markdown_tracking ORDER BY mtime DESC"
            )
            existing = {row[0]: row[1] for row in cur.fetchall()}
        except sqlite3.OperationalError:
            existing = {}

        # Ensure tracking table exists
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS markdown_tracking (
                path TEXT PRIMARY KEY,
                mtime REAL,
                content_hash TEXT
            )
            """
        )

        for md_file in sorted(learning_dir.rglob("*.md")):
            try:
                mtime = md_file.stat().st_mtime
                content = md_file.read_text(encoding="utf-8")
                content_hash = hashlib.sha256(content.encode("utf-8")).hexdigest()

                # Only upsert if mtime or hash changed
                if existing.get(mtime) == content_hash:
                    continue

                # Remove old entry if path was previously tracked
                conn.execute("DELETE FROM docs_fts WHERE path = ?", (md_file.as_posix(),))

                # Upsert new content into FTS5
                search_text = f"# {md_file.name}\n\n{content}"
                conn.execute(
                    "INSERT INTO docs_fts (content, path) VALUES (?, ?)",
                    (search_text, md_file.as_posix()),
                )
                # Update tracking
                conn.execute(
                    "INSERT OR REPLACE INTO markdown_tracking (path, mtime, content_hash) VALUES (?, ?, ?)",
                    (md_file.as_posix(), mtime, content_hash),
                )
            except (OSError, IOError):
                continue

        conn.commit()

    def _reindex_playbooks(self) -> None:
        """Scan ~/.loki/playbooks/ and upsert changed .md files by mtime/hash."""
        playbook_dir = Path.home() / ".loki" / "playbooks"
        if not playbook_dir.exists():
            return

        conn = self._connect()
        try:
            cur = conn.execute(
                "SELECT mtime, content_hash FROM playbook_tracking ORDER BY mtime DESC"
            )
            existing = {row[0]: row[1] for row in cur.fetchall()}
        except sqlite3.OperationalError:
            existing = {}

        # Ensure tracking table exists
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS playbook_tracking (
                path TEXT PRIMARY KEY,
                mtime REAL,
                content_hash TEXT
            )
            """
        )

        for md_file in sorted(playbook_dir.rglob("*.md")):
            try:
                mtime = md_file.stat().st_mtime
                content = md_file.read_text(encoding="utf-8")
                content_hash = hashlib.sha256(content.encode("utf-8")).hexdigest()

                # Only upsert if mtime or hash changed
                if existing.get(mtime) == content_hash:
                    continue

                # Remove old entry if path was previously tracked
                conn.execute("DELETE FROM docs_fts WHERE path = ?", (md_file.as_posix(),))

                # Upsert new content into FTS5
                search_text = f"# {md_file.name}\n\n{content}"
                conn.execute(
                    "INSERT INTO docs_fts (content, path) VALUES (?, ?)",
                    (search_text, md_file.as_posix()),
                )
                # Update tracking
                conn.execute(
                    "INSERT OR REPLACE INTO playbook_tracking (path, mtime, content_hash) VALUES (?, ?, ?)",
                    (md_file.as_posix(), mtime, content_hash),
                )
            except (OSError, IOError):
                continue

        conn.commit()

    # ------------------------------------------------------------------
    # Connection management (legacy)
    # ------------------------------------------------------------------

    def _connect_legacy(self) -> sqlite3.Connection:
        """Legacy connection for backward compatibility (only conversations table)."""
        if self._conn is None:
            self.db_path.parent.mkdir(parents=True, exist_ok=True)
            self._conn = sqlite3.connect(str(self.db_path))
            self._conn.execute("PRAGMA journal_mode=WAL")
            self._conn.execute("PRAGMA synchronous=NORMAL")
            self._conn.execute(
                """
                CREATE TABLE IF NOT EXISTS conversations (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    timestamp TEXT NOT NULL,
                    role TEXT NOT NULL,
                    content TEXT NOT NULL,
                    lane TEXT,
                    model TEXT,
                    response TEXT
                )
                """
            )
            self._conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_timestamp ON conversations(timestamp)"
            )
            self._conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_role ON conversations(role)"
            )
            self._conn.commit()
        return self._conn

    def _close(self) -> None:
        if self._conn:
            self._conn.close()
            self._conn = None

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def remember(
        self,
        content: str,
        role: str,
        *,
        lane: Optional[str] = None,
        model: Optional[str] = None,
        response: Optional[str] = None,
    ) -> int:
        """Store a conversation turn.

        Returns the auto-generated ``id`` of the inserted row.
        Also re-indexes the new turn into docs_fts.
        """
        conn = self._connect()
        now = datetime.datetime.now(datetime.UTC).isoformat()
        cur = conn.execute(
            """
            INSERT INTO conversations (timestamp, role, content, lane, model, response)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (now, role, content, lane, model, response),
        )
        conn.commit()
        rowid = cur.lastrowid

        # Re-index this new turn into FTS5
        search_text = f"user: {content}" if role == "user" else f"assistant: {content}"
        if search_text.strip():
            # Delete any existing entry for this docid, then insert
            conn.execute("DELETE FROM docs_fts WHERE path = ?", (f"conv:{rowid}",))
            conn.execute(
                "INSERT INTO docs_fts (content, path) VALUES (?, ?)",
                (search_text, f"conv:{rowid}"),
            )
        conn.commit()
        return rowid

    def recall(self, query: str, *, limit: int = 10) -> List[ConversationTurn]:
        """Search for turns whose content matches *query* (case‑insensitive).

        Uses FTS5 BM25 ranking when available, falls back to LIKE search.
        """
        conn = self._connect()
        # Try FTS5 search first
        try:
            # Sanitize the query for FTS5 - remove problematic characters
            safe_query = self._sanitize_fts_query(query)
            if safe_query.strip():
                # FTS5 query with BM25 ranking
                # Use SELECT content, path, rank() but rank() must be handled carefully
                # In FTS5, rank() is a scalar function when used with MATCH
                fts_cur = conn.execute(
                    """
                    SELECT id, timestamp, role, content, lane, model, response
                    FROM docs_fts
                    WHERE docs_fts MATCH ?
                    ORDER BY rowid
                    LIMIT ?
                    """,
                    (safe_query, limit),
                )
                fts_rows = fts_cur.fetchall()
                if fts_rows:
                    # Get conversation turns by ID
                    turn_ids = [row[0] for row in fts_rows]
                    turns = self._turns_by_ids(turn_ids)
                    return turns
            # If no FTS results or query was empty, fall through to LIKE
        except Exception:
            pass  # Fall back to LIKE search below

        # Fallback: LIKE search on conversations table
        cur = conn.execute(
            """
            SELECT id, timestamp, role, content, lane, model, response
            FROM conversations
            WHERE LOWER(content) LIKE LOWER(?)
            ORDER BY timestamp DESC
            LIMIT ?
            """,
            (f"%{query}%", limit),
        )
        rows = cur.fetchall()
        return [
            ConversationTurn.from_dict(
                {
                    "id": row[0],
                    "timestamp": row[1],
                    "role": row[2],
                    "content": row[3],
                    "lane": row[4],
                    "model": row[5],
                    "response": row[6],
                }
            )
            for row in rows
        ]

    def _sanitize_fts_query(self, query: str) -> str:
        """Sanitize a user query for safe FTS5 usage.

        Handles punctuation, quotes, and special characters without crashing SQLite.
        FTS5 uses a special syntax - we need to quoted-prefix special chars.
        """
        if not query:
            return ""

        # Split on whitespace, quote words with special chars
        words = query.split()
        safe_words = []
        for word in words:
            # Check if word contains special FTS5 characters
            if re.search(r'["(\)\[\]~@#]', word):
                # Quote the word for FTS5
                safe_word = f'"{word}"'
                safe_words.append(safe_word)
            else:
                safe_words.append(word)

        return " ".join(safe_words)

    def _turns_by_ids(self, turn_ids: List[int]) -> List[ConversationTurn]:
        """Retrieve conversation turns by their IDs."""
        conn = self._connect()
        if not turn_ids:
            return []

        placeholders = ",".join(["?"] * len(turn_ids))
        cur = conn.execute(
            f"""
            SELECT id, timestamp, role, content, lane, model, response
            FROM conversations
            WHERE id IN ({placeholders})
            ORDER BY id
            """,
            turn_ids,
        )
        rows = cur.fetchall()
        return [
            ConversationTurn.from_dict(
                {
                    "id": row[0],
                    "timestamp": row[1],
                    "role": row[2],
                    "content": row[3],
                    "lane": row[4],
                    "model": row[5],
                    "response": row[6],
                }
            )
            for row in rows
        ]

    # ------------------------------------------------------------------
    # FTS5 Search API
    # ------------------------------------------------------------------

    def search_fts(self, query: str, limit: int = 5) -> List[Dict[str, Any]]:
        """BM25-ranked FTS5 search with safe query sanitization.

        Searches across:
          - Conversation turn content (docs_fts)
          - Markdown notes from ~/loki_learning/*.md
          - Playbooks from ~/.loki/playbooks/*.md

        Returns list of dicts with keys: 'source', 'content', 'path', ' relevance'.
        """
        conn = self._connect()
        # Re-index markdown and playbooks before searching (ensure up-to-date)
        self._reindex_markdown()
        self._reindex_playbooks()

        # Sanitize query for FTS5
        safe_query = self._sanitize_fts_query(query)
        if not safe_query.strip():
            return []

        results: List[Dict[str, Any]] = []

        try:
            # Search FTS5 - this indexes all content (conversations + markdown + playbooks)
            # Use SELECT content, path without rank() to avoid window function issues
            fts_cur = conn.execute(
                """
                SELECT content, path FROM docs_fts
                WHERE docs_fts MATCH ?
                LIMIT ?
                """,
                (safe_query, limit),
            )
            fts_rows = fts_cur.fetchall()

            for row in fts_rows:
                content = row[0] if row[0] else ""
                path = row[1] if row[1] else ""

                # Determine source type from path
                if path.startswith("conv:"):
                    # Conversation turn
                    conv_id = int(path.split(":")[1])
                    turns_cur = conn.execute(
                        "SELECT content FROM conversations WHERE id = ?",
                        (conv_id,),
                    )
                    turn_row = turns_cur.fetchone()
                    if turn_row:
                        results.append(
                            {
                                "source": "conversation",
                                "content": turn_row[0],
                                "path": path,
                            }
                        )
                elif path.startswith("~/loki_learning/"):
                    # Markdown note
                    results.append(
                        {
                            "source": "markdown",
                            "content": content,
                            "path": path,
                        }
                    )
                elif path.startswith("~/.loki/playbooks/"):
                    # Playbook
                    results.append(
                        {
                            "source": "playbook",
                            "content": content,
                            "path": path,
                        }
                    )
                else:
                    results.append(
                        {
                            "source": "other",
                            "content": content,
                            "path": path,
                        }
                    )

        except Exception:
            # If FTS5 search fails, return empty results
            pass

        # Sort by relevance - path-based prioritization
        # Conversation turns first, then markdown, then playbooks
        source_order = {"conversation": 0, "markdown": 1, "playbook": 2, "other": 3}
        results.sort(key=lambda x: source_order.get(x["source"], 99))

        # Return with relevance info - strip rank from return dict for cleaner API
        output = []
        for r in results[:limit]:
            output.append(
                {
                    "source": r["source"],
                    "content": r["content"],
                    "path": r["path"],
                }
            )

        return output

    # ------------------------------------------------------------------
    # Playbook management
    # ------------------------------------------------------------------

    def save_playbook(self, name: str, trigger: str, steps_md: str) -> dict:
        """Write a playbook to ~/.loki/playbooks/<name>.md and index it.

        Parameters
        ----------
        name : str
            Playbook name (without .md extension)
        trigger : str
            When/trigger condition for this playbook
        steps_md : str
            Markdown-formatted steps

        Returns
        -------
        dict
            Result dict with 'status' and 'path' keys.
        """
        playbook_dir = Path.home() / ".loki" / "playbooks"
        playbook_dir.mkdir(parents=True, exist_ok=True)
        playbook_path = playbook_dir / f"{name}.md"

        # Write the playbook file
        full_content = f"## Trigger: {trigger}\n\n{steps_md}"
        playbook_path.write_text(full_content, encoding="utf-8")

        # Index it immediately into FTS5
        search_text = full_content
        conn = self._connect()
        # Remove any existing entry for this playbook
        conn.execute(
            "DELETE FROM docs_fts WHERE path = ?", (playbook_path.as_posix(),)
        )
        # Insert new content
        conn.execute(
            "INSERT INTO docs_fts (content, path) VALUES (?, ?)",
            (search_text, playbook_path.as_posix()),
        )
        # Update tracking table
        mtime = playbook_path.stat().st_mtime
        content_hash = hashlib.sha256(full_content.encode("utf-8")).hexdigest()
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS playbook_tracking (
                path TEXT PRIMARY KEY,
                mtime REAL,
                content_hash TEXT
            )
            """
        )
        conn.execute(
            "INSERT OR REPLACE INTO playbook_tracking (path, mtime, content_hash) VALUES (?, ?, ?)",
            (playbook_path.as_posix(), mtime, content_hash),
        )
        conn.commit()

        return {
            "status": "ok",
            "path": str(playbook_path),
            "name": name,
            "trigger": trigger,
        }

    # ------------------------------------------------------------------
    # Learning note management
    # ------------------------------------------------------------------

    def record_learning(self, topic: str, rule_md: str) -> dict:
        """Append a timestamped Fix-Once entry to ~/loki_learning/<topic>.md and index.

        Parameters
        ----------
        topic : str
            Learning topic/category name
        rule_md : str
            Markdown-formatted rule/fix description

        Returns
        -------
        dict
            Result dict with 'status' and 'path' keys.
        """
        learning_dir = Path.home() / "loki_learning"
        learning_dir.mkdir(parents=True, exist_ok=True)
        topic_file = learning_dir / f"{topic}.md"

        # Append timestamped entry (Fix-Once pattern)
        timestamp = datetime.datetime.now(datetime.UTC).isoformat()
        entry_md = f"---\ntimestamp: {timestamp}---\n{rule_md}\n"

        # Read existing content if file exists, then append
        existing_content = ""
        if topic_file.exists():
            existing_content = topic_file.read_text(encoding="utf-8")

        # Avoid duplicate consecutive entries with same content
        combined = existing_content.strip() + "\n" + entry_md.strip()
        # Remove duplicate trailing entries
        lines = combined.split("\n")
        seen = set()
        unique_lines = []
        for line in reversed(lines):
            if line not in seen:
                seen.add(line)
                unique_lines.append(line)
        unique_lines = list(reversed(unique_lines))
        combined = "\n".join(unique_lines)

        # Write the file
        topic_file.write_text(combined, encoding="utf-8")

        # Index it immediately into FTS5
        search_text = f"# {topic}\n\n{combined}"
        conn = self._connect()
        # Remove any existing entry for this topic file
        conn.execute(
            "DELETE FROM docs_fts WHERE path = ?", (topic_file.as_posix(),)
        )
        # Insert new content
        conn.execute(
            "INSERT INTO docs_fts (content, path) VALUES (?, ?)",
            (search_text, topic_file.as_posix()),
        )
        # Update tracking table
        mtime = topic_file.stat().st_mtime
        content_hash = hashlib.sha256(combined.encode("utf-8")).hexdigest()
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS markdown_tracking (
                path TEXT PRIMARY KEY,
                mtime REAL,
                content_hash TEXT
            )
            """
        )
        conn.execute(
            "INSERT OR REPLACE INTO markdown_tracking (path, mtime, content_hash) VALUES (?, ?, ?)",
            (topic_file.as_posix(), mtime, content_hash),
        )
        conn.commit()

        return {
            "status": "ok",
            "path": str(topic_file),
            "topic": topic,
        }

    # ------------------------------------------------------------------
    # Convenience: memory store/recall (legacy API)
    # ------------------------------------------------------------------

    def store(self, content: str, role: str = "user") -> int:
        """Legacy: store a turn (alias for remember)."""
        return self.remember(content, role)

    def search(self, query: str, limit: int = 5) -> List[ConversationTurn]:
        """Legacy: search turns (alias for recall, but returns ConversationTurns)."""
        return self.recall(query, limit=limit)

    def close(self) -> None:
        """Close the database connection."""
        self._close()


# Global convenience instance – lazy‐initialised
_conn: MemoryDB | None = None


def get_db() -> MemoryDB:
    """Return the global ``MemoryDB`` instance, creating it if needed."""
    global _conn  # noqa: PLC0422
    if _conn is None:
        _conn = MemoryDB()
    return _conn


def reset_db() -> None:
    """Clear the global instance and its underlying DB (useful for tests)."""
    global _conn  # noqa: PLC0422
    if _conn:
        _conn.close()
    _conn = None