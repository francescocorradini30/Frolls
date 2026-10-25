/** Mirror of PRESETS in backend/app/rules5e/effects.py: what the effect dialog offers. Spell names stay as in
 * the SRD compendium; conditions, actions and notes come from the i18n catalog. */
import { lookup } from '../i18n/index.svelte'

const PRESETS: { key: string; label: string; concentration: boolean; save: boolean }[] = [
  { key: 'bless', label: 'Bless', concentration: true, save: false },
  { key: 'bane', label: 'Bane', concentration: true, save: false },
  { key: 'guidance', label: 'Guidance', concentration: true, save: false },
  { key: 'resistance', label: 'Resistance', concentration: true, save: false },
  { key: 'shield_of_faith', label: 'Shield of Faith', concentration: true, save: false },
  { key: 'haste', label: 'Haste', concentration: true, save: false },
  { key: 'slow', label: 'Slow', concentration: true, save: true },
  { key: 'hold_person', label: 'Hold Person', concentration: true, save: true },
  { key: 'faerie_fire', label: 'Faerie Fire', concentration: true, save: false },
  { key: 'invisibility', label: 'Invisibility', concentration: true, save: false },
  { key: 'shield', label: 'Shield', concentration: false, save: false },
  { key: 'dodge', label: 'Dodge', concentration: false, save: false },
  { key: 'help', label: 'Help', concentration: false, save: false },
  { key: 'frightened', label: 'Frightened', concentration: false, save: true },
  { key: 'grappled', label: 'Grappled', concentration: false, save: false },
]

export const EFFECT_PRESETS: { key: string; readonly label: string; concentration: boolean; save: boolean; readonly note: string }[] =
  PRESETS.map((p) => ({
    ...p,
    get label() {
      return lookup(`effectPreset.${p.key}`) ?? p.label
    },
    get note() {
      return lookup(`effectNote.${p.key}`) ?? ''
    },
  }))
