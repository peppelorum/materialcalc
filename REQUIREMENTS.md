# Material Cutting Optimizer — Requirements

## 1. Purpose

A script that computes the most **economical** way to cut a set of required
parts out of standard sheet stock, when several stock sizes are available and
parts may be taken from different sheet sizes. It answers: *which sheets should
I buy, how many, and how do I cut each one so total material (or cost) is
minimized?*

Motivating example (used as the primary acceptance test, see §8): building a
"box" from sheet metal, where the parts nest better across a mix of sheet sizes
than on any single size.

## 2. Definitions

- **Part** — a rectangle (width × height, in cm) that must be produced, with a
  required quantity. Parts are the pieces the user needs.
- **Unit / assembly** — an optional grouping of parts that together make one
  finished item (e.g. one "box"). The user asks for N units; the script expands
  this into total part quantities.
- **Stock / sheet** — a raw rectangle available for purchase (width × height),
  with an optional unit cost and an optional maximum available quantity.
- **Layout** — the placement of parts on one physical sheet (positions +
  orientation).
- **Kerf** — material lost to the saw/shear blade on every cut.
- **Utilization** — used part area ÷ consumed sheet area.

## 3. Inputs

The script must accept a structured input (JSON or YAML file, plus optional CLI
overrides) containing:

3.1. **Parts list.** For each part: an id/name, width, height, and either a flat
required quantity OR a per-unit quantity (used with the unit count below).

3.2. **Units to build** (optional). A single integer N. If parts are specified
per-unit, total demand = per-unit quantity × N. If omitted, N defaults to a
quantity that satisfies the flat quantities given.

3.3. **Stock catalog.** A list of available sheet sizes. For each: width,
height, optional cost per sheet (or cost per m²), and optional maximum count
(default: unlimited).

3.4. **Cutting constraints:**
- `kerf` — blade width in mm (default 0). Deducted between adjacent parts and at
  cuts.
- `allow_rotation` — boolean (default true). If false, parts keep their given
  orientation (models grain direction / brushed-finish sheet metal).
- `guillotine` — boolean (default true). If true, layouts must be achievable
  with straight edge-to-edge cuts only (true for shears/panel saws). If false,
  free 2D nesting is permitted.
- `edge_trim` — optional margin removed from each sheet edge before cutting
  (default 0).

3.5. **Objective.** One of: `min_cost` (default when costs are given) or
`min_area` (default when no costs given). Minimize total across all consumed
sheets.

All dimensions in centimetres unless a `units` field states otherwise; the
script must not silently mix units.

## 4. Core functional requirements

4.1. Expand the parts list into total demand from the unit count.

4.2. Search over the stock catalog and produce a **cutting plan**: a set of
concrete sheets (each a specific stock size) with a valid layout on each, such
that the union of all produced parts covers total demand.

4.3. The plan must be **feasible**: no two parts overlap, every part lies fully
within its sheet minus edge trim, kerf spacing is respected, and rotation /
guillotine constraints are honoured.

4.4. The plan must be **optimized** against the chosen objective. Exact
optimality is not required for large inputs (see §6), but the result must be at
least as good as the trivial "one part per sheet" baseline, and the algorithm
should be documented.

4.5. **Mixing is required.** Different part types (and different copies of the
same part) may come from different stock sizes within one plan. The optimizer
must consider this, not just pick one best sheet size.

4.6. **Overproduction is allowed but counted.** Nesting may yield extra copies of
a part; these are surplus (waste) unless they complete another unit. Surplus
must be reported, not hidden.

4.7. Handle **infeasible parts** gracefully: if a part (even rotated) does not
fit any available stock, report it clearly instead of failing silently.

## 5. Outputs

5.1. **Summary:** total sheets consumed (broken down by stock size), total area,
total cost, overall utilization %, and total surplus parts.

5.2. **Per-sheet cut list:** for each physical sheet, the parts on it with their
position (x, y) and orientation, plus that sheet's utilization and leftover
offcut dimensions.

5.3. **Machine/human-readable plan:** structured output (JSON) for tooling, and a
readable text summary for a person at the saw.

5.4. **Optional visual layout** per sheet (SVG or PNG) showing part placement and
waste — nice-to-have, behind a flag.

5.5. Results must be **reproducible**: same input → same plan (fixed random seed
if any heuristic uses randomness).

## 6. Algorithm & non-functional requirements

6.1. This is a **2D bin-packing / cutting-stock problem** (NP-hard). The script
should use an established approach — e.g. guillotine or maximal-rectangles
packing with a shelf/skyline heuristic, or an exact ILP for small inputs — and
name the method it used in the output.

6.2. **Performance:** the motivating example (single-digit part types, a handful
of stock sizes, tens of units) must solve in under a few seconds on a laptop.
Larger inputs may fall back to heuristics; a `time_limit` option should bound
the search.

6.3. **Determinism** as in 5.5.

6.4. **Language/stack:** Python 3.11+ (rationale: `rectpack` and ILP solvers such
as PuLP/OR-Tools are readily available). Dependencies pinned. Runnable both as a
CLI (`python -m materialcalc plan input.json`) and as an importable function.

6.5. **Testing:** unit tests for feasibility (no overlaps, bounds, kerf) plus the
acceptance scenarios in §8. Include a property test asserting produced parts ≥
demand for every part.

## 7. Edge cases to handle

- Part larger than every sheet (report infeasible).
- Part exactly equal to sheet dimension (should fit, with edge_trim = 0).
- Zero or negative dimensions / quantities (validation error).
- Kerf large enough to change how many parts fit per row.
- `allow_rotation = false` making an otherwise-fitting part infeasible.
- Limited stock (`max count`) forcing use of a less efficient sheet size.
- Ties in cost — pick fewer physical sheets, then higher utilization.

## 8. Acceptance scenarios

**Scenario A — mixed-stock box (primary).**
Per unit, parts: `180×60 ×2`, `180×42 ×2`, `60×42 ×2`. Stock sizes available:
`200×100`, `250×125`, `300×150`, `400×200`. Objective `min_area`, rotation on,
guillotine on, kerf 0. Build 1 unit.
Expected: a plan around **5.1 m² per unit (~81% utilization)** that mixes sheet
sizes — e.g. a `250×125` carrying the two `180×60` panels plus both `60×42` end
pieces, and a `200×100` carrying the two `180×42` panels. The script need not
reproduce this exact layout, but must not do worse in total area, and must
correctly reject `300×150`/`400×200`-only plans as more wasteful.

**Scenario B — single best sheet.**
Parts `160×40 ×3` and `40×40 ×6` from stock `250×125` only. Expected: all parts
fit on **one** sheet at ~92% utilization.

**Scenario C — infeasibility.**
A part `260×40` with only `250×125` stock and rotation off → reported infeasible
with a clear message.

**Scenario D — batch scaling.**
Scenario A with N = 10 units → total sheets and cost scale roughly linearly;
report per-unit and total figures.

## 9. Out of scope (v1)

- Non-rectangular / L-shaped parts and true irregular nesting.
- Cost of labour / number of cuts as an objective (only material for v1; cut
  count may be a tie-breaker only).
- Inventory of pre-existing offcuts as input stock (candidate for v2).
- GUI. CLI + library only for v1.
