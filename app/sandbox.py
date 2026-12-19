from __future__ import annotations

import ast
import operator
from typing import Any


SAFE_BIN_OPS = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
}

SAFE_UNARY_OPS = {
    ast.UAdd: operator.pos,
    ast.USub: operator.neg,
}


def safe_eval_arithmetic(expr: str) -> float:
    """Safely evaluate basic arithmetic via AST (no eval/exec)."""
    tree = ast.parse(expr, mode="eval")

    def _eval(node: ast.AST) -> float:
        if isinstance(node, ast.Expression):
            return _eval(node.body)
        if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
            return float(node.value)
        if isinstance(node, ast.BinOp) and type(node.op) in SAFE_BIN_OPS:
            return float(SAFE_BIN_OPS[type(node.op)](_eval(node.left), _eval(node.right)))
        if isinstance(node, ast.UnaryOp) and type(node.op) in SAFE_UNARY_OPS:
            return float(SAFE_UNARY_OPS[type(node.op)](_eval(node.operand)))
        raise ValueError("Unsupported expression in safe arithmetic sandbox.")

    return round(_eval(tree), 4)


def compute_numeric_summary(sql_rows: list[dict[str, Any]]) -> dict[str, Any]:
    """Derive deterministic KPIs from SQL query result rows."""
    if not sql_rows:
        return {"row_count": 0}
    summary: dict[str, Any] = {"row_count": len(sql_rows)}
    for col in ["revenue_usd", "total_downtime_min", "deals", "incident_count"]:
        if col in sql_rows[0] and all(isinstance(r.get(col), (int, float)) for r in sql_rows):
            values = [float(r[col]) for r in sql_rows]
            total = sum(values)
            summary[f"total_{col}"] = round(total, 2)
            summary[f"max_{col}"] = round(max(values), 2)
            if total > 0 and len(values) > 1:
                top_share = (max(values) / total) * 100.0
                summary[f"top_share_pct_{col}"] = round(top_share, 2)
    return summary
