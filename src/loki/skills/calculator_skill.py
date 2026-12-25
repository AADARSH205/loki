from __future__ import annotations

import ast
import operator
import logging
import re
from typing import Any, Dict

from loki.skills.base import Skill, register_skill

logger = logging.getLogger("loki.skills.calculator")


@register_skill
class CalculatorSkill(Skill):
    """Evaluate simple arithmetic expressions safely.

    Keywords: "calculate", "compute", "math", "plus", "minus", "times", "divided by",
    "what is", "evaluate".
    """

    def __init__(self) -> None:
        super().__init__(
            name="calculator",
            description="Evaluate arithmetic expressions",
            keywords=[
                "calculate", "compute", "math", "plus", "minus", "times",
                "divided by", "what is", "evaluate", "sum",
            ],
            owner="loki",
            timeout=5.0,
        )

    # Safe arithmetic operators
    _OPS = {
        ast.Add: operator.add,
        ast.Sub: operator.sub,
        ast.Mult: operator.mul,
        ast.Div: operator.truediv,
        ast.FloorDiv: operator.floordiv,
        ast.Mod: operator.mod,
        ast.Pow: operator.pow,
        ast.USub: operator.neg,
        ast.UAdd: operator.pos,
    }

    def _eval_node(self, node: ast.AST) -> Any:
        """Recursively evaluate an AST node with operator whitelisting."""
        if isinstance(node, ast.Constant):
            if isinstance(node.value, (int, float)):
                return node.value
            raise ValueError("Non-numeric constant")
        elif isinstance(node, ast.Num):  # pragma: no cover – Python <3.8
            return node.n
        elif isinstance(node, ast.BinOp):
            left = self._eval_node(node.left)
            right = self._eval_node(node.right)
            op_type = type(node.op)
            if op_type in self._OPS:
                return self._OPS[op_type](left, right)
            raise ValueError(f"Unsupported operator: {node.op}")
        elif isinstance(node, ast.UnaryOp):
            operand = self._eval_node(node.operand)
            op_type = type(node.op)
            if op_type in self._OPS:
                return self._OPS[op_type](operand)
            raise ValueError(f"Unsupported unary operator: {node.op}")
        else:
            raise ValueError(f"Cannot evaluate {node}")

    def can_handle(self, intent: str, context: Dict[str, Any] | None = None) -> float:
        text = intent.lower()
        score = 0.0
        for kw in self.keywords:
            if kw in text:
                score += 0.15
        # If the intent contains only numbers and basic ops, boost confidence
        if re.fullmatch(r"[\d\s\+\-\*\/\.\%\^\(\)]+", intent.replace(" ", "")):
            score += 0.3
        return min(score, 1.0)

    async def execute(self, intent: str, context: Dict[str, Any] | None = None) -> Dict[str, Any]:
        """Parse and evaluate the arithmetic expression in *intent*."""
        # Remove leading calc-trigger words
        cleaned = intent.lower()
        for trigger in ("calculate", "compute", "math", "what is"):
            if cleaned.startswith(trigger):
                cleaned = cleaned[len(trigger):].strip()
                break

        # Extract the expression part
        expr_match = re.search(r"[\d\s\+\-\*\/\.\%\^\(\)]+", cleaned)
        if not expr_match:
            return {"error": "No arithmetic expression found", "result": None}

        expr = expr_match.group(0)
        try:
            # Use eval with restricted namespace as fallback for complex cases
            # but first try AST for safety
            tree = ast.parse(expr, mode="eval")
            result = self._eval_node(tree.body)
            return {"expression": expr, "result": result, "source": "calculator"}
        except Exception as e:
            # Fallback: try a very restricted eval
            try:
                result = eval(expr, {"__builtins__": {}}, {})
                return {"expression": expr, "result": result, "source": "calculator_fallback"}
            except Exception as e2:
                return {"error": str(e), "expression": expr, "result": None}