<script lang="ts">
  import { t } from '../i18n/index.svelte'
  // Ctrl+K: run any command, open a character, search the compendium, or roll dice.
  import { commands, groupLabel, type Command } from '../commands'
  import { store } from '../state/game.svelte'
  import { ui } from '../state/ui.svelte'
  import Dialog from './ui/Dialog.svelte'

  const RECENT_KEY = 'frolls.recentCommands'
  const DICE = /^\s*(\d*d\d+|\d+)([\sdkhlx!+\-*/()\d<>=]*)$/i

  let query = $state('')
  let active = $state(0)

  function recent(): string[] {
    try {
      return JSON.parse(localStorage.getItem(RECENT_KEY) ?? '[]')
    } catch {
      return []
    }
  }

  /** Subsequence match: every typed letter in order; earlier, tighter matches score higher. */
  function score(text: string, q: string): number {
    const low = text.toLowerCase()
    if (low.startsWith(q)) return 1000 - low.length
    const at = low.indexOf(q)
    if (at >= 0) return 800 - at
    let i = 0
    let gaps = 0
    for (const ch of low) {
      if (ch === q[i]) i++
      else if (i) gaps++
      if (i === q.length) return 500 - gaps
    }
    return -1
  }

  const items = $derived.by<Command[]>(() => {
    const q = query.trim().toLowerCase()
    const all = commands().filter((c) => c.run && (!c.when || c.when()))
    if (!q) {
      const r = recent()
      return [...r.map((id) => all.find((c) => c.id === id)).filter((c): c is Command => !!c), ...all.filter((c) => !r.includes(c.id))].slice(0, 12)
    }
    const out: Command[] = []
    if (q.startsWith('/') || DICE.test(q)) out.push({ id: 'chat', label: t('palette.roll', { text: query.trim() }), group: 'Help', run: () => store.sendChat(query.trim()) })
    if (q.startsWith('m ') || q.startsWith('s ')) {
      const kind = q.startsWith('m ') ? 'monster' : 'spell'
      out.push({ id: 'compendium', label: kind === 'monster' ? t('palette.searchMonsters', { text: q.slice(2) }) : t('palette.searchSpells', { text: q.slice(2) }), group: 'Panels', run: () => {
        ui.openTab('compendium')
        store.searchCompendium(kind, q.slice(2), null, null)
      } })
    }
    const chars = store.characters
      .filter((c) => !c.archived && score(c.name, q) >= 0)
      .slice(0, 5)
      .map<Command>((c) => ({ id: `char-${c.id}`, label: t('palette.open', { name: c.name }), group: 'Panels', run: () => (store.openCharacterId = c.id) }))
    const ranked = all
      .map((c) => ({ c, s: score(c.label, q) }))
      .filter((x) => x.s >= 0)
      .sort((a, b) => b.s - a.s)
      .map((x) => x.c)
    return [...out, ...ranked, ...chars].slice(0, 14)
  })

  $effect(() => {
    void query
    active = 0
  })

  function run(c: Command | undefined) {
    if (!c?.run) return
    ui.paletteOpen = false
    if (!c.id.startsWith('char-') && c.id !== 'chat' && c.id !== 'compendium') {
      try {
        localStorage.setItem(RECENT_KEY, JSON.stringify([c.id, ...recent().filter((x) => x !== c.id)].slice(0, 5)))
      } catch {
        /* not remembered */
      }
    }
    c.run()
  }

  function onKey(e: KeyboardEvent) {
    if (e.key === 'ArrowDown') {
      e.preventDefault()
      active = Math.min(items.length - 1, active + 1)
    } else if (e.key === 'ArrowUp') {
      e.preventDefault()
      active = Math.max(0, active - 1)
    } else if (e.key === 'Enter') {
      e.preventDefault()
      run(items[active])
    }
  }
</script>

<Dialog title={t('palette.title')} size="md" hideTitle onClose={() => (ui.paletteOpen = false)}>
  <!-- svelte-ignore a11y_autofocus -->
  <input bind:value={query} autofocus placeholder={t('palette.placeholder')} aria-label={t('palette.command')} onkeydown={onKey} />
  <ul role="listbox" aria-label={t('palette.commands')}>
    {#each items as c, i (c.id)}
      <li role="option" aria-selected={i === active}>
        <button class:active={i === active} onmouseenter={() => (active = i)} onclick={() => run(c)}>
          <span class="group">{groupLabel(c.group)}</span>
          <span class="label">{c.label}</span>
          {#if c.keys}<kbd>{c.keys}</kbd>{/if}
        </button>
      </li>
    {:else}
      <li class="none">{t('palette.none')}</li>
    {/each}
  </ul>
</Dialog>

<style>
  input {
    width: 100%;
    font-size: 1rem;
    padding: 8px 10px;
  }
  ul {
    list-style: none;
    margin: 0;
    padding: 0;
    max-height: 50vh;
    overflow-y: auto;
  }
  li button {
    width: 100%;
    display: flex;
    align-items: center;
    gap: 10px;
    padding: 6px 8px;
    border: none;
    border-radius: 6px;
    background: none;
    color: var(--text);
    text-align: left;
    cursor: pointer;
    font: inherit;
  }
  li button.active {
    background: var(--surface-3);
  }
  .group {
    width: 56px;
    font-size: 0.7rem;
    color: var(--text-muted);
    text-transform: uppercase;
  }
  .label {
    flex: 1;
  }
  kbd {
    font-family: ui-monospace, monospace;
    font-size: 0.7rem;
    padding: 0 6px;
    border-radius: 4px;
    border: 1px solid var(--border);
    color: var(--text-muted);
  }
  .none {
    padding: 8px;
    color: var(--text-muted);
  }
</style>
