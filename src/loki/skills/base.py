from __future__ import annotations

import abc
import logging
from typing import Any, Dict, List, Optional, Callable

logger = logging.getLogger("loki.skills")


def register_skill(cls):
    """Decorator to register a Skill subclass with the global registry.

    When applied to a Skill subclass, this decorator will:
    1. Instantiate the skill
    2. Register it with the global SkillRegistry
    3. Return the class unchanged (for @ syntax compatibility)

    Usage::

        @register_skill
        class MySkill(Skill):
            ...
    """
    # Instantiate and register the skill immediately
    try:
        instance = cls()
        from loki.skills.registry import get_registry as _get_registry

        _registry = _get_registry()
        _registry.register(instance)
        logger.info(f"Auto-registered skill via decorator: {instance.name}")
    except Exception as e:
        logger.warning(f"Failed to auto-register skill {cls.__name__}: {e}")

    # Return the class unchanged so @register_skill syntax works
    return cls


class Skill(abc.ABC):
    """Base class for a callable skill that Loki can delegate to.

    Each skill encapsulates a specific capability (e.g., web search, file ops,
    math, code generation) and registers itself with a SkillRegistry so that
    Loki's dispatcher can find the right skill for a given intent.
    """

    def __init__(
        self,
        name: str,
        description: str,
        *,
        keywords: Optional[List[str]] = None,
        owner: str = "loki",
        timeout: float = 30.0,
    ) -> None:
        self.name = name
        self.description = description
        self.keywords = keywords or []
        self.owner = owner
        self.timeout = timeout
        self._state: Dict[str, Any] = {"active": False, "last_used": None}

    @abc.abstractmethod
    def can_handle(self, intent: str, context: Dict[str, Any] | None = None) -> float:
        """Return a confidence score (0–1) that this skill can handle *intent*.

        Subclasses implement intent-pattern matching (keyword, regex, NLP, etc.).
        """
        return 0.0

    @abc.abstractmethod
    async def execute(self, intent: str, context: Dict[str, Any] | None = None) -> Any:
        """Run the skill's logic and return a result dict or value."""
        ...

    def metadata(self) -> Dict[str, Any]:
        return {
            "name": self.name,
            "description": self.description,
            "keywords": self.keywords,
            "owner": self.owner,
            "timeout": self.timeout,
            "state": self._state.copy(),
        }

    def __call__(self, intent: str, context: Dict[str, Any] | None = None) -> Any:
        """Synchronous entry point – runs the async execute in a event loop."""
        import asyncio

        try:
            loop = asyncio.get_running_loop()
            task = asyncio.create_task(self.execute(intent, context))
            return asyncio.get_event_loop().run_until_complete(task)
        except RuntimeError:
            return asyncio.run(self.execute(intent, context))


class SkillRegistry:
    """Global registry discovery & dispatch for ``Skill`` instances.

    Responsibilities
    ----------------
    * Load skills from Python packages/modules (scanning ``src/loki/skills/*``).
    * Index skills by keyword / intent pattern.
    * Route an incoming intent to the highest‑confidence skill.
    * Track per‑skill usage stats & timeouts.
    """

    def __init__(self) -> None:
        self._skills: Dict[str, Skill] = {}  # name -> Skill
        self._keyword_index: Dict[str, List[Skill]] = {}  # keyword -> [Skill, ...]
        self._reload_callback: Optional[Callable[[], None]] = None

    # ------------------------------------------------------------------
    # Loading / discovery
    # ------------------------------------------------------------------

    def discover_from_package(self, package_path: str) -> None:
        """Import all ``Skill`` subclasses found under *package_path*.

        Scans ``package_path`` for modules that define a subclass of
        ``Skill`` and registers them.
        """
        import importlib
        import pkgutil

        pkg = importlib.import_module(package_path)
        for importer, modname, ispkg in pkgutil.iter_modules(pkg.__path__, prefix=pkg.__name__ + "."):
            try:
                mod = importlib.import_module(modname)
                for attr_name in dir(mod):
                    attr = getattr(mod, attr_name)
                    if isinstance(attr, type) and issubclass(attr, Skill) and attr is not Skill:
                        skill = attr()
                        self.register(skill)
                        logger.info(f"Discovered skill during discovery: {skill.name}")
            except Exception as e:
                logger.warning(f"Failed to load skill from {modname}: {e}")

    def register(self, skill: Skill) -> None:
        """Register a *skill* in the registry."""
        name = skill.name
        self._skills[name] = skill
        for kw in skill.keywords:
            self._keyword_index.setdefault(kw, []).append(skill)
        logger.info(f"Registered skill: {name} (keywords={skill.keywords})")

    def unregister(self, name: str) -> None:
        """Unregister a skill by *name*."""
        skill = self._skills.pop(name, None)
        if skill:
            for kw in skill.keywords:
                self._keyword_index.get(kw, []).remove(skill)
            logger.info(f"Unregistered skill: {name}")

    # ------------------------------------------------------------------
    # Intent matching & dispatch
    # ------------------------------------------------------------------

    def match(self, intent: str, context: Dict[str, Any] | None = None) -> Optional[tuple[Skill, float]]:
        """Find the best skill for *intent* and return ``(skill, confidence)``.

        Strategy
        ---------
        1. Keyword lookup – score skills that have matching keywords.
        2. ``can_handle`` hook – call each candidate's ``can_handle`` and keep
           the highest score.
        3. Return ``None`` if no skill matches (confidence ``0.0``).
        """
        intent_lower = intent.lower().strip()
        candidates: set[Skill] = set()

        # Keyword index hit
        for kw, skills in self._keyword_index.items():
            if kw in intent_lower:
                candidates.update(skills)

        if not candidates:
            return None

        best: Optional[tuple[Skill, float]] = None
        best_score = -1.0

        for skill in candidates:
            score = skill.can_handle(intent, context)
            if score > best_score:
                best_score = score
                best = (skill, score)

        if best is None or best_score < 0.1:
            return None
        return best

    # ------------------------------------------------------------------
    # Stats & introspection
    # ------------------------------------------------------------------

    def best_skill_for(self, intent: str, context: Dict[str, Any] | None = None) -> Optional[Dict[str, Any]]:
        """Return metadata for the best-matching skill, or ``None``."""
        result = self.match(intent, context)
        if result is None:
            return None
        skill, score = result
        return {"skill": skill, "confidence": score, "metadata": skill.metadata()}

    def all_skills(self) -> List[Dict[str, Any]]:
        return [s.metadata() for s in self._skills.values()]

    def reload_callback(self, cb: Callable[[], None] | None) -> None:
        self._reload_callback = cb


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
    """Register a skill with the global registry."""
    global _registry  # noqa: PLC0422
    _registry = get_registry()
    _registry.register(skill)