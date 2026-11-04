"""Areas on the grid: which cells a circle, square, cone or line covers."""

import math

from app.rules5e import geometry

CELL = 70.0


def box(col: int, row: int, cells: int = 1) -> geometry.Box:
    side = cells * CELL
    return geometry.Box(col * CELL + side / 2, row * CELL + side / 2, side, side)


def cells_in(shape: geometry.Shape, span: range = range(-8, 9)) -> set[tuple[int, int]]:
    return {(c, r) for c in span for r in span if geometry.covered(box(c, r), shape, CELL)}


def test_sphere_radius_one_cell_is_three_by_three():
    centre = box(0, 0)
    shape = geometry.place("sphere", 5, None, centre.x, centre.y, 0, None, CELL)
    assert cells_in(shape) == {(c, r) for c in (-1, 0, 1) for r in (-1, 0, 1)}


def test_emanation_extends_from_a_large_caster():
    caster = box(0, 0, 2)
    shape = geometry.place("emanation", 5, None, 0, 0, 0, caster, CELL)
    assert (c := cells_in(shape)) >= {(-1, 0), (2, 1), (0, -1), (1, 2)}
    assert (3, 0) not in c and (-2, 0) not in c


def test_cube_covers_its_side_in_cells():
    odd = geometry.place("cube", 15, None, *_centre(0, 0), 0, None, CELL)
    assert cells_in(odd) == {(c, r) for c in (-1, 0, 1) for r in (-1, 0, 1)}
    # An even side is centred on a grid corner.
    even = geometry.place("cube", 10, None, CELL, CELL, 0, None, CELL)
    assert cells_in(even) == {(0, 0), (1, 0), (0, 1), (1, 1)}


def test_cone_from_the_casters_edge():
    caster = box(0, 0)
    x, y = geometry.edge_point(caster, 0)
    assert (x, y) == (CELL, CELL / 2)
    cone = geometry.place("cone", 15, None, x, y, 0, caster, CELL)
    assert cells_in(cone) == {(1, 0), (2, 0), (3, 0), (3, -1), (3, 1)}
    assert not geometry.covered(caster, cone, CELL)


def test_diagonal_cone_starts_at_the_corner():
    caster = box(0, 0)
    x, y = geometry.edge_point(caster, math.pi / 4)
    assert math.isclose(x, CELL) and math.isclose(y, CELL)
    cone = geometry.place("cone", 15, None, x, y, math.pi / 4, caster, CELL)
    assert {(1, 1), (2, 2)} <= cells_in(cone)
    assert (0, 0) not in cells_in(cone)


def test_line_length_and_width():
    caster = box(0, 0)
    x, y = geometry.edge_point(caster, 0)
    thin = geometry.place("line", 30, None, x, y, 0, caster, CELL)
    assert cells_in(thin, range(-2, 12)) == {(c, 0) for c in range(1, 7)}
    wide = geometry.place("line", 10, 10, x, y, 0, caster, CELL)
    assert cells_in(wide) == {(1, 0), (2, 0), (1, 1), (2, 1)}


def test_large_creature_is_hit_by_any_of_its_cells():
    shape = geometry.place("sphere", 5, None, *_centre(0, 0), 0, None, CELL)
    assert geometry.covered(box(1, 1, 2), shape, CELL)
    assert not geometry.covered(box(2, 2, 2), shape, CELL)


def _centre(col: int, row: int) -> tuple[float, float]:
    return (col + 0.5) * CELL, (row + 0.5) * CELL
