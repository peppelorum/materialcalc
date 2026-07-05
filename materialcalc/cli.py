"""CLI entry point: python -m materialcalc plan input.json"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import yaml

from .models import Constraints, Part, Stock
from .optimizer import optimize


def load_input(path: Path) -> tuple[list[Part], list[Stock], Constraints, int]:
    text = path.read_text()
    if path.suffix in (".yaml", ".yml"):
        data = yaml.safe_load(text)
    else:
        data = json.loads(text)

    units = data.get("units", 1)

    parts = []
    for p in data["parts"]:
        qty = p.get("quantity", 0) or p.get("per_unit", 0) * units
        if qty <= 0:
            raise ValueError(f"Part '{p['name']}' has invalid quantity")
        parts.append(Part(name=p["name"], width=p["width"], height=p["height"], quantity=qty))

    stocks = []
    for s in data["stock"]:
        stocks.append(Stock(
            width=s["width"], height=s["height"],
            cost=s.get("cost"), max_count=s.get("max_count"),
        ))

    c = data.get("constraints", {})
    has_costs = any(s.cost is not None for s in stocks)
    constraints = Constraints(
        kerf=c.get("kerf", 0.0),
        allow_rotation=c.get("allow_rotation", True),
        guillotine=c.get("guillotine", True),
        edge_trim=c.get("edge_trim", 0.0),
        objective=c.get("objective", "min_cost" if has_costs else "min_area"),
        time_limit=c.get("time_limit"),
    )

    return parts, stocks, constraints, units


def plan_to_dict(plan) -> dict:
    return {
        "summary": {
            "total_sheets": len(plan.sheets),
            "total_area_cm2": round(plan.total_area, 2),
            "total_area_m2": round(plan.total_area / 10000, 4),
            "total_cost": plan.total_cost,
            "utilization_pct": round(plan.utilization * 100, 1),
            "surplus": plan.surplus,
            "infeasible": plan.infeasible,
        },
        "sheets": [
            {
                "stock": f"{s.stock.width}x{s.stock.height}",
                "utilization_pct": round(s.utilization * 100, 1),
                "parts": [
                    {"name": p.name, "x": round(p.x, 2), "y": round(p.y, 2),
                     "width": round(p.width, 2), "height": round(p.height, 2),
                     "rotated": p.rotated}
                    for p in s.parts
                ],
            }
            for s in plan.sheets
        ],
    }


def main():
    if len(sys.argv) < 3 or sys.argv[1] != "plan":
        print("Usage: python -m materialcalc plan <input.json|yaml>", file=sys.stderr)
        sys.exit(1)

    path = Path(sys.argv[2])
    if not path.exists():
        print(f"File not found: {path}", file=sys.stderr)
        sys.exit(1)

    parts, stocks, constraints, _units = load_input(path)
    plan = optimize(parts, stocks, constraints)

    if plan.infeasible:
        print(f"WARNING: Infeasible parts (don't fit any stock): {plan.infeasible}", file=sys.stderr)

    print(json.dumps(plan_to_dict(plan), indent=2))
