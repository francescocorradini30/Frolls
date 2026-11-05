// Grid distances for the rules, mirror of backend/app/rules5e/geometry.py: a creature fills
// the cells under its token; distances are counted 5e-style (every diagonal one cell, 5 ft)
// between the closest cells, so adjacent creatures are 5 ft apart. Keep the two in sync.
import type { MapObject } from '../net/protocol'
import { num } from '../i18n/index.svelte'

export const FEET_PER_CELL = 5

type Box = Pick<MapObject, 'x' | 'y' | 'width' | 'height'>

export function bounds(b: Box, cell: number): [number, number, number, number] {
  const hw = Math.max(b.width, cell * 0.5) / 2
  const hh = Math.max(b.height, cell * 0.5) / 2
  const eps = cell * 0.01
  return [
    Math.floor((b.x - hw + eps) / cell),
    Math.floor((b.y - hh + eps) / cell),
    Math.floor((b.x + hw - eps) / cell),
    Math.floor((b.y + hh - eps) / cell),
  ]
}

/** Empty cells between two creatures (0 = adjacent or overlapping). */
export function gap(a: Box, b: Box, cell: number): number {
  const [ax0, ay0, ax1, ay1] = bounds(a, cell)
  const [bx0, by0, bx1, by1] = bounds(b, cell)
  const dx = Math.max(bx0 - ax1, ax0 - bx1, 0)
  const dy = Math.max(by0 - ay1, ay0 - by1, 0)
  return Math.max(dx, dy, 1) - 1
}

/** Feet between two creatures: 5 when adjacent. */
export function distanceFt(a: Box, b: Box, cell: number): number {
  return (gap(a, b, cell) + 1) * FEET_PER_CELL
}

/** Feet in the game's units: 5 ft = 1.5 m. */
export function feetLabel(feet: number, metric: boolean): string {
  return metric ? `${num(Number((feet * 0.3).toFixed(1)), 1)} m` : `${feet} ft`
}

/** Does the segment cross the rectangle [left, top, right, bottom]? Liang–Barsky. */
function hits(x0: number, y0: number, x1: number, y1: number, r: [number, number, number, number]): boolean {
  let lo = 0
  let hi = 1
  const dx = x1 - x0
  const dy = y1 - y0
  for (const [p, q] of [[-dx, x0 - r[0]], [dx, r[2] - x0], [-dy, y0 - r[1]], [dy, r[3] - y0]]) {
    if (Math.abs(p) < 1e-9) {
      if (q < 0) return false
      continue
    }
    const t = q / p
    if (p < 0) lo = Math.max(lo, t)
    else hi = Math.min(hi, t)
    if (lo > hi) return false
  }
  return true
}

/** Cover from creatures in the way (another creature gives half cover, +2 AC): the line
 *  between the two centres crosses another creature's cells, a tenth of a cell in. */
export function creatureCover(attacker: Box, target: Box, others: Box[], cell: number): 0 | 2 {
  const inset = cell * 0.1
  for (const o of others) {
    const [c0, r0, c1, r1] = bounds(o, cell)
    const rect: [number, number, number, number] = [c0 * cell + inset, r0 * cell + inset, (c1 + 1) * cell - inset, (r1 + 1) * cell - inset]
    if (hits(attacker.x, attacker.y, target.x, target.y, rect)) return 2
  }
  return 0
}
