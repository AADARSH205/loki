from __future__ import annotations

import sqlite3
import json
import datetime
from pathlib import Path
from typing import List, Optional, Dict, Any


class ConversationTurn:
    """Represents a single turn in a conversation with learning metadata."""

    def __init__(
        self,
        id: int,
        timestamp: datetime.datetime,
        role: str,  # "user" or "assistant"
        content: str,
        lane: Optional[str] = None,
        model: Optional[str] = None,
        response: Optional[str] = None,
        corrected: bool = False,
        feedback: Optional[str] = None,
    ) -> None:
        self.id = id
        self.timestamp = timestamp
        self.role = role
        self.content = content
        self.lane = lane
        self.model = model
        self.response = response
        self.corrected = corrected
        self.feedback = feedback

    def to_dict(self) -> Dict[str, Any]:
        return {
            "id": self.id,
            "timestamp": self.timestamp.isoformat(),
            "role": self.role,
            "content": self.content,
            "lane": self.lane,
            "model": self.model,
            "response": self.response,
            "corrected": self.corrected,
            "feedback": self.feedback,
        }

    @staticmethod
    def from_dict(data: Dict[str, Any]) -> "ConversationTurn":
        turn = ConversationTurn(
            id=data["id"],
            timestamp=datetime.datetime.fromisoformat(data["timestamp"]),
            role=data["role"],
            content=data["content"],
            lane=data.get("lane"),
            model=data.get("model"),
            response=data.get("response"),
            corrected=data.get("corrected", False),
            feedback=data.get("feedback"),
        )
        return turn


class ContextDB:
    """Extended SQLite-based conversation memory with learning capabilities.

    Adds to the basic MemoryDB from Phase 5:
    - Feedback/correction tracking per turn
    - Preference learning from corrections
    - Searchable context with relevance scoring
    - Persistent preference storage in PREFERENCES.md
    """

    DB_PATH = Path.home() / ".loki" / "context.db"

    def __init__(self, db_path: Path | None = None) -> None:
        self.db_path = db_path or self.DB_PATH
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._conn: Optional[sqlite3.Connection] = None

    # ------------------------------------------------------------------
    # Connection management
    # ------------------------------------------------------------------

    def _connect(self) -> sqlite3.Connection:
        if self._conn is None:
            self._conn = sqlite3.connect(str(self.db_path))
            self._conn.execute("PRAGMA journal_mode=WAL")
            self._conn.execute("PRAGMA synchronous=NORMAL")
            self._conn.execute(
                """CREATE TABLE IF NOT EXISTS conversations (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    timestamp TEXT NOT NULL,
                    role TEXT NOT NULL,
                    content TEXT NOT NULL,
                    lane TEXT,
                    model TEXT,
                    response TEXT,
                    corrected BOOLEAN DEFAULT FALSE,
                    feedback TEXT
                )"""
            )
            self._conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_timestamp ON conversations(timestamp)"
            )
            self._conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_role ON conversations(role)"
            )
            self._conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_corrected ON conversations(corrected)"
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
        corrected: bool = False,
        feedback: Optional[str] = None,
    ) -> int:
        """Store a conversation turn with optional correction tracking.

        Returns the auto-generated ``id`` of the inserted row.
        """
        conn = self._connect()
        now = datetime.datetime.utcnow().isoformat()
        cur = conn.execute(
            """INSERT INTO conversations (timestamp, role, content, lane, model, response, corrected, feedback)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
            (now, role, content, lane, model, response, corrected, feedback),
        )
        conn.commit()
        return cur.lastrowid

    def recall(self, query: str, *, limit: int = 10) -> List[ConversationTurn]:
        """Search for turns whose content matches *query* (case‑insensitive).

        Returns up to *limit* most‑recent matching turns, ordered by relevance.
        Corrected turns are weighted higher in relevance.
        """
        conn = self._connect()
        cur = conn.execute(
            """SELECT id, timestamp, role, content, lane, model, response, corrected, feedback
            FROM conversations
            WHERE LOWER(content) LIKE LOWER(?)
            ORDER BY corrected DESC, timestamp DESC
            LIMIT ?""",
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
                    "corrected": bool(row[7]),
                    "feedback": row[8],
                }
            )
            for row in rows
        ]

    def history(self, *, limit: int = 100) -> List[ConversationTurn]:
        """Return the most recent conversation turns.

        Limits: *limit* most recent (default 100, capped at 1000).
        """
        limit = min(max(limit, 1), 1000)
        conn = self._connect()
        cur = conn.execute(
            """SELECT id, timestamp, role, content, lane, model, response, corrected, feedback
            FROM conversations
            ORDER BY corrected DESC, timestamp DESC
            LIMIT ?""",
            (limit,),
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
                    "corrected": bool(row[7]),
                    "feedback": row[8],
                }
            )
            for row in rows
        ]

    def feedback(self, turn_id: int, feedback: str) -> None:
        """Record user feedback/correction for a specific turn.

        This triggers preference learning.
        """
        conn = self._connect()
        conn.execute(
            "UPDATE conversations SET corrected = TRUE, feedback = ? WHERE id = ?",
            (feedback, turn_id),
        )
        conn.commit()
        # Trigger preference learning
        from loki.context.learn import learn_preferences_from_feedback
        learn_preferences_from_feedback(turn_id, feedback)

    def forget_all(self) -> None:
        """Delete all conversation turns (use with care)."""
        conn = self._connect()
        conn.execute("DELETE FROM conversations")
        conn.commit()

    def close(self) -> None:
        """Close the database connection."""
        self._close()


# Global convenience instance – lazy‐initialised
_conn: ContextDB | None = None


def get_db() -> ContextDB:
    """Return the global ``ContextDB`` instance, creating it if needed."""
    global _conn  # noqa: PLC0422
    if _conn is None:
        _conn = ContextDB()
    return _conn


def reset_db() -> None:
    """Clear the global instance and its underlying DB (useful for tests)."""
    global _conn  # noqa: PLC0422
    if _conn:
        _conn.forget_all()
    _conn = None