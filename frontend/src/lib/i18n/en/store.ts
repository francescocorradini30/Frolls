export const store = {
  'store.savedHomebrew': 'Saved to homebrew',
  'store.onlyGmAwards': 'Only the GM hands out rewards',
  'store.selectFirst': 'Select the tokens first',
  'store.clickTarget': 'Click a target first',
  'store.catalogFailed': 'Could not load the classes and species',
  'store.spellArea': (p: { name: string; size: number; shape: string }) => `${p.name}: ${p.size} ft ${p.shape}, pick the targets`,
  'store.useOn': (p: { name: string }) => `${p.name}: click the creature (Enter = yourself)`,
  'store.newHandout': 'New handout',
}
