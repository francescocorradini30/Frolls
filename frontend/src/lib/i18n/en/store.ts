export const store = {
  'store.savedHomebrew': 'Saved to homebrew',
  'store.onlyGmAwards': 'Only the GM hands out rewards',
  'store.selectFirst': 'Select the tokens first',
  'store.clickTarget': 'Click a target first',
  'store.catalogFailed': 'Could not load the classes and species',
  'store.useOn': (p: { name: string }) => `${p.name}: click the creature (Enter = yourself)`,
  'store.howMany': (p: { name: string }) => `${p.name}: how many points?`,
  'store.pickAbility': (p: { name: string }) => `${p.name}: choose an ability`,
  'store.pickDamageType': (p: { name: string }) => `${p.name}: choose a damage type`,
  'store.newHandout': 'New handout',
}
