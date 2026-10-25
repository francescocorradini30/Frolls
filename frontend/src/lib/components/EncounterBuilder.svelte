<script lang="ts">
  // GM: build an encounter against the party's XP budget (SRD 5.2.1), save it, place it
  // hidden on the map and reveal it into combat.
  import type { Encounter } from '../net/protocol'
  import { store } from '../state/game.svelte'
  import { ui } from '../state/ui.svelte'
  import { uid } from '../util/ids'

  // Mirrors of ENCOUNTER_BUDGET and CR_XP in backend/app/rules5e/data.py.
  const BUDGET: [number, number, number][] = [
    [50, 75, 100], [100, 150, 200], [150, 225, 400], [250, 375, 500], [500, 750, 1100],
    [600, 1000, 1400], [750, 1300, 1700], [1000, 1700, 2100], [1300, 2000, 2600], [1600, 2300, 3100],
    [1900, 2900, 4100], [2200, 3700, 4700], [2600, 4200, 5400], [2900, 4900, 6200], [3300, 5400, 7800],
    [3800, 6100, 9800], [4500, 7200, 11700], [5000, 8700, 14200], [5500, 10700, 17200], [6400, 13200, 22000],
  ]
  const XP = [10, 25, 50, 100, 200, 450, 700, 1100, 1800, 2300, 2900, 3900, 5000, 5900, 7200, 8400, 10000, 11500,
    13000, 15000, 18000, 20000, 22000, 25000, 33000, 41000, 50000, 62000, 75000, 90000, 105000, 120000, 135000, 155000]
  const CRS = ['0', '1/8', '1/4', '1/2', ...Array.from({ length: 30 }, (_, i) => String(i + 1))]
  const crXp = (cr: string | null | undefined) => XP[CRS.indexOf(cr ?? '0')] ?? 0
  const crValue = (cr: string | null | undefined) => {
    const [a, b] = (cr ?? '0').split('/').map(Number)
    return b ? a / b : a
  }

  type Monster = Encounter['monsters'][number]
  const saved = $derived((store.game?.settings.encounters as Encounter[] | undefined) ?? [])
  let draft = $state<Encounter>({ id: uid(), name: 'New encounter', monsters: [] })
  let query = $state('')
  let cr = $state('')
  let out = $state<string[]>([])
  let hidden = $state(true)

  const party = $derived(store.characters.filter((c) => c.player_id && !c.archived && c.sheet?.kind === 'pc'))
  const levels = $derived(party.filter((c) => !out.includes(c.id)).map((c) => Math.min(20, Math.max(1, c.sheet!.level))))
  const budget = $derived(
    levels.reduce<[number, number, number]>((sum, l) => [0, 1, 2].map((i) => sum[i] + BUDGET[l - 1][i]) as [number, number, number], [0, 0, 0]),
  )
  const total = $derived(draft.monsters.reduce((s, m) => s + crXp(m.cr) * m.count, 0))
  const partyLevel = $derived(levels.length ? Math.round(levels.reduce((a, b) => a + b, 0) / levels.length) : 1)
  const difficulty = $derived(
    !draft.monsters.length ? '' : total > budget[2] ? 'Beyond high' : total > budget[1] ? 'High' : total > budget[0] ? 'Moderate' : 'Low',
  )
  const isSaved = $derived(saved.some((e) => e.id === draft.id))
  const placed = $derived.by(() => {
    void store.objectsVersion
    let gm = 0
    let shown = 0
    for (const o of store.objects.values()) {
      if (o.props.encounter !== draft.id) continue
      if (o.layer === 'gm') gm++
      else shown++
    }
    return { gm, shown }
  })

  function search() {
    store.searchEncounterMonsters(query, cr || null)
  }

  function add(m: { key: string; name: string; cr?: string | null }) {
    const found = draft.monsters.find((x) => x.key === m.key)
    if (found) found.count = Math.min(30, found.count + 1)
    else draft.monsters.push({ key: m.key, name: m.name, cr: m.cr ?? null, count: 1 })
  }

  function setCount(m: Monster, n: number) {
    if (n <= 0) draft.monsters = draft.monsters.filter((x) => x !== m)
    else m.count = Math.min(30, n)
  }

  function load(e: Encounter) {
    draft = JSON.parse(JSON.stringify(e))
  }

  function fresh() {
    draft = { id: uid(), name: 'New encounter', monsters: [] }
  }

  function save() {
    if (!draft.name.trim() || !draft.monsters.length) return
    store.send({ type: 'encounter.save', id: draft.id, name: draft.name.trim(), monsters: draft.monsters.map((m) => [m.key, m.count]) })
  }

  function place() {
    save()
    store.placingEncounter = { id: draft.id, layer: hidden ? 'gm' : 'objects' }
    store.toast('Click the map where the monsters go (Esc cancels)')
  }

  async function remove() {
    if (isSaved && (await ui.confirm(`Delete "${draft.name}"?`, { ok: 'Delete', danger: true }))) {
      store.send({ type: 'encounter.delete', id: draft.id })
      fresh()
    }
  }

  function onKey(e: KeyboardEvent) {
    if (e.key === 'Escape' && store.placingEncounter) store.placingEncounter = null
  }

  const pct = (v: number) => `${Math.min(100, (100 * v) / Math.max(1, budget[2]))}%`
