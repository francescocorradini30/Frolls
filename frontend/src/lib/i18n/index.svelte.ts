// Interface language. Every visible text goes through `t(key, params)`; the catalogs hold whole
// sentences (with placeholders), never pieces glued together, because word order changes
// between languages. English is the source: `it.ts` must have exactly the same keys and params,
// and the type checker enforces it.
import { en, type Catalog } from './en'
import { it } from './it'

export type Locale = 'en' | 'it'

export const LOCALES: { value: Locale; label: string }[] = [
  { value: 'en', label: 'English' },
  { value: 'it', label: 'Italiano' },
]

const CATALOGS: Record<Locale, Catalog> = { en, it }
const KEY = 'frolls.locale'

type Key = keyof Catalog
type Params<K extends Key> = Catalog[K] extends (p: infer P) => string ? [params: P] : []

function initial(): Locale {
  try {
    const saved = localStorage.getItem(KEY)
    if (saved === 'en' || saved === 'it') return saved
  } catch {
    // Storage blocked: fall back to the browser language.
  }
  return typeof navigator !== 'undefined' && navigator.language?.toLowerCase().startsWith('it') ? 'it' : 'en'
}

const state = $state({ locale: initial() })

export const i18n = {
  get locale(): Locale {
    return state.locale
  },
  set locale(value: Locale) {
    state.locale = value
    try {
      localStorage.setItem(KEY, value)
    } catch {
      // Not remembered: the choice still applies to this page.
    }
    if (typeof document !== 'undefined') document.documentElement.lang = value
  },
}

if (typeof document !== 'undefined') document.documentElement.lang = state.locale

/** The text for `key` in the current language. */
export function t<K extends Key>(key: K, ...args: Params<K>): string {
  const msg = CATALOGS[state.locale][key] as string | ((p: unknown) => string)
  return typeof msg === 'function' ? msg(args[0]) : msg
}

/** A number written the local way ("1.5" in English, "1,5" in Italian). */
export function num(value: number, digits = 2): string {
  return value.toLocaleString(state.locale, { maximumFractionDigits: digits })
}

/** "Small or Medium" / "Piccola o Media": items joined the local way. */
export function orList(items: string[]): string {
  return new Intl.ListFormat(state.locale, { type: 'disjunction' }).format(items)
}

/** Keys of texts without values, for tables of labels. */
export type PlainKey = { [K in Key]: Catalog[K] extends string ? K : never }[Key]

const ABILITIES = ['str', 'dex', 'con', 'int', 'wis', 'cha'] as const

/** "Strength" / "Forza" for an ability key; unknown keys come back as they are. */
export function abilityName(key: string): string {
  return (ABILITIES as readonly string[]).includes(key) ? t(`ability.${key as (typeof ABILITIES)[number]}`) : key
}

/** "STR" / "FOR" for an ability key. */
export function abilityShort(key: string): string {
  return (ABILITIES as readonly string[]).includes(key) ? t(`abilityShort.${key as (typeof ABILITIES)[number]}`) : key.toUpperCase()
}

/** The text for a key built at run time (status ids, option keys…), or undefined if the catalog lacks it. */
export function lookup(key: string): string | undefined {
  const msg = (CATALOGS[state.locale] as Record<string, unknown>)[key]
  return typeof msg === 'string' ? msg : undefined
}

/** "HP" / "PF" for a token bar key. */
export function barLabel(key: string): string {
  return lookup(`bar.${key}`) ?? key
}

/** Skill keys in sheet order; mirror of SKILL_LABELS in backend/app/game/server/base.py. */
export const SKILLS = ['acrobatics', 'animal_handling', 'arcana', 'athletics', 'deception', 'history', 'insight', 'intimidation', 'investigation', 'medicine', 'nature', 'perception', 'performance', 'persuasion', 'religion', 'sleight_of_hand', 'stealth', 'survival']

/** "Stealth" / "Furtività" for a skill key. */
export function skillName(key: string): string {
  return lookup(`skill.${key}`) ?? key
}

/** "Medium" / "Media" for a creature size key. */
export function sizeName(key: string): string {
  return lookup(`size.${key}`) ?? key.charAt(0).toUpperCase() + key.slice(1)
}

/** "Sap" / "Fiaccare" for a weapon mastery property ("Sap" or "sap"). */
export function masteryName(name: string): string {
  return lookup(`mastery.${name.toLowerCase()}`) ?? name
}

/** "fire" / "fuoco" for a damage type key; other text comes back as it is. */
export function damageType(key: string | null | undefined): string {
  return key ? (lookup(`damage.${key}`) ?? key) : ''
}
