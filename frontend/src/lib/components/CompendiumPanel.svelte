<script lang="ts">
  import { abilityShort, sizeName, t } from '../i18n/index.svelte'
  import type { CompendiumKind, DefKind } from '../net/protocol'
  import { store } from '../state/game.svelte'
  import { feetLabel } from '../canvas/rules'
  import { ui } from '../state/ui.svelte'
  import { minimd } from '../util/minimd'

  // Statblock sections, in the order of the SRD.
  const COSTS = [
    ['action', 'sb.actions'],
    ['bonus', 'sb.bonusActions'],
    ['reaction', 'sb.reactions'],
    ['legendary', 'sb.legendary'],
  ] as const

  const CRS = ['0', '1/8', '1/4', '1/2', ...Array.from({ length: 30 }, (_, i) => String(i + 1))]

  // Monsters are the GM's; players start on spells.
  let kind = $state<CompendiumKind | 'homebrew'>(store.isGm ? 'monster' : 'spell')
  let query = $state('')
  let cr = $state('')
  let level = $state('')
  let addTo = $state('')
  let timer: ReturnType<typeof setTimeout> | undefined

  // Search on the server as you type (a short pause first).
  $effect(() => {
    const args = [kind, query, cr, level] as const
    clearTimeout(timer)
    if (args[0] === 'homebrew') return
    timer = setTimeout(() => {
      if (args[0] === 'homebrew') return
      store.searchCompendium(args[0], args[1], args[0] === 'monster' && args[2] ? args[2] : null,
        args[0] === 'spell' && args[3] !== '' ? Number(args[3]) : null)
    }, 180)
  })

  const entry = $derived(store.compendiumEntry)
  // Characters with a 5e sheet I may change: where a spell can go.
  const sheets = $derived(store.characters.filter((c) => c.sheet && store.canEditCharacter(c)))

  const ICON = { item: '🎒', spell: '✨', monster: '🐉', effect: '🌀', feature: '⚑', condition: '🩹', subclass: '🎓', species: '🧝', background: '📜', feat: '⭐' } as const
  // How much Frolls resolves of a spell (spell audit).
  const AUTO = { full: '●', partial: '◐', manual: '○', narrative: '¶' } as const

  function choose(k: CompendiumKind | 'homebrew') {
    kind = k
    store.compendiumEntry = null
  }

  function drag(e: DragEvent, key: string) {
    e.dataTransfer?.setData('application/x-frolls-monster', key)
    e.dataTransfer!.effectAllowed = 'copy'
  }

  const mod = (score: number) => {
    const m = Math.floor((score - 10) / 2)
    return m >= 0 ? `+${m}` : `${m}`
  }
</script>

