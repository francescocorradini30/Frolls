"""Positions on the grid, for the rules: distances, reach, flanking (SRD 5.2).

A creature fills the cells under its token. Distances are counted in cells the 5e way
(every diagonal is one cell, 5 feet) between the closest cells of the two creatures, so
two adjacent creatures are 5 feet apart. Pure functions on token boxes, no game imports.
"""

import math
from dataclasses import dataclass
from typing import Literal

FEET_PER_CELL = 5


@dataclass(frozen=True)
class Box:
    """A token: centre and size in page pixels."""

    x: float
    y: float
    width: float
    height: float

    def bounds(self, cell: float) -> tuple[int, int, int, int]:
        """First and last column and row the token covers (a token smaller than a cell
        still fills the cell it is in)."""
        half_w, half_h = max(self.width, cell * 0.5) / 2, max(self.height, cell * 0.5) / 2
        eps = cell * 0.01
        return (
            int((self.x - half_w + eps) // cell),
            int((self.y - half_h + eps) // cell),
            int((self.x + half_w - eps) // cell),
            int((self.y + half_h - eps) // cell),
        )


def gap(a: Box, b: Box, cell: float) -> int:
    """Empty cells between two creatures (0 = adjacent or overlapping)."""
    ax0, ay0, ax1, ay1 = a.bounds(cell)
    bx0, by0, bx1, by1 = b.bounds(cell)
    dx = max(bx0 - ax1, ax0 - bx1, 0)
    dy = max(by0 - ay1, ay0 - by1, 0)
    return max(dx, dy, 1) - 1


def distance_ft(a: Box, b: Box, cell: float) -> int:
    """Feet between two creatures: 5 when adjacent."""
    return (gap(a, b, cell) + 1) * FEET_PER_CELL


def within(a: Box, b: Box, cell: float, feet: int) -> bool:
    return distance_ft(a, b, cell) <= max(feet, FEET_PER_CELL)


def _side(of: Box, around: Box, cell: float) -> tuple[int, int]:
    """Which side of `around` the creature `of` is on: -1 / 0 / +1 on each axis."""
    ox0, oy0, ox1, oy1 = of.bounds(cell)
    ax0, ay0, ax1, ay1 = around.bounds(cell)
    sx = -1 if ox1 < ax0 else 1 if ox0 > ax1 else 0
    sy = -1 if oy1 < ay0 else 1 if oy0 > ay1 else 0
    return sx, sy


def flanked(attacker: Box, ally: Box, target: Box, cell: float) -> bool:
    """Optional flanking rule: attacker and ally both next to the target, on opposite
    sides or at opposite corners of its space."""
    if gap(attacker, target, cell) or gap(ally, target, cell):
        return False
    a = _side(attacker, target, cell)
    b = _side(ally, target, cell)
    return a != (0, 0) and a == (-b[0], -b[1])


# --- Areas ----------------------------------------------------------------------------
#
# An area on the map, in page pixels: a circle (sphere, cylinder, emanation), a square
# (cube), a cone or a line. `size` is the radius, half the side, or the length; `dir` the
# direction of a cone or line (radians, 0 = east); `width` the width of a line. Circles
# and squares are centred on (x, y); cones and lines start there. A creature is in the area
# when the centre of one of its cells is (whole cells, as the toolbar draws areas). Mirror
# of frontend/src/lib/canvas/areas.ts.

AreaKind = Literal["circle", "square", "cone", "line"]
EPS = 1e-6


@dataclass(frozen=True)
class Shape:
    kind: AreaKind
    x: float
    y: float
    size: float
    dir: float = 0.0
    width: float = 0.0


SHAPES: dict[str, AreaKind] = {
    "sphere": "circle",
    "cylinder": "circle",
    "emanation": "circle",
    "cube": "square",
    "cone": "cone",
    "line": "line",
}


def contains(shape: Shape, px: float, py: float) -> bool:
    dx, dy = px - shape.x, py - shape.y
    if shape.kind == "circle":
        return dx * dx + dy * dy <= shape.size**2 + EPS
    if shape.kind == "square":
        return abs(dx) <= shape.size + EPS and abs(dy) <= shape.size + EPS
    along = dx * math.cos(shape.dir) + dy * math.sin(shape.dir)
    across = -dx * math.sin(shape.dir) + dy * math.cos(shape.dir)
    if shape.kind == "cone":
        # 5e cone: its width at a distance equals that distance.
        return EPS < along <= shape.size + EPS and abs(across) <= along / 2 + EPS
    # Half-open across the line, so a 10-foot line centred on a row of cells covers two rows,
    # not three.
    half = shape.width / 2
    return -EPS <= along <= shape.size + EPS and -half + EPS < across <= half + EPS


def covered(box: Box, shape: Shape, cell: float) -> bool:
    """Whether the centre of any cell of the creature is inside the area."""
    x0, y0, x1, y1 = box.bounds(cell)
    return any(
        contains(shape, (col + 0.5) * cell, (row + 0.5) * cell)
        for col in range(x0, x1 + 1)
        for row in range(y0, y1 + 1)
    )


def place(
    shape: str,
    size_ft: int,
    width_ft: int | None,
    x: float,
    y: float,
    dir: float,
    caster: Box | None,
    cell: float,
) -> Shape:
    """An area of a spell or action, placed at (x, y) as the client aimed it. A sphere
    reaches the outer edge of its last cell (radius 1 cell = 3x3 cells); an emanation
    extends from the caster's space."""
    cells = size_ft / FEET_PER_CELL
    kind = SHAPES[shape]
    if kind == "circle":
        if shape == "emanation" and caster is not None:
            radius = max(caster.width, caster.height) / 2 + cells * cell
            return Shape("circle", caster.x, caster.y, radius)
        return Shape("circle", x, y, (cells + 0.5) * cell)
    if kind == "square":
        return Shape("square", x, y, cells * cell / 2)
    width = (width_ft or FEET_PER_CELL) / FEET_PER_CELL * cell
    return Shape(kind, x, y, cells * cell, dir, width if kind == "line" else 0.0)


def edge_point(caster: Box, dir: float) -> tuple[float, float]:
    """Where a cone or line leaves the caster's space, in the direction `dir`."""
    c, s = math.cos(dir), math.sin(dir)
    hw, hh = caster.width / 2, caster.height / 2
    t = min(hw / abs(c) if abs(c) > EPS else math.inf, hh / abs(s) if abs(s) > EPS else math.inf)
    return caster.x + c * t, caster.y + s * t


def _hits(x0: float, y0: float, x1: float, y1: float, rect: tuple[float, ...]) -> bool:
    """Does the segment cross the rectangle (left, top, right, bottom)? Liang–Barsky."""
    lo, hi = 0.0, 1.0
    dx, dy = x1 - x0, y1 - y0
    for p, q in ((-dx, x0 - rect[0]), (dx, rect[2] - x0), (-dy, y0 - rect[1]), (dy, rect[3] - y0)):
        if abs(p) < EPS:
            if q < 0:
                return False
            continue
        t = q / p
        if p < 0:
            lo = max(lo, t)
        else:
            hi = min(hi, t)
        if lo > hi:
            return False
    return True


def creature_cover(attacker: Box, target: Box, others: list[Box], cell: float) -> int:
    """Cover a target gets from creatures in the way (SRD 5.2: another creature gives Half
    Cover): +2 AC when the line between the two centres crosses the cells of another
    creature, a tenth of a cell in from their edges so grazing a corner doesn't count."""
    inset = cell * 0.1
    for o in others:
        c0, r0, c1, r1 = o.bounds(cell)
        rect = (
            c0 * cell + inset,
            r0 * cell + inset,
            (c1 + 1) * cell - inset,
            (r1 + 1) * cell - inset,
        )
        if _hits(attacker.x, attacker.y, target.x, target.y, rect):
            return 2
    return 0
