from __future__ import annotations

import logging
from typing import Dict, List, Optional

from .base import Skill, SkillRegistry

logger = logging.getLogger("loki.skills.registry")


# Global registry instance – lazy‑initialised
_registry: SkillRegistry | None = None


def get_registry() -> SkillRegistry:
    """Return the global ``SkillRegistry``, creating it if needed."""
    global _registry  # noqa: PLC0422
    if _registry is None:
        _registry = SkillRegistry()
    return _registry


def reset_registry() -> None:
    """Clear the global registry (useful for tests)."""
    global _registry  # noqa: PLC0422
    _registry = None


def register(skill: Skill) -> None:
    """Register a *skill* in the global registry."""
    global _registry  # noqa: PLC0422
    registry = get_registry()
    registry.register(skill)


def unregister(name: str) -> None:
    """Unregister a skill by *name* from the global registry."""
    global _registry  # noqa: PLC0422
    registry = get_registry()
    registry.unregister(name)


def list_skills() -> List[Dict[str, Any]]:
    """Return metadata for all registered skills."""
    registry = get_registry()
    return registry.all_skills()


def best_skill_for(intent: str, context: Dict[str, Any] | None = None) -> Optional[Dict[str, Any]]:
    """Find the best skill for *intent* and return its metadata."""
    registry = get_registry()
    return registry.best_skill_for(intent, context)