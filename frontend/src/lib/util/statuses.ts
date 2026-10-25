/** Token status markers. Ids are stored on tokens; labels come from the i18n catalog (status.<id>). */
import { lookup } from '../i18n/index.svelte'

const MARKERS: { id: string; icon: string }[] = [
  { id: 'dead', icon: '💀' },
  { id: 'blinded', icon: '🙈' },
  { id: 'charmed', icon: '💘' },
  { id: 'deafened', icon: '🙉' },
  { id: 'frightened', icon: '😱' },
  { id: 'grappled', icon: '🤼' },
  { id: 'incapacitated', icon: '💫' },
  { id: 'invisible', icon: '👻' },
  { id: 'paralyzed', icon: '⚡' },
  { id: 'petrified', icon: '🗿' },
  { id: 'poisoned', icon: '🤢' },
  { id: 'prone', icon: '🛌' },
  { id: 'restrained', icon: '⛓️' },
  { id: 'stunned', icon: '😵' },
  { id: 'unconscious', icon: '💤' },
  { id: 'concentrating', icon: '🧠' },
  { id: 'bleeding', icon: '🩸' },
  { id: 'burning', icon: '🔥' },
  { id: 'frozen', icon: '❄️' },
  { id: 'hasted', icon: '💨' },
  { id: 'blessed', icon: '✨' },
  { id: 'cursed', icon: '🕸️' },
  { id: 'shield', icon: '🛡️' },
  { id: 'flying', icon: '🪽' },
  { id: 'target', icon: '🎯' },
]

/** A status label in the current language. */
export function statusLabel(id: string): string {
  return lookup(`status.${id}`) ?? id
}

export const STATUSES: { id: string; icon: string; readonly label: string }[] = MARKERS.map((m) => ({
  ...m,
  get label() {
    return statusLabel(m.id)
  },
}))

export const STATUS_ICON = new Map(STATUSES.map((s) => [s.id, s.icon]))
