// Conditions as data, mirror of expand() and speed() in backend/app/rules5e/conditions.py
// and modifiers.py: the table comes from the server in the welcome, so a condition changed
// there changes the client too. Keep the two in sync.
import type { ConditionDef, Effect, Modifier } from '../net/protocol'

/** The statuses with every condition they include, without those one of them makes the
 *  creature immune to (Petrified: Poisoned). */
export function expand(statuses: string[], table: ConditionDef[]): string[] {
  const byKey = new Map(table.map((d) => [d.key, d]))
  const out: string[] = []
  const add = (key: string, depth = 0) => {
    if (out.includes(key) || depth > 5) return
    out.push(key)
    for (const k of byKey.get(key)?.implies ?? []) add(k, depth + 1)
  }
  for (const s of [...statuses].sort()) add(s)
  const immune = new Set(
    out.flatMap((k) =>
      (byKey.get(k)?.modifiers ?? []).filter((m) => m.kind === 'condition_immunity').flatMap((m) => m.types.map((t) => t.toLowerCase())),
    ),
  )
  return out.filter((k) => !immune.has(k))
}

/** Every modifier of a creature: its conditions (Exhaustion by level) and its effects. */
export function modifiersOf(statuses: string[], effects: Effect[], exhaustion: number, table: ConditionDef[]): Modifier[] {
  const byKey = new Map(table.map((d) => [d.key, d]))
  const out: Modifier[] = expand(statuses, table).flatMap((k) => byKey.get(k)?.modifiers ?? [])
  if (exhaustion > 0) out.push(...(byKey.get('exhaustion')?.per_level ?? []).map((m) => ({ ...m, value: m.value * exhaustion })))
  for (const e of effects) out.push(...(e.modifiers ?? []))
  return out
}

/** Walking speed after the modifiers: a set speed (the lowest) wins over bonuses; then the
 *  multipliers (halved: 50 %). */
export function speed(base: number, mods: Modifier[]): number {
  const sets = mods.filter((m) => m.kind === 'speed_set').map((m) => m.value)
  let out = sets.length
    ? Math.max(0, Math.min(...sets))
    : Math.max(0, base + mods.filter((m) => m.kind === 'speed_bonus').reduce((a, m) => a + m.value, 0))
  for (const m of mods) if (m.kind === 'speed_mult') out = Math.floor((out * Math.max(0, m.value)) / 100)
  return out
}
