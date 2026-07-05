from __future__ import annotations
from dataclasses import dataclass, field


@dataclass
class Part:
    name: str
    width: float  # cm
    height: float  # cm
    quantity: int


@dataclass
class Stock:
    width: float  # cm
    height: float  # cm
    cost: float | None = None  # per sheet; None = use area
    max_count: int | None = None  # None = unlimited


@dataclass
class Constraints:
    kerf: float = 0.0  # mm, converted to cm internally
    allow_rotation: bool = True
    guillotine: bool = True
    edge_trim: float = 0.0  # cm
    objective: str = "min_area"  # or "min_cost"
    time_limit: float | None = None


@dataclass
class PlacedPart:
    name: str
    x: float
    y: float
    width: float
    height: float
    rotated: bool


@dataclass
class SheetResult:
    stock: Stock
    parts: list[PlacedPart] = field(default_factory=list)

    @property
    def utilization(self) -> float:
        used = sum(p.width * p.height for p in self.parts)
        total = self.stock.width * self.stock.height
        return used / total if total > 0 else 0.0


@dataclass
class CutPlan:
    sheets: list[SheetResult] = field(default_factory=list)
    infeasible: list[str] = field(default_factory=list)
    surplus: dict[str, int] = field(default_factory=dict)

    @property
    def total_area(self) -> float:
        return sum(s.stock.width * s.stock.height for s in self.sheets)

    @property
    def total_cost(self) -> float | None:
        if any(s.stock.cost is None for s in self.sheets):
            return None
        return sum(s.stock.cost for s in self.sheets)

    @property
    def utilization(self) -> float:
        used = sum(p.width * p.height for s in self.sheets for p in s.parts)
        total = self.total_area
        return used / total if total > 0 else 0.0
