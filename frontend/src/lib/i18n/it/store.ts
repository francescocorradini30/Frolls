import type { store as en } from '../en/store'

export const store: typeof en = {
  'store.savedHomebrew': 'Salvato tra gli homebrew',
  'store.onlyGmAwards': 'Solo il GM assegna i premi',
  'store.selectFirst': 'Prima seleziona i token',
  'store.clickTarget': 'Prima clicca un bersaglio',
  'store.catalogFailed': 'Impossibile caricare classi e razze',
  'store.useOn': (p) => `${p.name}: clicca la creatura (Invio = te stesso)`,
  'store.howMany': (p) => `${p.name}: quanti punti?`,
  'store.pickAbility': (p) => `${p.name}: scegli una caratteristica`,
  'store.pickDamageType': (p) => `${p.name}: scegli un tipo di danno`,
  'store.newHandout': 'Nuova dispensa',
}
