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
  'store.metamagicFor': (p) => `${p.name}: usare la Metamagia?`,
  'store.noMetamagic': 'Nessuna Metamagia',
  'store.metamagicOption': (p) => `${p.name} (${p.n} punti stregoneria)`,
  'store.pickSlot': (p) => `${p.name}: slot di quale livello?`,
  'store.slotLevel': (p) => `Livello ${p.n} (${p.left} rimasti)`,
  'store.noSlotFor': (p) => `${p.name}: nessuno slot utilizzabile`,
  'store.pickForm': (p) => `${p.name}: quale forma?`,
  'store.formOption': (p) => `${p.name} (GS ${p.cr})`,
  'store.noForms': (p) => `${p.name}: nessuna forma disponibile a questo livello`,
  'store.newHandout': 'Nuova dispensa',
}
