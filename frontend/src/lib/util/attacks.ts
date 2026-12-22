import type { AttackTweak, Sheet, SheetAttack } from '../net/protocol'

/** What a player may change on an attack the sheet makes from the inventory (a weapon). */
export const TWEAK_FIELDS = ['name', 'bonus', 'damage', 'damage_type', 'extra_damage', 'notes'] as const

/** Change an attack on a sheet draft: a hand-made attack directly, one from the inventory
 * through `overrides.attacks` (the server rebuilds it from the weapon, then applies them). */
export function changeAttack(s: Sheet, id: string, change: (a: SheetAttack) => void): void {
  const a = s.attacks.find((x) => x.id === id)
  if (!a) return
  if (!a.source) return change(a)
  const before = structuredClone(a)
  change(a)
  const tweak: AttackTweak = { ...(s.overrides.attacks?.[id] ?? {}) }
  for (const f of TWEAK_FIELDS) {
    if (JSON.stringify(before[f]) !== JSON.stringify(a[f])) (tweak as Record<string, unknown>)[f] = a[f]
  }
  s.overrides.attacks = { ...(s.overrides.attacks ?? {}), [id]: tweak }
}

/** Back to the attack the weapon gives. */
export function resetAttack(s: Sheet, id: string): void {
  if (!s.overrides.attacks?.[id]) return
  const rest = { ...s.overrides.attacks }
  delete rest[id]
  s.overrides.attacks = rest
}

export const isTweaked = (s: Sheet, id: string): boolean => !!s.overrides.attacks?.[id]