</script>

<svelte:window onkeydown={onKey} />

<div class="enc">
  <div class="saved">
    <select aria-label="Saved encounters" value={isSaved ? draft.id : ''}
      onchange={(e) => { const f = saved.find((x) => x.id === e.currentTarget.value); if (f) load(f); else fresh() }}>
      <option value="">+ New encounter</option>
      {#each saved as e (e.id)}<option value={e.id}>{e.name}</option>{/each}
    </select>
    {#if isSaved}<button class="icon" title="Delete this encounter" aria-label="Delete encounter" onclick={remove}>🗑</button>{/if}
  </div>
  <input class="name" bind:value={draft.name} aria-label="Encounter name" />

  <div class="party">
    {#each party as c (c.id)}
      <button class:off={out.includes(c.id)} onclick={() => (out = out.includes(c.id) ? out.filter((x) => x !== c.id) : [...out, c.id])}
        title="Count this character">{c.name} <small>{c.sheet?.level}</small></button>
    {:else}
      <span class="muted">No player characters: budgets need a party.</span>
    {/each}
  </div>

  <div class="meter" aria-label="Encounter difficulty">
    <div class="track">
      <span class="fill" class:over={total > budget[2]} style:width={pct(total)}></span>
      <i style:left={pct(budget[0])} title="Low {budget[0]} XP"></i>
      <i style:left={pct(budget[1])} title="Moderate {budget[1]} XP"></i>
    </div>
    <div class="legend">
      <span><b data-testid="encounter-xp">{total}</b> XP{difficulty ? ` · ${difficulty}` : ''}</span>
      <span class="muted">Low {budget[0]} · Mod {budget[1]} · High {budget[2]}</span>
    </div>
  </div>

  <ul class="list">
    {#each draft.monsters as m (m.key)}
      <li>
        <span class="mname">{m.name}</span>
        <small class="muted" class:warn={crValue(m.cr) > partyLevel} title={crValue(m.cr) > partyLevel ? 'CR above the party level: deadly alone' : ''}>CR {m.cr}</small>
        <button class="step" aria-label="One less" onclick={() => setCount(m, m.count - 1)}>−</button>
        <b>{m.count}</b>
        <button class="step" aria-label="One more" onclick={() => setCount(m, m.count + 1)}>+</button>
        <small class="muted xp">{crXp(m.cr) * m.count}</small>
      </li>
    {:else}
      <li class="muted">Search monsters below and add them.</li>
    {/each}
  </ul>

  <div class="search">
    <input bind:value={query} placeholder="Search monsters" aria-label="Search monsters" onkeydown={(e) => e.key === 'Enter' && search()} />
    <select bind:value={cr} aria-label="CR" onchange={search}>
      <option value="">Any CR</option>
      {#each CRS as c (c)}<option value={c}>CR {c}</option>{/each}
    </select>
    <button class="btn small" onclick={search}>Search</button>
  </div>
  <div class="results">
    {#each store.encounterResults as r (r.key)}
      <button onclick={() => add(r)} title="Add to the encounter">{#if r.homebrew}🏠 {/if}{r.name} <small>CR {r.cr} · {crXp(r.cr)} XP</small></button>
    {/each}
  </div>

  <footer>
    <label class="check" title="Place on the GM layer: players don't see them until you reveal"><input type="checkbox" bind:checked={hidden} /> Hidden</label>
    <button class="btn small" onclick={save} disabled={!draft.monsters.length}>Save</button>
    <button class="btn small primary" onclick={place} disabled={!draft.monsters.length}
      >{store.placingEncounter?.id === draft.id ? 'Click the map…' : '📍 Place'}</button>
    {#if placed.gm}
      <button class="btn small primary" onclick={() => store.send({ type: 'encounter.reveal', id: draft.id })}
        title={store.option('encounter_reveal_starts_combat') ? 'Show the monsters and start combat' : 'Show the monsters'}>⚔ Reveal {placed.gm}</button>
    {/if}
  </footer>
</div>

<style>
  .enc {
    display: flex;
    flex-direction: column;
    gap: 8px;
    padding: 0 8px 8px;
    min-height: 0;
    flex: 1;
    overflow-y: auto;
  }
  .saved {
    display: flex;
    gap: 6px;
  }
  .saved select {
    flex: 1;
  }
  .name {
    font-weight: 600;
  }
  .muted {
    color: var(--text-muted);
  }
  .party,
  .results {
    display: flex;
    flex-wrap: wrap;
    gap: 4px;
  }
  .party button,
  .results button {
    padding: 2px 8px;
    border-radius: 999px;
    border: 1px solid var(--border);
    background: var(--surface-2);
    color: var(--text);
    font-size: 0.78rem;
  }
  .party button.off {
    opacity: 0.4;
    text-decoration: line-through;
  }
  .results {
    max-height: 160px;
    overflow-y: auto;
  }
  .results small {
    color: var(--text-muted);
  }
  .track {
    position: relative;
    height: 8px;
    border-radius: 4px;
    background: var(--surface-3);
    overflow: hidden;
  }
  .fill {
    position: absolute;
    inset: 0 auto 0 0;
    background: var(--gradient-accent);
  }
  .fill.over {
    background: var(--danger);
  }
  .track i {
    position: absolute;
    top: 0;
    bottom: 0;
    width: 2px;
    background: var(--text-muted);
  }
  .legend {
    display: flex;
    justify-content: space-between;
    font-size: 0.78rem;
    margin-top: 4px;
  }
  .list {
    list-style: none;
    margin: 0;
    padding: 0;
    display: flex;
    flex-direction: column;
    gap: 2px;
  }
  .list li {
    display: flex;
    align-items: center;
    gap: 6px;
    font-size: 0.85rem;
    padding: 3px 4px;
    border-radius: 6px;
    background: var(--surface-2);
  }
  .mname {
    flex: 1;
  }
  .warn {
    color: var(--danger);
  }
  .xp {
    width: 48px;
    text-align: right;
  }
  .step,
  .icon {
    background: none;
    border: 1px solid var(--border);
    color: var(--text);
    border-radius: 6px;
    width: 22px;
    padding: 0;
  }
  .search {
    display: flex;
    gap: 4px;
  }
  .search input {
    flex: 1;
    min-width: 0;
  }
  footer {
    display: flex;
    gap: 6px;
    align-items: center;
    flex-wrap: wrap;
    border-top: 1px solid var(--border);
    padding-top: 8px;
  }
  .check {
    display: flex;
    align-items: center;
    gap: 4px;
    font-size: 0.8rem;
    margin-right: auto;
  }
</style>
