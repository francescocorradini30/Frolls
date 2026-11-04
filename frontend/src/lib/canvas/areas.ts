// Areas on the map, mirror of the area part of backend/app/rules5e/geometry.py: a circle
// (sphere, cylinder, emanation), a square (cube), a cone or a line, in page pixels. `size` is
// the radius, half the side, or the length; `dir` the direction of a cone or line (radians,
// 0 = east); `width` the width of a line. Circles and squares are centred on (x, y); cones
// and lines start there. A creature is in the area when the centre of one of its cells is
// (whole cells, as the toolbar draws areas). Keep the two in sync.
import type { Graphics } from 'pixi.js'
import type { Area, MapObject, Page } from '../net/protocol'
import { bounds, FEET_PER_CELL } from './rules'
import type { Point } from './grid'

export type AreaKind = 'circle' | 'square' | 'cone' | 'line'

export interface Shape {
  kind: AreaKind
  x: number
  y: number
  size: number
  dir: number
  width: number
}

type Box = Pick<MapObject, 'x' | 'y' | 'width' | 'height'>

const EPS = 1e-6

export const SHAPES: Record<Area['shape'], AreaKind> = {
  sphere: 'circle',
  cylinder: 'circle',
  emanation: 'circle',
  cube: 'square',
  cone: 'cone',
  line: 'line',
}

export function contains(s: Shape, px: number, py: number): boolean {
  const dx = px - s.x
  const dy = py - s.y
  if (s.kind === 'circle') return dx * dx + dy * dy <= s.size * s.size + EPS
  if (s.kind === 'square') return Math.abs(dx) <= s.size + EPS && Math.abs(dy) <= s.size + EPS
  const along = dx * Math.cos(s.dir) + dy * Math.sin(s.dir)
  const across = -dx * Math.sin(s.dir) + dy * Math.cos(s.dir)
  // 5e cone: its width at a distance equals that distance.
  if (s.kind === 'cone') return along > EPS && along <= s.size + EPS && Math.abs(across) <= along / 2 + EPS
  // Half-open across the line, so a 10-foot line centred on a row covers two rows, not three.
  const half = s.width / 2
  return along >= -EPS && along <= s.size + EPS && across > -half + EPS && across <= half + EPS
}

/** Whether the centre of any cell of the creature is inside the area. */
export function covered(box: Box, s: Shape, cell: number): boolean {
  const [x0, y0, x1, y1] = bounds(box, cell)
  for (let c = x0; c <= x1; c++) {
    for (let r = y0; r <= y1; r++) if (contains(s, (c + 0.5) * cell, (r + 0.5) * cell)) return true
  }
  return false
}

/** An area of a spell or action placed at `p`. A sphere reaches the outer edge of its last cell
 * (radius 1 cell = 3x3 cells); an emanation extends from the caster's space. */
export function place(area: Area, p: Point, dir: number, caster: Box | null, cell: number): Shape {
  const cells = area.size_ft / FEET_PER_CELL
  const kind = SHAPES[area.shape]
  if (kind === 'circle') {
    if (area.shape === 'emanation' && caster) {
      return { kind, x: caster.x, y: caster.y, size: Math.max(caster.width, caster.height) / 2 + cells * cell, dir: 0, width: 0 }
    }
    return { kind, x: p.x, y: p.y, size: (cells + 0.5) * cell, dir: 0, width: 0 }
  }
  if (kind === 'square') return { kind, x: p.x, y: p.y, size: (cells * cell) / 2, dir: 0, width: 0 }
  const width = kind === 'line' ? ((area.width_ft ?? FEET_PER_CELL) / FEET_PER_CELL) * cell : 0
  return { kind, x: p.x, y: p.y, size: cells * cell, dir, width }
}

/** Where a cone or line leaves the caster's space, in the direction `dir`. */
export function edgePoint(caster: Box, dir: number): Point {
  const c = Math.cos(dir)
  const s = Math.sin(dir)
  const t = Math.min(Math.abs(c) > EPS ? caster.width / 2 / Math.abs(c) : Infinity, Math.abs(s) > EPS ? caster.height / 2 / Math.abs(s) : Infinity)
  return { x: caster.x + c * t, y: caster.y + s * t }
}

/** Centre of a cube of `n` cells next to the caster, on the side nearest the cursor. */
export function squareNextTo(caster: Box, n: number, cursor: Point, cell: number): Point {
  const [x0, y0, x1, y1] = bounds(caster, cell)
  let best: Point = { x: cursor.x, y: cursor.y }
  let bestD = Infinity
  for (let l = x0 - n; l <= x1 + 1; l++) {
    for (let t = y0 - n; t <= y1 + 1; t++) {
      if (l <= x1 && l + n - 1 >= x0 && t <= y1 && t + n - 1 >= y0) continue
      const c = { x: (l + n / 2) * cell, y: (t + n / 2) * cell }
      const d = Math.hypot(c.x - cursor.x, c.y - cursor.y)
      if (d < bestD) [best, bestD] = [c, d]
    }
  }
  return best
}

/** Centre of a cube of `n` cells on the grid: a cell centre (odd side) or a grid corner (even). */
export function snapSquare(page: Page, p: Point, n: number): Point {
  if (page.grid_type === 'none') return p
  const s = page.grid_size
  if (n % 2) return { x: Math.floor(p.x / s) * s + s / 2, y: Math.floor(p.y / s) * s + s / 2 }
  return { x: Math.round(p.x / s) * s, y: Math.round(p.y / s) * s }
}

/** Origin of a cone or line: the nearest cell corner, edge middle or centre. */
export function snapHalf(page: Page, p: Point): Point {
  if (page.grid_type === 'none') return p
  const h = page.grid_size / 2
  return { x: Math.round(p.x / h) * h, y: Math.round(p.y / h) * h }
}

/** The area of a template object (direction from its rotation). */
export function templateShape(o: MapObject): Shape {
  const p = o.props
  const kind: AreaKind = p.shape === 'square' || p.shape === 'cone' || p.shape === 'line' ? p.shape : 'circle'
  return { kind, x: o.x, y: o.y, size: p.size ?? 0, dir: (o.rotation * Math.PI) / 180, width: p.width ?? 70 }
}

/** Trace the outline of an area (fill and stroke it afterwards). */
export function traceArea(g: Graphics, s: Shape): Graphics {
  const c = Math.cos(s.dir)
  const n = Math.sin(s.dir)
  const at = (along: number, across: number): [number, number] => [s.x + along * c - across * n, s.y + along * n + across * c]
  switch (s.kind) {
    case 'circle':
      return g.circle(s.x, s.y, s.size)
    case 'square':
      return g.rect(s.x - s.size, s.y - s.size, s.size * 2, s.size * 2)
    case 'line':
      return g.poly([...at(0, -s.width / 2), ...at(s.size, -s.width / 2), ...at(s.size, s.width / 2), ...at(0, s.width / 2)])
    case 'cone':
      // A triangle: the width at the far end equals the length, as `contains` counts it.
      return g.poly([s.x, s.y, ...at(s.size, -s.size / 2), ...at(s.size, s.size / 2)])
  }
}
