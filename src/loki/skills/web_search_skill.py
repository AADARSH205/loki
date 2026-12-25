from __future__ import annotations

import asyncio
import logging
from typing import Any, Dict

from ddgs import DDGS
from trafilatura import fetch_url, extract

from loki.skills.base import Skill, register_skill

logger = logging.getLogger("loki.skills.web_search")


@register_skill
class WebSearchSkill(Skill):
    """Search the web using DuckDuckGo + trafilatura for article extraction.

    Keywords that trigger this skill: "search", "google", "bing", "find", "website",
    "article", "news", "research".
    """

    def __init__(self) -> None:
        super().__init__(
            name="web_search",
            description="Search the web and return summarized results",
            keywords=["search", "find", "google", "bing", "research", "article", "news"],
            owner="loki",
            timeout=15.0,
        )

    def can_handle(self, intent: str, context: Dict[str, Any] | None = None) -> float:
        """Score based on keyword overlap + optional context hints."""
        text = intent.lower()
        score = 0.0
        for kw in self.keywords:
            if kw in text:
                score += 0.2
        # Boost if there's a question mark (informational query)
        if "?" in intent:
            score += 0.1
        return min(score, 1.0)

    async def execute(self, intent: str, context: Dict[str, Any] | None = None) -> Dict[str, Any]:
        """Perform a DuckDuckGo search and return top results."""
        query = intent
        # Strip leading search-trigger words if present
        for trigger in ("search", "find", "google", "bing"):
            if query.lower().startswith(trigger):
                query = query[len(trigger):].strip()
                break

        results: list[Dict[str, Any]] = []
        try:
            async with DDGS() as ddgs:
                for r in ddgs.text(query, max_results=5):
                    # Fetch full article if URL present
                    url = r.get("href", "")
                    content = ""
                    if url:
                        try:
                            downloaded = await asyncio.get_event_loop().run_in_executor(
                                None, fetch_url, url
                            )
                            content = await asyncio.get_event_loop().run_in_executor(
                                None, extract, downloaded
                            )
                        except Exception as e:
                            logger.warning(f"Failed to fetch {url}: {e}")
                    results.append(
                        {
                            "title": r.get("title", ""),
                            "snippet": r.get("body", ""),
                            "url": url,
                            "content": content[:500] if content else "",
                        }
                    )
                    if len(results) >= 5:
                        break
        except Exception as e:
            logger.error(f"Web search error: {e}")
            return {"error": str(e), "results": []}

        return {"query": intent, "results": results, "source": "ddgs"}