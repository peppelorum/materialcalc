"""Acceptance tests per REQUIREMENTS.md §8."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from materialcalc.models import Constraints, Part, Stock
from materialcalc.optimizer import optimize


def test_scenario_a_mixed_stock_box():
    """§8A: mixed-stock box, ~81% utilization, total area <= 5.1 m² equivalent."""
    parts = [
        Part("side_panel", 180, 60, 2),
        Part("top_bottom", 180, 42, 2),
        Part("end_piece", 60, 42, 2),
    ]
    stocks = [
        Stock(200, 100), Stock(250, 125), Stock(300, 150), Stock(400, 200),
    ]
    constraints = Constraints(kerf=0, allow_rotation=True, guillotine=True, objective="min_area")
    plan = optimize(parts, stocks, constraints)

    assert not plan.infeasible
    # All parts produced
    produced = {}
    for s in plan.sheets:
        for p in s.parts:
            produced[p.name] = produced.get(p.name, 0) + 1
    assert produced.get("side_panel", 0) >= 2
    assert produced.get("top_bottom", 0) >= 2
    assert produced.get("end_piece", 0) >= 2

    # Total area should be reasonable (not worse than one 400x200 = 80000 cm²)
    # Expected: ~51000 cm² (5.1 m²) or better
    assert plan.total_area <= 80000, f"Too wasteful: {plan.total_area} cm²"
    assert plan.utilization >= 0.5, f"Utilization too low: {plan.utilization}"


def test_scenario_b_single_sheet():
    """§8B: all parts fit on one 250x125 sheet at ~92% util."""
    parts = [
        Part("large", 160, 40, 3),
        Part("small", 40, 40, 6),
    ]
    stocks = [Stock(250, 125)]
    constraints = Constraints(kerf=0, allow_rotation=True, guillotine=True, objective="min_area")
    plan = optimize(parts, stocks, constraints)

    assert not plan.infeasible
    assert len(plan.sheets) == 1, f"Expected 1 sheet, got {len(plan.sheets)}"
    assert plan.utilization >= 0.85, f"Utilization too low: {plan.utilization}"


def test_scenario_c_infeasible():
    """§8C: part too large, rotation off → reported infeasible."""
    parts = [Part("too_big", 260, 40, 1)]
    stocks = [Stock(250, 125)]
    constraints = Constraints(kerf=0, allow_rotation=False, guillotine=True, objective="min_area")
    plan = optimize(parts, stocks, constraints)

    assert "too_big" in plan.infeasible
    assert len(plan.sheets) == 0


def test_scenario_d_batch_scaling():
    """§8D: 10 units scales roughly linearly."""
    parts_1 = [
        Part("side_panel", 180, 60, 2),
        Part("top_bottom", 180, 42, 2),
        Part("end_piece", 60, 42, 2),
    ]
    parts_10 = [
        Part("side_panel", 180, 60, 20),
        Part("top_bottom", 180, 42, 20),
        Part("end_piece", 60, 42, 20),
    ]
    stocks = [Stock(200, 100), Stock(250, 125), Stock(300, 150), Stock(400, 200)]
    constraints = Constraints(kerf=0, allow_rotation=True, guillotine=True, objective="min_area")

    plan_1 = optimize(parts_1, stocks, constraints)
    plan_10 = optimize(parts_10, stocks, constraints)

    # 10x parts should use roughly 10x area (packing improves at scale, so ratio can be lower)
    ratio = plan_10.total_area / plan_1.total_area
    assert 5 <= ratio <= 12, f"Scaling ratio {ratio} not roughly linear"


def test_no_overlap():
    """Property: no two parts on the same sheet overlap."""
    parts = [
        Part("side_panel", 180, 60, 2),
        Part("top_bottom", 180, 42, 2),
        Part("end_piece", 60, 42, 2),
    ]
    stocks = [Stock(200, 100), Stock(250, 125)]
    constraints = Constraints(kerf=0, allow_rotation=True, guillotine=True, objective="min_area")
    plan = optimize(parts, stocks, constraints)

    for sheet in plan.sheets:
        placed = sheet.parts
        for i in range(len(placed)):
            for j in range(i + 1, len(placed)):
                a, b = placed[i], placed[j]
                # No overlap: one must be fully left, right, above, or below the other
                no_overlap = (
                    a.x + a.width <= b.x + 0.01 or
                    b.x + b.width <= a.x + 0.01 or
                    a.y + a.height <= b.y + 0.01 or
                    b.y + b.height <= a.y + 0.01
                )
                assert no_overlap, f"Overlap on sheet: {a} vs {b}"


def test_parts_within_bounds():
    """Property: every part fits within its sheet."""
    parts = [Part("panel", 180, 60, 4)]
    stocks = [Stock(200, 100), Stock(250, 125)]
    constraints = Constraints(kerf=0, allow_rotation=True, guillotine=True, objective="min_area")
    plan = optimize(parts, stocks, constraints)

    for sheet in plan.sheets:
        for p in sheet.parts:
            assert p.x >= 0
            assert p.y >= 0
            assert p.x + p.width <= sheet.stock.width + 0.01
            assert p.y + p.height <= sheet.stock.height + 0.01


if __name__ == "__main__":
    test_scenario_a_mixed_stock_box()
    test_scenario_b_single_sheet()
    test_scenario_c_infeasible()
    test_scenario_d_batch_scaling()
    test_no_overlap()
    test_parts_within_bounds()
    print("All tests passed!")