<div class="compendium">
  <div class="seg" role="tablist">
    {#if store.isGm}<button class:on={kind === 'monster'} role="tab" aria-selected={kind === 'monster'} onclick={() => choose('monster')}>{t('comp.monsters')}</button>{/if}
    <button class:on={kind === 'spell'} role="tab" aria-selected={kind === 'spell'} onclick={() => choose('spell')}>{t('play.spells')}</button>
    {#if store.isGm}<button class:on={kind === 'homebrew'} role="tab" aria-selected={kind === 'homebrew'} onclick={() => choose('homebrew')}>🏠 {t('inv.homebrew')}</button>{/if}
  </div>

  {#if entry}
    <div class="entry">
      <button class="link" onclick={() => (store.compendiumEntry = null)}>← {t('comp.results')}</button>
      <h3>{entry.name}</h3>
      {#if entry.sheet}
        {@const s = entry.sheet}
        <p class="muted">{entry.size ? sizeName(entry.size) : ''} {entry.type} · {t('enc.cr', { cr: entry.cr ?? '' })}</p>
        <div class="line">{t('gm.ac')} <b>{s.ac}</b> · {t('gm.hp')} <b>{s.hp.max}</b> · {t('gm.speedTitle')} <b>{feetLabel(s.speed, store.measurement === 'metric')}</b></div>
        <div class="scores">
          {#each Object.entries(s.abilities) as [k, v] (k)}<span><small>{abilityShort(k)}</small>{v} ({mod(v)})</span>{/each}
        </div>
        {#each s.features ?? [] as f (f.id)}<div class="text md"><b>{f.name}.</b> {@html minimd(f.text)}</div>{/each}
        {#each COSTS as [cost, title] (cost)}
          {@const list = (s.attacks ?? []).filter((a) => (a.cost ?? 'action') === cost)}
          {#if list.length || (cost === 'action' && s.multiattack_note)}
            <h5>{t(title)}</h5>
            {#if cost === 'action' && s.multiattack_note}<p class="text"><b>{t('sb.multiattack')}</b> {s.multiattack_note}</p>{/if}
            {#each list as a (a.id)}<p class="text"><b>{a.name}.</b> {a.notes ?? ''}</p>{/each}
          {/if}
        {/each}
        {#if s.notes}<div class="text md notes">{@html minimd(s.notes)}</div>{/if}
        {#if store.isGm}
          <div class="row">
            <button class="btn small primary" onclick={() => store.send({ type: 'compendium.add_monster', key: entry.key })}>{t('comp.addJournal')}</button>
            <span class="drag-hint muted" draggable="true" ondragstart={(e) => drag(e, entry.key)} role="button" tabindex="0">⠿ {t('comp.dragHint')}</span>
          </div>
        {/if}
      {:else if entry.spell}
        {@const sp = entry.spell}
        <p class="muted">{sp.level === 0 ? t('s5.cantrip') : t('play.level', { n: sp.level })} · {entry.school}{sp.concentration ? ` · ${t('s5.concentration')}` : ''}{sp.ritual ? ` · ${t('s5.ritual')}` : ''}</p>
        {#if entry.classes?.length}<p class="muted small">{entry.classes.join(', ')}</p>{/if}
        {#if sp.automation}
          <p class="small"><span class="auto {sp.automation}">{AUTO[sp.automation]}</span> {t(`comp.auto.${sp.automation}`)}</p>
          {#if sp.by_hand}<p class="small hand">✋ {t('card.byHand', { text: sp.by_hand })}</p>{/if}
        {/if}
        {#if store.isGm}<button class="link" onclick={() => store.editRules('spell', entry.key)}>{t('ed.editForGame')}</button>{/if}
        <p class="text">{sp.description}</p>
        {#if sheets.length}
          <div class="row">
            <select bind:value={addTo} aria-label={t('comp.addSpellTo')}>
              <option value="">{t('comp.addTo')}</option>
              {#each sheets as c (c.id)}<option value={c.id}>{c.name}</option>{/each}
            </select>
            <button class="btn small primary" disabled={!addTo}
              onclick={() => store.send({ type: 'compendium.add_spell', key: entry.key, character_id: addTo })}>{t('comp.addSpell')}</button>
          </div>
        {/if}
      {/if}
    </div>
  {:else if kind !== 'homebrew'}
    <div class="filters">
      <input type="search" placeholder={kind === 'monster' ? t('enc.search') : t('comp.searchSpells')} bind:value={query}
        aria-label={t('comp.search')} />
      {#if kind === 'monster'}
        <select bind:value={cr} aria-label={t('comp.cr')}>
          <option value="">{t('enc.anyCr')}</option>
          {#each CRS as c (c)}<option value={c}>{t('enc.cr', { cr: c })}</option>{/each}
        </select>
      {:else}
        <select bind:value={level} aria-label={t('comp.spellLevel')}>
          <option value="">{t('comp.anyLevel')}</option>
          <option value="0">{t('s5.cantrip')}</option>
          {#each [1, 2, 3, 4, 5, 6, 7, 8, 9] as l (l)}<option value={String(l)}>{t('play.level', { n: l })}</option>{/each}
        </select>
      {/if}
    </div>
    <ul class="results">
      {#each store.compendiumResults as item (item.key)}
        <li>
          <button class="result" draggable={kind === 'monster' && store.isGm} ondragstart={(e) => drag(e, item.key)}
            onclick={() => kind !== 'homebrew' && store.openCompendium(kind, item.key)}
            title={kind === 'monster' && store.isGm ? t('comp.openDrag') : t('journal.open')}>
            <span class="name">{#if item.homebrew}<span title={t('inv.homebrew')}>🏠 </span>{/if}{item.name}{#if item.automation}<span class="auto {item.automation}" title={t(`comp.auto.${item.automation}`)}>{AUTO[item.automation]}</span>{/if}</span>
            <small class="muted">{kind === 'monster' ? `${t('enc.cr', { cr: item.cr ?? '' })} · ${item.type}` : item.level === 0 ? t('s5.cantrip') : t('play.level', { n: item.level ?? 0 })}</small>
          </button>
        </li>
      {:else}
        <li class="muted empty">{t('palette.none')}</li>
      {/each}
    </ul>
  {/if}

  {#if kind === 'homebrew'}
    <button class="btn small primary" title={t('ed.openTitle')} onclick={() => store.editRules('spell')}>✎ {t('ed.open')}</button>
    <ul class="results">
      {#each store.homebrew as h (h.key)}
        <li class="hb">
          {#if h.kind === 'monster'}
            <span class="name">{ICON[h.kind]} {h.name}</span>
          {:else}
            <button class="result name" onclick={() => store.editRules(h.kind as DefKind, h.key)}>{ICON[h.kind]} {h.name}
              {#if h.override}<span class="badge" title={t('ed.editedTitle')}>{t('ed.edited')}</span>{/if}</button>
          {/if}
          {#if !h.override}
          <button class="mini" title={h.visible ? t('comp.visible') : t('comp.hidden')}
            aria-pressed={h.visible} onclick={() => store.saveHomebrew(h.kind, h.name, null, { key: h.key, visible: !h.visible })}>{h.visible ? '👁' : '🚫'}</button>
          {/if}
          <button class="mini" title={t('common.delete')} aria-label={t('comp.deleteOne', { name: h.name })} onclick={() => store.send({ type: 'homebrew.remove', key: h.key })}>🗑</button>
        </li>
      {:else}
        <li class="muted empty">{t('comp.noHomebrew')}</li>
      {/each}
    </ul>
  {/if}

  <p class="attribution muted">
    {t('comp.attribution')}
    <button class="link" onclick={() => (ui.creditsOpen = true)}>{t('join.credits')}</button>
  </p>
</div>

<style>
  .auto {
    margin-left: 6px;
    font-size: 0.75rem;
  }
  .auto.full {
    color: var(--success);
  }
  .auto.partial {
    color: var(--connecting);
  }
  .auto.manual,
  .auto.narrative {
    color: var(--text-muted);
  }
  .hand {
    color: var(--connecting);
  }
  .compendium {
    display: flex;
    flex-direction: column;
    gap: 8px;
    padding: 8px;
  }
  .seg {
    display: flex;
    border: 1px solid var(--border);
    border-radius: 8px;
    overflow: hidden;
  }
  .seg button {
    flex: 1;
    border: none;
    background: none;
    color: var(--text-muted);
    padding: 5px;
    cursor: pointer;
  }
  .seg button.on {
    background: var(--gradient-accent);
    color: var(--accent-contrast);
    font-weight: 700;
  }
  .filters {
    display: flex;
    gap: 6px;
  }
  .filters input {
    flex: 1;
    min-width: 0;
  }
  .filters select {
    width: 110px;
  }
  .hb {
    display: flex;
    align-items: center;
    gap: 6px;
    padding: 4px 6px;
  }
  .hb .name {
    flex: 1;
  }
  .mini {
    border: none;
    background: none;
    cursor: pointer;
  }
  .results {
    list-style: none;
    margin: 0;
    padding: 0;
  }
  .result {
    display: flex;
    justify-content: space-between;
    align-items: baseline;
    gap: 8px;
    width: 100%;
    padding: 5px 6px;
    border: none;
    border-radius: 6px;
    background: none;
    color: var(--text);
    text-align: left;
    cursor: pointer;
  }
  .result:hover {
    background: var(--surface-2);
  }
  .name {
    font-weight: 600;
  }
  .empty {
    padding: 8px;
    font-size: 0.8rem;
  }
  .entry {
    display: flex;
    flex-direction: column;
    gap: 6px;
  }
  .entry h3 {
    margin: 0;
  }
  .entry p {
    margin: 0;
  }
  .small {
    font-size: 0.75rem;
  }
  .line {
    font-size: 0.85rem;
  }
  .scores {
    display: grid;
    grid-template-columns: repeat(3, 1fr);
    gap: 4px;
    font-size: 0.8rem;
  }
  .scores span {
    display: flex;
    flex-direction: column;
    align-items: center;
    padding: 3px;
    border: 1px solid var(--border);
    border-radius: 6px;
  }
  .scores small {
    color: var(--text-muted);
    font-size: 0.65rem;
  }
  .text {
    white-space: pre-wrap;
    font-size: 0.82rem;
    line-height: 1.45;
  }
  .text.md {
    white-space: normal;
  }
  .md :global(p) {
    display: inline;
    margin: 0;
  }
  /* The statblock's notes keep their paragraphs (header, HP line, each action). */
  .notes :global(p) {
    display: block;
    margin: 0 0 0.4em;
  }
  .entry h5 {
    margin: 10px 0 2px;
    color: var(--accent);
  }
  .row {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 6px;
  }
  .drag-hint {
    cursor: grab;
    font-size: 0.8rem;
  }
  .link {
    align-self: flex-start;
    border: none;
    background: none;
    padding: 0;
    color: var(--accent-3);
    cursor: pointer;
  }
  .link {
    background: none;
    border: none;
    padding: 0;
    color: var(--accent-3);
    cursor: pointer;
    font: inherit;
    text-decoration: underline;
  }
  .attribution {
    margin: 6px 0 0;
    font-size: 0.65rem;
    line-height: 1.35;
  }
</style>
