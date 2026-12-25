from __future__ import annotations

import logging
from typing import Any, Dict, List

from loki.skills.base import Skill, register_skill
from loki.context import get_db

logger = logging.getLogger("loki.skills.memory_recall")


@register_skill
class MemoryRecallSkill(Skill):
    """Recall past conversation turns from Loki's context memory.

    Keywords: "remember", "recall", "history", "previous", "earlier",
    "what did we talk about", "context".
    """

    def __init__(self) -> None:
        super().__init__(
            name="memory_recall",
            description="Recall past conversation turns from context memory",
            keywords=[
                "remember", "recall", "history", "previous", "earlier",
                "what did", "context", "context memory",
            ],
            owner="loki",
            timeout=10.0,
        )

    def can_handle(self, intent: str, context: Dict[str, Any] | None = None) -> float:
        text = intent.lower()
        score = 0.0
        for kw in self.keywords:
            if kw in text:
                score += 0.2
        return min(score, 1.0)

    async def execute(self, intent: str, context: Dict[str, Any] | None = None) -> Dict[str, Any]:
        """Search context memory and return matching turns."""
        db = get_db()
        # Extract search query: remove trigger words
        query = intent.lower()
        for trigger in ("remember", "recall", "recall history", "memory"):
            query = query.replace(trigger, "").strip()
            break

        # Search for matching turns
        matches = db.recall(query, limit=10)

        formatted: List[Dict[str, Any]] = []
        for turn in matches:
            formatted.append(
                {
                    "id": turn.id,
                    "role": turn.role,
                    "content": turn.content,
                    "timestamp": turn.timestamp,
                    "lane": turn.lane,
                    "model": turn.model,
                    "feedback": turn.feedback,
                }
            )

        return {"query": intent, "matches": formatted, "source": "memory"}