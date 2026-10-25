// Every action with a name, for the ? shortcuts list and the Ctrl+K palette. The keys are
// handled where they live (App, Engine, ActionBar, PromptTray); here they are only listed.
import { store } from './state/game.svelte'
import { ui } from './state/ui.svelte'

export type CommandGroup = 'Panels' | 'Map' | 'Tools' | 'Combat' | 'GM' | 'Help'

export interface Command {
  id: string
  label: string
  group: CommandGroup
  keys?: string
  when?: () => boolean
  run?: () => void
}

const gm = () => store.isGm
const selectedTokens = () => store.selection.filter((id) => store.objects.get(id)?.kind === 'token')

export function commands(): Command[] {
  const mine = store.characters.find((c) => c.player_id === store.me?.id && !c.archived)
  return [
    { id: 'palette', label: 'Command palette', group: 'Help', keys: 'Ctrl+K', run: () => (ui.paletteOpen = true) },
    { id: 'shortcuts', label: 'Keyboard shortcuts', group: 'Help', keys: '?', run: () => (ui.shortcutsOpen = true) },
    { id: 'credits', label: 'Credits and licences', group: 'Help', run: () => (ui.creditsOpen = true) },

    { id: 'tab-chat', label: 'Chat', group: 'Panels', keys: 'Alt+1', run: () => ui.openTab('chat') },
    { id: 'tab-journal', label: 'Journal', group: 'Panels', keys: 'Alt+2', run: () => ui.openTab('journal') },
    { id: 'tab-compendium', label: 'Compendium', group: 'Panels', keys: 'Alt+3', run: () => ui.openTab('compendium') },
    { id: 'tab-macros', label: 'Macros', group: 'Panels', keys: 'Alt+4', run: () => ui.openTab('tools', 'macros') },
    { id: 'tab-collections', label: 'Tables and card decks', group: 'Panels', run: () => ui.openTab('tools', 'collections') },
    { id: 'tab-library', label: 'Art library', group: 'Panels', run: () => ui.openTab('tools', 'library') },
    { id: 'tab-table', label: 'Table: party and encounters', group: 'Panels', keys: 'G · Alt+5', when: gm, run: () => ui.openTab('table') },
    { id: 'tab-settings', label: 'My settings', group: 'Panels', keys: store.isGm ? 'Alt+6' : 'Alt+5', run: () => ui.openTab('settings', 'me') },
    { id: 'tab-rules', label: 'Game rules and house rules', group: 'Panels', run: () => ui.openTab('settings', 'rules') },
    { id: 'tab-players', label: 'Players', group: 'Panels', run: () => ui.openTab('settings', 'players') },
    { id: 'tab-page', label: 'Page settings', group: 'Panels', when: gm, run: () => ui.openTab('settings', 'page') },
    { id: 'tab-history', label: 'History', group: 'Panels', when: gm, run: () => ui.openTab('settings', 'history') },
    { id: 'my-sheet', label: 'Open my character sheet', group: 'Panels', when: () => !!mine, run: () => mine && (store.openCharacterId = mine.id) },
    { id: 'tracker', label: 'Turn order', group: 'Panels', run: () => (ui.trackerOpen = !ui.trackerOpen) },

    { id: 'tool-select', label: 'Select tool', group: 'Tools', keys: 'V', run: () => (store.tool = 'select') },
    { id: 'tool-ruler', label: 'Ruler', group: 'Tools', keys: 'R', run: () => (store.tool = 'ruler') },
    { id: 'tool-draw', label: 'Draw freehand', group: 'Tools', keys: 'D', run: () => (store.tool = 'draw-free') },
    { id: 'tool-text', label: 'Text', group: 'Tools', keys: 'T', run: () => (store.tool = 'text') },
    { id: 'tool-eraser', label: 'Eraser', group: 'Tools', keys: 'E', run: () => (store.tool = 'eraser') },

    { id: 'undo', label: 'Undo', group: 'Map', keys: 'Ctrl+Z', run: () => store.undo() },
    { id: 'redo', label: 'Redo', group: 'Map', keys: 'Ctrl+Y', run: () => store.redo() },
    { id: 'copy', label: 'Copy / paste / duplicate', group: 'Map', keys: 'Ctrl+C · Ctrl+V · Ctrl+D' },
    { id: 'select-all', label: 'Select all on the layer', group: 'Map', keys: 'Ctrl+A' },
    { id: 'delete', label: 'Delete selected', group: 'Map', keys: 'Delete' },
    { id: 'nudge', label: 'Move selected by a cell (Shift: by a pixel)', group: 'Map', keys: 'Arrows' },
    { id: 'pan', label: 'Pan the map', group: 'Map', keys: 'Right drag · Space+drag' },
    { id: 'zoom', label: 'Zoom', group: 'Map', keys: 'Ctrl+Wheel' },
    { id: 'nosnap', label: 'Drag without snapping', group: 'Map', keys: 'Alt+drag' },
    { id: 'waypoint', label: 'Waypoint while dragging or measuring', group: 'Map', keys: 'Space' },
    { id: 'ping', label: 'Ping (GM: Shift pulls everyone there)', group: 'Map', keys: 'Hold click' },

    { id: 'actions', label: 'Use action 1–9 of the selected token', group: 'Combat', keys: '1 … 9' },
    { id: 'target-keys', label: 'While targeting: advantage, disadvantage, cover, confirm', group: 'Combat', keys: 'A · D · C · Enter' },
    { id: 'save-keys', label: 'Roll the pending save or check (advantage, disadvantage)', group: 'Combat', keys: 'Enter · Shift+A · Shift+D' },
    { id: 'end-turn', label: 'End my turn', group: 'Combat', keys: 'Ctrl+Enter' },
    { id: 'start-combat', label: 'Start combat (selected tokens, or all on the page)', group: 'GM', when: gm,
      run: () => store.send({ type: 'combat.start', token_ids: selectedTokens() }) },
    { id: 'next-turn', label: 'Next turn', group: 'GM', when: gm, run: () => store.send({ type: 'turn.next' }) },
    { id: 'end-combat', label: 'End combat', group: 'GM', when: gm, run: () => store.send({ type: 'combat.end' }) },
    { id: 'request-roll', label: 'Request a roll from the selected tokens', group: 'GM', keys: 'Shift+G',
      when: gm, run: () => {
        if (selectedTokens().length) store.rollRequestFor = selectedTokens()
        else store.toast('Select the tokens that roll first')
      } },
    { id: 'show', label: 'Show the selected picture to players', group: 'GM', keys: 'Shift+Z', when: gm,
      run: () => {
        const o = store.selection.length === 1 ? store.objects.get(store.selection[0]) : undefined
        if (o?.props.image) store.showToPlayers({ image: o.props.image, title: o.props.name ?? '' })
      } },
    { id: 'pause', label: 'Pause or resume the game', group: 'GM', keys: 'Ctrl+Shift+P', when: gm,
      run: () => store.send({ type: 'game.pause', paused: !store.paused }) },
    { id: 'award', label: 'Award XP, coins or items', group: 'GM', when: gm, run: () => (store.awardFor = { characterIds: [], xp: 0 }) },
    { id: 'handout', label: 'New handout', group: 'GM', when: gm, run: () => (store.openHandoutId = store.createHandout()) },
  ]
}
