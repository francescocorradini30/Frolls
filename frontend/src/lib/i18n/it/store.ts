import type { store as en } from '../en/store'

export const store: typeof en = {
  'store.savedHomebrew': 'Salvato tra gli homebrew',
  'store.onlyGmAwards': 'Solo il GM assegna i premi',
  'store.selectFirst': 'Prima seleziona i token',
  'store.clickTarget': 'Prima clicca un bersaglio',
  'store.catalogFailed': 'Impossibile caricare classi e specie',
  'store.spellArea': (p) => `${p.name}: ${p.shape} di ${p.size} ft, scegli i bersagli`,
  'store.useOn': (p) => `${p.name}: clicca la creatura (Invio = te stesso)`,
  'store.newHandout': 'Nuova dispensa',
}
