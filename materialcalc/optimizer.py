"""Core cutting optimizer using rectpack."""
from __future__ import annotations

import rectpack

from .models import Constraints, CutPlan, Part, PlacedPart, SheetResult, Stock


def optimize(parts: list[Part], stocks: list[Stock], constraints: Constraints) -> CutPlan:
    """Produce an optimized cutting plan."""
    kerf_cm = constraints.kerf / 10.0  # mm → cm
    trim = constraints.edge_trim

    # Check for infeasible parts
    infeasible = []
    feasible_parts = []
    for part in parts:
        fits_any = False
        for stock in stocks:
            ew = stock.width - 2 * trim
            eh = stock.height - 2 * trim
            pw = part.width + kerf_cm
            ph = part.height + kerf_cm
            if pw <= ew and ph <= eh:
                fits_any = True
                break
            if constraints.allow_rotation and ph <= ew and pw <= eh:
                fits_any = True
                break
        if fits_any:
            feasible_parts.append(part)
        else:
            infeasible.append(part.name)

    if not feasible_parts:
        return CutPlan(infeasible=infeasible)

    # Build packer
    pack_mode = rectpack.PackingMode.Offline
    # ponytail: single sort algo, upgrade to multi-strategy comparison if quality insufficient
    if constraints.guillotine:
        pack_algo = rectpack.GuillotineBssfSas
    else:
        pack_algo = rectpack.MaxRectsBssf

    rotation = constraints.allow_rotation

    # Try packing — add bins greedily
    # Strategy: sort stocks by efficiency (cost or area), add bins until all parts packed
    def stock_key(s: Stock) -> float:
        if constraints.objective == "min_cost" and s.cost is not None:
            return s.cost / (s.width * s.height)  # cost per cm²
        return s.width * s.height  # prefer smaller sheets first for min_area

    sorted_stocks = sorted(stocks, key=stock_key)

    # Expand parts into individual rectangles
    rects: list[tuple[str, float, float]] = []
    for part in feasible_parts:
        pw = part.width + kerf_cm
        ph = part.height + kerf_cm
        for _ in range(part.quantity):
            rects.append((part.name, pw, ph))

    # Sort rects by area descending for better packing
    rects.sort(key=lambda r: r[1] * r[2], reverse=True)

    # Pack iteratively: add one bin at a time until everything fits
    plan_sheets: list[SheetResult] = []
    remaining = list(rects)

    # Track stock usage counts
    stock_usage: dict[int, int] = {i: 0 for i in range(len(sorted_stocks))}

    while remaining:
        best_result = None
        best_stock_idx = -1
        best_score = float("inf")  # lower is better

        for idx, stock in enumerate(sorted_stocks):
            if stock.max_count is not None and stock_usage[idx] >= stock.max_count:
                continue

            ew = stock.width - 2 * trim
            eh = stock.height - 2 * trim
            if ew <= 0 or eh <= 0:
                continue

            packer = rectpack.newPacker(
                mode=pack_mode,
                pack_algo=pack_algo,
                rotation=rotation,
            )
            packer.add_bin(int(ew * 100), int(eh * 100))

            for i, (name, pw, ph) in enumerate(remaining):
                packer.add_rect(int(pw * 100), int(ph * 100), rid=i)

            packer.pack()
            packed = packer.rect_list()

            if not packed:
                continue

            # Score: waste area per packed part (prefer high utilization on smaller sheets)
            packed_area = sum(remaining[rid][1] * remaining[rid][2] for *_, rid in packed)
            sheet_area = stock.width * stock.height
            waste = sheet_area - packed_area
            # ponytail: score = waste / packed_count favors sheets that minimize leftover per part
            score = waste / len(packed)

            if score < best_score:
                best_score = score
                best_result = packed
                best_stock_idx = idx

        if best_result is None:
            # Nothing more can be packed — remaining are infeasible (shouldn't happen)
            break

        stock = sorted_stocks[best_stock_idx]
        stock_usage[best_stock_idx] += 1

        # Build sheet result
        sheet = SheetResult(stock=stock)
        packed_indices = set()
        for _bin_id, x, y, w, h, rid in best_result:
            name, orig_pw, orig_ph = remaining[rid]
            # Determine if rotated
            pw_int = int(orig_pw * 100)
            ph_int = int(orig_ph * 100)
            rotated = (w == ph_int and h == pw_int)

            actual_w = (orig_pw - kerf_cm)
            actual_h = (orig_ph - kerf_cm)
            if rotated:
                actual_w, actual_h = actual_h, actual_w

            sheet.parts.append(PlacedPart(
                name=name,
                x=x / 100.0 + trim,
                y=y / 100.0 + trim,
                width=actual_w,
                height=actual_h,
                rotated=rotated,
            ))
            packed_indices.add(rid)

        plan_sheets.append(sheet)
        remaining = [r for i, r in enumerate(remaining) if i not in packed_indices]

    # Calculate surplus
    demand = {p.name: p.quantity for p in feasible_parts}
    produced = {}
    for sheet in plan_sheets:
        for p in sheet.parts:
            produced[p.name] = produced.get(p.name, 0) + 1

    surplus = {}
    for name, count in produced.items():
        extra = count - demand.get(name, 0)
        if extra > 0:
            surplus[name] = extra

    return CutPlan(sheets=plan_sheets, infeasible=infeasible, surplus=surplus)
