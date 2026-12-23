// Every action with a name, for the ? shortcuts list and the Ctrl+K palette. The keys are
// handled where they live (App, Engine, ActionBar, PromptTray); here they are only listed.
import { store } from './state/game.svelte'
import { ui } from './state/ui.svelte'
import { t } from './i18n/index.svelte'

export type CommandGroup = 'Panels' | 'Map' | 'Tools' | 'Combat' | 'GM' | 'Help'

export interface Command {
  id: string
  label: string
  group: CommandGroup
  keys?: string
  when?: () => boolean
  run?: () => void
}

/** The group's name in the current language. */
export function groupLabel(g: CommandGroup): string {
  const labels: Record<CommandGroup, string> = {
    Map: t('cmd.group.map'), Tools: t('cmd.group.tools'), Combat: t('cmd.group.combat'),
    GM: t('cmd.group.gm'), Panels: t('cmd.group.panels'), Help: t('cmd.group.help'),
  }
  return labels[g]
}

const gm = () => store.isGm
const selectedTokens = () => store.selection.filter((id) => store.objects.get(id)?.kind === 'token')

export function commands(): Command[] {
  const mine = store.characters.find((c) => c.player_id === store.me?.id && !c.archived)
  return [
    { id: 'palette', label: t('cmd.palette'), group: 'Help', keys: 'Ctrl+K', run: () => (ui.paletteOpen = true) },
    { id: 'shortcuts', label: t('cmd.shortcuts'), group: 'Help', keys: '?', run: () => (ui.shortcutsOpen = true) },
    { id: 'credits', label: t('cmd.credits'), group: 'Help', run: () => (ui.creditsOpen = true) },

    { id: 'tab-chat', label: t('cmd.tab-chat'), group: 'Panels', keys: 'Alt+1', run: () => ui.openTab('chat') },
    { id: 'tab-journal', label: t('cmd.tab-journal'), group: 'Panels', keys: 'Alt+2', run: () => ui.openTab('journal') },
    { id: 'tab-compendium', label: t('cmd.tab-compendium'), group: 'Panels', keys: 'Alt+3', run: () => ui.openTab('compendium') },
    { id: 'tab-macros', label: t('cmd.tab-macros'), group: 'Panels', keys: 'Alt+4', run: () => ui.openTab('tools', 'macros') },
    { id: 'tab-collections', label: t('cmd.tab-collections'), group: 'Panels', run: () => ui.openTab('tools', 'collections') },
    { id: 'tab-library', label: t('cmd.tab-library'), group: 'Panels', run: () => ui.openTab('tools', 'library') },
    { id: 'tab-table', label: t('cmd.tab-table'), group: 'Panels', keys: 'G · Alt+5', when: gm, run: () => ui.openTab('table') },
    { id: 'tab-settings', label: t('cmd.tab-settings'), group: 'Panels', keys: store.isGm ? 'Alt+6' : 'Alt+5', run: () => ui.openTab('settings', 'me') },
    { id: 'tab-rules', label: t('cmd.tab-rules'), group: 'Panels', run: () => ui.openTab('settings', 'rules') },
    { id: 'tab-players', label: t('cmd.tab-players'), group: 'Panels', run: () => ui.openTab('settings', 'players') },
    { id: 'tab-page', label: t('cmd.tab-page'), group: 'Panels', when: gm, run: () => ui.openTab('settings', 'page') },
    { id: 'tab-history', label: t('cmd.tab-history'), group: 'Panels', when: gm, run: () => ui.openTab('settings', 'history') },
    { id: 'my-sheet', label: t('cmd.my-sheet'), group: 'Panels', when: () => !!mine, run: () => mine && (store.openCharacterId = mine.id) },
    { id: 'tracker', label: t('cmd.tracker'), group: 'Panels', run: () => (ui.trackerOpen = !ui.trackerOpen) },

    { id: 'tool-select', label: t('cmd.tool-select'), group: 'Tools', keys: 'V', run: () => (store.tool = 'select') },
    { id: 'tool-ruler', label: t('cmd.tool-ruler'), group: 'Tools', keys: 'R', run: () => (store.tool = 'ruler') },
    { id: 'tool-draw', label: t('cmd.tool-draw'), group: 'Tools', keys: 'D', run: () => (store.tool = 'draw-free') },
    { id: 'tool-text', label: t('cmd.tool-text'), group: 'Tools', keys: 'T', run: () => (store.tool = 'text') },
    { id: 'tool-eraser', label: t('cmd.tool-eraser'), group: 'Tools', keys: 'E', run: () => (store.tool = 'eraser') },

    { id: 'undo', label: t('cmd.undo'), group: 'Map', keys: 'Ctrl+Z', run: () => store.undo() },
    { id: 'redo', label: t('cmd.redo'), group: 'Map', keys: 'Ctrl+Y', run: () => store.redo() },
    { id: 'copy', label: t('cmd.copy'), group: 'Map', keys: 'Ctrl+C · Ctrl+V · Ctrl+D' },
    { id: 'select-all', label: t('cmd.select-all'), group: 'Map', keys: 'Ctrl+A' },
    { id: 'delete', label: t('cmd.delete'), group: 'Map', keys: t('cmd.keys.delete') },
    { id: 'nudge', label: t('cmd.nudge'), group: 'Map', keys: t('cmd.keys.nudge') },
    { id: 'pan', label: t('cmd.pan'), group: 'Map', keys: t('cmd.keys.pan') },
    { id: 'zoom', label: t('cmd.zoom'), group: 'Map', keys: t('cmd.keys.zoom') },
    { id: 'nosnap', label: t('cmd.nosnap'), group: 'Map', keys: t('cmd.keys.nosnap') },
    { id: 'waypoint', label: t('cmd.waypoint'), group: 'Map', keys: t('cmd.keys.waypoint') },
    { id: 'ping', label: t('cmd.ping'), group: 'Map', keys: t('cmd.keys.ping') },

    { id: 'actions', label: t('cmd.actions'), group: 'Combat', keys: '1 … 9' },
    { id: 'target-keys', label: t('cmd.target-keys'), group: 'Combat', keys: t('cmd.keys.target-keys') },
    { id: 'save-keys', label: t('cmd.save-keys'), group: 'Combat', keys: t('cmd.keys.save-keys') },
    { id: 'end-turn', label: t('cmd.end-turn'), group: 'Combat', keys: t('cmd.keys.end-turn') },
    { id: 'start-combat', label: t('cmd.start-combat'), group: 'GM', when: gm,
      run: () => store.send({ type: 'combat.start', token_ids: selectedTokens() }) },
    { id: 'prev-turn', label: t('turn.backShort'), group: 'GM', when: gm, run: () => store.send({ type: 'turn.back' }) },
    { id: 'next-turn', label: t('cmd.next-turn'), group: 'GM', when: gm, run: () => store.send({ type: 'turn.next' }) },
    { id: 'end-combat', label: t('cmd.end-combat'), group: 'GM', when: gm, run: () => store.send({ type: 'combat.end' }) },
    { id: 'request-roll', label: t('cmd.request-roll'), group: 'GM', keys: t('cmd.keys.request-roll'),
      when: gm, run: () => {
        if (selectedTokens().length) store.rollRequestFor = selectedTokens()
        else store.toast(t('cmd.selectFirst'))
      } },
    { id: 'show', label: t('cmd.show'), group: 'GM', keys: t('cmd.keys.show'), when: gm,
      run: () => {
        const o = store.selection.length === 1 ? store.objects.get(store.selection[0]) : undefined
        if (o?.props.image) store.showToPlayers({ image: o.props.image, title: o.props.name ?? '' })
      } },
    { id: 'pause', label: t('cmd.pause'), group: 'GM', keys: t('cmd.keys.pause'), when: gm,
      run: () => store.send({ type: 'game.pause', paused: !store.paused }) },
    { id: 'award', label: t('cmd.award'), group: 'GM', when: gm, run: () => (store.awardFor = { characterIds: [], xp: 0 }) },
    { id: 'handout', label: t('cmd.handout'), group: 'GM', when: gm, run: () => (store.openHandoutId = store.createHandout()) },
  ]
}
