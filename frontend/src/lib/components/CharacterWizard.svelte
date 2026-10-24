<script lang="ts">
  import { untrack } from 'svelte'
  import type { AbilityKey, BuildChoice, BuildInput, Character } from '../net/protocol'
  import { store } from '../state/game.svelte'

  /** Character creation (and rebuild): five steps, a live preview from the server. */
  let { character, onClose }: { character: Character | null; onClose: () => void } = $props()

  const ABILITIES: AbilityKey[] = ['str', 'dex', 'con', 'int', 'wis', 'cha']
  const NAMES: Record<AbilityKey, string> = { str: 'Strength', dex: 'Dexterity', con: 'Constitution', int: 'Intelligence', wis: 'Wisdom', cha: 'Charisma' }
  const ARRAY = [15, 14, 13, 12, 10, 8]
  const COST: Record<number, number> = { 8: 0, 9: 1, 10: 2, 11: 3, 12: 4, 13: 5, 14: 7, 15: 9 }
  const STEPS = ['Class', 'Origin', 'Abilities', 'Choices', 'Equipment'] as const
  const SIMPLE = ['srd-2024_fighter', 'srd-2024_barbarian', 'srd-2024_rogue']
  const DRAFT_KEY = 'frolls.wizardDraft'

  const existing = untrack(() => character)
  const rebuild = existing?.sheet?.build?.classes?.length ? existing.sheet.build : null

  function fresh(): BuildInput {
    return {
      classes: [{ key: 'srd-2024_fighter', subclass: '', level: Number(store.option('start_level')) || 1 }],
      background: '', species: '', lineage: '', base_scores: null, method: 'array', bg_increase: {},
      choices: {}, equipment: { class: 'A', background: 'A' }, size: null,
    }
  }
  function loadDraft(): BuildInput | null {
    if (existing) return null
    try {
      const raw = localStorage.getItem(DRAFT_KEY)
      return raw ? (JSON.parse(raw) as BuildInput) : null
    } catch {
      return null
    }
  }

  let draft = $state<BuildInput>(
    rebuild
      ? { classes: rebuild.classes.map((c) => ({ ...c })), background: rebuild.background, species: rebuild.species,
          lineage: rebuild.lineage, base_scores: rebuild.base_scores, method: rebuild.method, bg_increase: { ...rebuild.bg_increase },
          choices: JSON.parse(JSON.stringify(rebuild.choices)) as Record<string, string[]>, equipment: {}, size: null }
      : (loadDraft() ?? fresh()),
  )
  let step = $state(rebuild ? 3 : 0)
  let name = $state(existing?.name ?? '')
  let place = $state(true)

  const cat = $derived(store.catalog)
  const preview = $derived(store.buildPreview)
  const cls = $derived(cat?.classes.find((c) => c.key === draft.classes[0]?.key))
  const background = $derived(cat?.backgrounds.find((b) => b.key === draft.background))
  const species = $derived(cat?.species.find((s) => s.key === draft.species))
  const rec = $derived(cls ? cat?.recommended[cls.key.replace('srd-2024_', '')] : undefined)
  const methods = $derived.by(() => {
    const allowed = store.option<string>('ability_scores')
    const m: BuildInput['method'][] = ['array', 'buy']
    if (store.isGm || allowed === 'roll' || allowed === 'any') m.push('roll')
    if (store.isGm || allowed === 'any') m.push('manual')
    return m
  })
  const points = $derived(draft.base_scores ? ABILITIES.reduce((n, a) => n + (COST[draft.base_scores![a]] ?? 99), 0) : 0)
  const stepChoices = $derived((preview?.choices ?? []).filter((c) => c.id !== 'species:lineage'))
  const pendingCount = $derived(preview?.pending.length ?? 0)

  $effect(() => {
    void store.loadCatalog()
  })

  // Live preview, debounced; the draft is kept for later (new characters only).
  $effect(() => {
    const snapshot = $state.snapshot(draft) as BuildInput
    const id = existing?.id ?? null
    const t = setTimeout(() => {
      store.previewBuild(snapshot, id)
      if (!existing) {
        try {
          localStorage.setItem(DRAFT_KEY, JSON.stringify(snapshot))
        } catch {
          /* not remembered */
        }
      }
    }, 150)
    return () => clearTimeout(t)
  })

  function quickBuild() {
    if (!cls) return
    store.quickBuild = null
    store.previewBuild($state.snapshot(draft) as BuildInput, existing?.id ?? null, { cls: cls.key, level: draft.classes[0].level })
  }

  // Quick build answered: take its choices and go to the last step.
  $effect(() => {
    const p = store.quickBuild
    if (!p) return
    untrack(() => {
      store.quickBuild = null
      draft = {
        ...draft,
        classes: p.build.classes.map((c) => ({ ...c })),
        background: p.build.background,
        species: p.build.species,
        lineage: p.build.lineage,
        base_scores: p.build.base_scores,
        method: p.build.method,
        bg_increase: { ...p.build.bg_increase },
        choices: JSON.parse(JSON.stringify(p.build.choices)) as Record<string, string[]>,
      }
      step = 4
    })
  })

  function setClass(key: string) {
    draft.classes = [{ key, subclass: '', level: draft.classes[0]?.level ?? 1 }]
    draft.choices = {}
  }

  function recommendedIncrease() {
    if (!background) return
    const order = (rec?.abilities ?? ABILITIES).filter((a) => background.abilities.includes(a))
    draft.bg_increase = order.length >= 2 ? { [order[0]]: 2, [order[1]]: 1 } : {}
  }

  function setIncrease(a: AbilityKey, v: 0 | 1 | 2) {
    const next = { ...draft.bg_increase }
    if (v === 0) delete next[a]
    else next[a] = v
    draft.bg_increase = next
  }

  function setMethod(m: BuildInput['method']) {
    draft.method = m
    if (m === 'buy') draft.base_scores = Object.fromEntries(ABILITIES.map((a) => [a, 8])) as Record<AbilityKey, number>
    else if (m === 'manual') draft.base_scores = draft.base_scores ?? (Object.fromEntries(ABILITIES.map((a) => [a, 10])) as Record<AbilityKey, number>)
    else draft.base_scores = null
  }

  /** Assign the pool by the class's ability priority. */
  function autoAssign() {
    const values = draft.method === 'roll' ? [...(store.rolledScores ?? [])] : draft.method === 'array' ? [...ARRAY] : null
    if (!values || values.length < 6) return
    values.sort((a, b) => b - a)
    const order = rec?.abilities ?? ABILITIES
    draft.base_scores = Object.fromEntries(order.map((a, i) => [a, values[i]])) as Record<AbilityKey, number>
  }

  /** Array / roll: swap values between two abilities by picking from a select. */
  function assignValue(a: AbilityKey, value: number) {
    const values = draft.method === 'roll' ? [...(store.rolledScores ?? [])] : [...ARRAY]
    const scores = { ...(draft.base_scores ?? (Object.fromEntries(ABILITIES.map((x, i) => [x, values.sort((p, q) => q - p)[i]])) as Record<AbilityKey, number>)) }
    const other = ABILITIES.find((x) => x !== a && scores[x] === value)
    if (other) scores[other] = scores[a]
    scores[a] = value
    draft.base_scores = scores
  }

  function toggle(c: BuildChoice, key: string) {
    if (c.id.endsWith(':subclass')) {
      const i = draft.classes.findIndex((x) => x.key.endsWith(c.id.split(':')[0]))
      if (i >= 0) draft.classes[i].subclass = draft.classes[i].subclass === key ? '' : key
      return
    }
    const now = draft.choices[c.id] ?? []
    const next = now.includes(key) ? now.filter((k) => k !== key) : now.length >= c.count ? (c.count === 1 ? [key] : now) : [...now, key]
    draft.choices = { ...draft.choices, [c.id]: next }
  }

  function suggest(c: BuildChoice) {
    const names = c.id.endsWith(':cantrips') ? rec?.cantrips : c.id.endsWith(':spells') ? rec?.spells : c.id.endsWith(':skills') ? null : null
    let keys: string[] = []
    if (names) keys = names.map((n) => c.options.find((o) => o.name === n)?.key).filter((k): k is string => !!k)
    if (c.id.endsWith(':skills') && rec) keys = rec.skills.filter((s) => c.options.some((o) => o.key === s))
    keys = [...keys, ...c.options.map((o) => o.key).filter((k) => !keys.includes(k))].slice(0, c.count)
    draft.choices = { ...draft.choices, [c.id]: keys }
  }

  function setAsi(c: BuildChoice, value: string[]) {
    draft.choices = { ...draft.choices, [c.id]: value }
  }

  function create() {
    store.build($state.snapshot(draft) as BuildInput, { characterId: existing?.id ?? null, name: name.trim() || 'New character', avatar: existing?.avatar ?? null, place })
    if (!existing) {
      try {
        localStorage.removeItem(DRAFT_KEY)
      } catch {
        /* nothing to forget */
      }
    }
  }

  const signed = (n: number | null | undefined) => (n == null ? '—' : n >= 0 ? `+${n}` : `${n}`)
  const itemName = (key: string) =>
    cat?.item_names[key] ?? key.replace(/^srd-2024_/, '').replace(/[-_]/g, ' ').replace(/\b\w/g, (ch) => ch.toUpperCase())
  const featName = (key: string) => cat?.feats.find((f) => f.key === key)?.name ?? itemName(key)

  function onKey(e: KeyboardEvent) {
    e.stopPropagation()
    if (e.key === 'Escape') onClose()
    const field = (e.target as HTMLElement).closest('input, textarea, select')
    if (e.key === 'Enter' && !field) {
      e.preventDefault()
      step = Math.max(0, Math.min(4, step + (e.shiftKey ? -1 : 1)))
    }
  }
</script>

<div class="backdrop" role="presentation" onclick={onClose}>
  <div class="wizard panel" role="dialog" aria-modal="true" aria-label="Character builder" tabindex="-1"
    onclick={(e) => e.stopPropagation()} onkeydown={onKey}>
    <header>
      <strong>{existing ? `Rebuild ${existing.name}` : 'New character'}</strong>
      {#if pendingCount}<span class="badge warn" title="Choices still to make">⚠ {pendingCount} to choose</span>{/if}
      <button class="icon-btn" aria-label="Close" onclick={onClose}>✕</button>
    </header>
    <div class="cols">
      <nav class="rail">
        {#each STEPS as s, i (s)}
          <button class:active={step === i} onclick={() => (step = i)}><span class="num">{i + 1}</span>{s}</button>
        {/each}
      </nav>

      <section class="step">
        {#if !cat}
          <p class="muted">Loading…</p>
        {:else if step === 0}
          <div class="row">
            <label>Level <input type="number" min="1" max="20" value={draft.classes[0].level} aria-label="Level"
              onchange={(e) => (draft.classes[0].level = Math.max(1, Math.min(20, Math.round(Number(e.currentTarget.value)) || 1)))} /></label>
            <button class="btn primary" onclick={quickBuild} title="Recommended choices for everything, then review">⚡ Quick build</button>
          </div>
          <div class="cards">
            {#each cat.classes as c (c.key)}
              <button class="card" class:on={draft.classes[0].key === c.key} onclick={() => setClass(c.key)}>
                <b>{c.name}</b>
                <small>d{c.hit_die} · {c.primary}</small>
                <small class="muted">{c.caster === 'none' ? 'Martial' : c.caster === 'pact' ? 'Pact magic' : `${c.caster === 'full' ? 'Full' : 'Half'} caster`}</small>
                {#if SIMPLE.includes(c.key)}<span class="tag">Simple to play</span>{/if}
              </button>
            {/each}
          </div>

        {:else if step === 1}
          <h4>Background</h4>
          <div class="cards">
            {#each cat.backgrounds as b (b.key)}
              <button class="card" class:on={draft.background === b.key} onclick={() => { draft.background = b.key; draft.bg_increase = {} }}>
                <b>{b.name}</b>
                <small>{b.abilities.map((a) => a.toUpperCase()).join(' · ')}</small>
                <small class="muted">{featName(b.feat)}{b.feat_option ? ` (${b.feat_option})` : ''} · {b.skills.map(itemName).join(', ')}</small>
              </button>
            {/each}
          </div>
          {#if background}
            <div class="row">
              <span>Ability increase (+2/+1 or +1/+1/+1):</span>
              {#each background.abilities as a (a)}
                <label>{a.toUpperCase()}
                  <select value={draft.bg_increase[a] ?? 0} aria-label={`${NAMES[a]} increase`}
                    onchange={(e) => setIncrease(a, Number(e.currentTarget.value) as 0 | 1 | 2)}>
                    <option value={0}>+0</option><option value={1}>+1</option><option value={2}>+2</option>
                  </select></label>
              {/each}
              <button class="btn small" onclick={recommendedIncrease}>Recommended</button>
            </div>
          {/if}
          <h4>Species</h4>
          <div class="cards">
            {#each cat.species as s (s.key)}
              <button class="card" class:on={draft.species === s.key} onclick={() => { draft.species = s.key; draft.lineage = ''; draft.size = null }}>
                <b>{s.name}</b>
                <small>{s.speed} ft · {s.sizes.join(' or ')}</small>
                <small class="muted">{s.traits.map((t) => t.name).join(', ')}</small>
              </button>
            {/each}
          </div>
          {#if species?.lineages.length}
            <label class="row">Lineage
              <select value={draft.lineage} aria-label="Lineage" onchange={(e) => (draft.lineage = e.currentTarget.value)}>
                <option value="">—</option>
                {#each species.lineages as l (l.key)}<option value={l.key}>{l.name}{l.notes ? ` — ${l.notes}` : ''}</option>{/each}
              </select></label>
          {/if}
          {#if species && species.sizes.length > 1}
            <label class="row">Size
              <select value={draft.size ?? species.sizes[species.sizes.length - 1]} aria-label="Size"
                onchange={(e) => (draft.size = e.currentTarget.value as 'small' | 'medium')}>
                {#each species.sizes as z (z)}<option value={z}>{z}</option>{/each}
              </select></label>
          {/if}

        {:else if step === 2}
          <div class="tabs">
            {#each methods as m (m)}
              <button class:active={draft.method === m} onclick={() => setMethod(m)}>
                {m === 'array' ? 'Standard array' : m === 'buy' ? 'Point buy' : m === 'roll' ? 'Roll 4d6' : 'Manual'}</button>
            {/each}
          </div>
          {#if draft.method === 'roll'}
            <div class="row">
              <button class="btn small" onclick={() => store.send({ type: 'char.roll_abilities' })}>🎲 Roll in chat</button>
              {#if store.rolledScores}<span>Rolled: <b>{store.rolledScores.join(', ')}</b></span>{/if}
            </div>
          {/if}
          {#if draft.method === 'buy'}<p class="muted">Points left: <b class:warn={points > 27}>{27 - points}</b> of 27 (scores 8–15)</p>{/if}
          <div class="row"><button class="btn small" onclick={autoAssign} disabled={draft.method === 'buy' || draft.method === 'manual'}>Auto for my class</button></div>
          <div class="scores">
            {#each ABILITIES as a (a)}
              {@const base = draft.base_scores?.[a]}
              {@const inc = draft.bg_increase[a] ?? 0}
              <div class="score">
                <span class="ab">{NAMES[a]}</span>
                {#if draft.method === 'array' || draft.method === 'roll'}
                  <select value={base ?? ''} aria-label={`${NAMES[a]} score`} onchange={(e) => assignValue(a, Number(e.currentTarget.value))}>
                    <option value="" disabled>—</option>
                    {#each (draft.method === 'roll' ? (store.rolledScores ?? []) : ARRAY) as v, i (i)}<option value={v}>{v}</option>{/each}
                  </select>
                {:else if draft.method === 'buy'}
                  <span class="stepper">
                    <button class="mini" aria-label={`Lower ${NAMES[a]}`} onclick={() => draft.base_scores && (draft.base_scores[a] = Math.max(8, (base ?? 8) - 1))}>−</button>
                    <b>{base ?? 8}</b>
                    <button class="mini" aria-label={`Raise ${NAMES[a]}`} onclick={() => draft.base_scores && (draft.base_scores[a] = Math.min(15, (base ?? 8) + 1))}>+</button>
                  </span>
                {:else}
                  <input type="number" min="1" max="20" value={base ?? 10} aria-label={`${NAMES[a]} score`}
                    onchange={(e) => draft.base_scores && (draft.base_scores[a] = Math.max(1, Math.min(20, Math.round(Number(e.currentTarget.value)) || 10)))} />
                {/if}
                <span class="muted">{inc ? `+${inc}` : ''}</span>
                <b class="total">{base != null ? Math.min(20, base + inc) : '—'}</b>
              </div>
            {/each}
          </div>

        {:else if step === 3}
          {#each stepChoices as c (c.id)}
            {@const picked = c.id.endsWith(':subclass') ? [draft.classes.find((x) => x.key.endsWith(c.id.split(':')[0]))?.subclass ?? ''].filter(Boolean) : (draft.choices[c.id] ?? [])}
            <div class="choice">
              <div class="choice-head">
                <b>{c.label}</b><small class="muted">level {c.level}</small>
                {#if c.kind !== 'asi_or_feat'}<small class:warn={picked.length < c.count}>{picked.length}/{c.count}</small>{/if}
                {#if c.id.endsWith(':cantrips') || c.id.endsWith(':spells') || c.id.endsWith(':skills')}
                  <button class="link" onclick={() => suggest(c)}>Suggested</button>
                {/if}
              </div>
              {#if c.kind === 'asi_or_feat'}
                {@const v = draft.choices[c.id] ?? []}
                {@const isFeat = v.length === 1}
                <div class="row">
                  <label><input type="radio" checked={!isFeat} onchange={() => setAsi(c, [])} /> +2 / +1 +1</label>
                  {#if !isFeat}
                    {#each [0, 1] as i (i)}
                      <select value={v[i] ?? ''} aria-label={`Increase ${i + 1}`}
                        onchange={(e) => { const n = [...v]; n[i] = e.currentTarget.value; setAsi(c, n.filter(Boolean)) }}>
                        <option value="">—</option>{#each ABILITIES as a (a)}<option value={a}>{NAMES[a]}</option>{/each}
                      </select>
                    {/each}
                  {/if}
                  <label><input type="radio" checked={isFeat} onchange={() => setAsi(c, [c.options[0]?.key ?? ''])} /> Feat</label>
                  {#if isFeat}
                    <select value={v[0]} aria-label="Feat" onchange={(e) => setAsi(c, [e.currentTarget.value])}>
                      {#each c.options as o (o.key)}<option value={o.key}>{o.name}</option>{/each}
                    </select>
                  {/if}
                </div>
              {:else}
                <div class="chips">
                  {#each c.options as o (o.key)}
                    <button class="chip" class:on={picked.includes(o.key)} title={o.hint} onclick={() => toggle(c, o.key)}>{o.name}</button>
                  {/each}
                </div>
              {/if}
              {#each (preview?.errors ?? []).filter((x) => x.choice_id === c.id) as err (err.message)}<p class="warn">{err.message}</p>{/each}
            </div>
          {:else}
            <p class="muted">Nothing to choose.</p>
          {/each}

        {:else}
          {#if !existing}
            {#if cls}
              <h4>{cls.name} equipment</h4>
              <label class="pack"><input type="radio" checked={draft.equipment.class !== 'B'} onchange={() => (draft.equipment = { ...draft.equipment, class: 'A' })} />
                {cls.equipment.A.map(([k, q]) => `${q > 1 ? `${q} ` : ''}${itemName(k)}`).join(', ')}, {cls.equipment.A_gp} GP</label>
              <label class="pack"><input type="radio" checked={draft.equipment.class === 'B'} onchange={() => (draft.equipment = { ...draft.equipment, class: 'B' })} /> {cls.equipment.B_gp} GP</label>
            {/if}
            {#if background}
              <h4>{background.name} equipment</h4>
              <label class="pack"><input type="radio" checked={draft.equipment.background !== 'B'} onchange={() => (draft.equipment = { ...draft.equipment, background: 'A' })} />
                {background.equipment.A.map(([k, q]) => `${q > 1 ? `${q} ` : ''}${itemName(k)}`).join(', ')}, {background.equipment.A_gp} GP</label>
              <label class="pack"><input type="radio" checked={draft.equipment.background === 'B'} onchange={() => (draft.equipment = { ...draft.equipment, background: 'B' })} /> {background.equipment.B_gp} GP</label>
            {/if}
          {/if}
          <label class="row">Name <input bind:value={name} maxlength="120" placeholder="Mira Thorne" aria-label="Character name" /></label>
          {#if !existing}<label class="row"><input type="checkbox" bind:checked={place} /> Place my token on the map</label>{/if}
          <div class="row end">
            <button class="btn primary" onclick={create} disabled={!!preview?.errors.length}>{existing ? 'Rebuild' : 'Create'}</button>
          </div>
        {/if}
        <div class="nav">
          <button class="btn small" disabled={step === 0} onclick={() => (step -= 1)}>Back</button>
          {#if step < 4}<button class="btn small" onclick={() => (step += 1)}>{step === 3 && pendingCount ? 'Skip for now' : 'Next'}</button>{/if}
        </div>
      </section>

      <aside class="summary">
        {#if preview}
          {@const s = preview.sheet}
          <b>{name || 'New character'}</b>
          <small class="muted">{s.classes} · {s.species || 'no species'} · {s.background || 'no background'}</small>
          <div class="big">
            <span title={preview.derived.ac_formula ?? ''}><small>AC</small>{s.ac}</span>
            <span><small>HP</small>{s.hp.max}</span>
            <span><small>Init</small>{signed(preview.derived.initiative)}</span>
            <span><small>Speed</small>{s.speed} ft</span>
          </div>
          <div class="abl">
            {#each ABILITIES as a (a)}<span><small>{a.toUpperCase()}</small>{s.abilities[a]}<em>{signed(preview.derived.modifiers[a])}</em></span>{/each}
          </div>
          <small class="muted">Saves: {s.save_proficiencies.map((x) => x.toUpperCase()).join(', ')}</small>
          <small class="muted">Skills: {Object.keys(s.skills).map(itemName).join(', ') || '—'}</small>
          {#if s.attacks.length}
            <h5>Attacks</h5>
            {#each s.attacks.slice(0, 5) as a (a.id)}<small>{a.name} {signed(preview.derived.attacks[a.id]?.to_hit)} · {preview.derived.attacks[a.id]?.damage}</small>{/each}
          {/if}
          {#if s.spells.length}<h5>Spells</h5><small>{s.spells.map((x) => x.name).join(', ')}</small>{/if}
          {#if preview.errors.length}<p class="warn">{preview.errors[0].message}</p>{/if}
        {:else}
          <p class="muted">Pick a class to see your character.</p>
        {/if}
      </aside>
    </div>
  </div>
</div>

<style>
  .backdrop {
    position: fixed;
    inset: 0;
    z-index: 110;
    display: grid;
    place-items: center;
    padding: 16px;
    background: var(--backdrop);
  }
  .wizard {
    width: min(1000px, 100%);
    height: min(680px, 92vh);
    display: flex;
    flex-direction: column;
  }
  header {
    display: flex;
    align-items: center;
    gap: 10px;
    padding: 10px 14px;
    border-bottom: 1px solid var(--border);
  }
  header strong {
    flex: 1;
  }
  .badge.warn,
  .warn {
    color: var(--danger);
  }
  .cols {
    flex: 1;
    min-height: 0;
    display: grid;
    grid-template-columns: 150px minmax(0, 1fr) 240px;
  }
  .rail {
    display: flex;
    flex-direction: column;
    gap: 2px;
    padding: 10px;
    border-right: 1px solid var(--border);
  }
  .rail button {
    display: flex;
    align-items: center;
    gap: 8px;
    border: none;
    background: none;
    color: var(--text-muted);
    padding: 6px 8px;
    border-radius: 8px;
    cursor: pointer;
    text-align: left;
  }
  .rail button.active {
    background: var(--surface-3);
    color: var(--text);
  }
  .num {
    display: grid;
    place-items: center;
    width: 20px;
    height: 20px;
    border-radius: 50%;
    border: 1px solid var(--accent);
    font-size: 0.75rem;
  }
  .step {
    display: flex;
    flex-direction: column;
    gap: 8px;
    padding: 12px 14px;
    overflow-y: auto;
  }
  h4,
  h5 {
    margin: 6px 0 0;
  }
  .row {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 8px;
  }
  .row.end {
    justify-content: flex-end;
  }
  .cards {
    display: grid;
    grid-template-columns: repeat(auto-fill, minmax(150px, 1fr));
    gap: 6px;
  }
  .card {
    display: flex;
    flex-direction: column;
    gap: 2px;
    padding: 8px;
    border: 1px solid var(--border);
    border-radius: 10px;
    background: var(--surface-2);
    color: var(--text);
    text-align: left;
    cursor: pointer;
    font: inherit;
  }
  .card.on {
    border-color: var(--accent);
    box-shadow: 0 0 0 1px var(--accent);
  }
  .tag {
    align-self: flex-start;
    font-size: 0.7rem;
    color: var(--success);
  }
  .tabs {
    display: flex;
    gap: 2px;
    border-bottom: 1px solid var(--border);
  }
  .tabs button {
    border: none;
    background: none;
    padding: 6px 12px;
    cursor: pointer;
    color: var(--text-muted);
    border-bottom: 2px solid transparent;
  }
  .tabs button.active {
    color: var(--text);
    border-bottom-color: var(--accent);
  }
  .scores {
    display: grid;
    gap: 4px;
  }
  .score {
    display: grid;
    grid-template-columns: 120px 110px 30px 40px;
    align-items: center;
    gap: 8px;
  }
  .total {
    font-size: 1.1rem;
  }
  .stepper {
    display: flex;
    align-items: center;
    gap: 8px;
  }
  .mini {
    border: 1px solid var(--border);
    background: none;
    color: var(--text);
    border-radius: 6px;
    width: 24px;
    cursor: pointer;
  }
  .choice {
    padding: 8px;
    border: 1px solid var(--border);
    border-radius: 10px;
  }
  .choice-head {
    display: flex;
    align-items: center;
    gap: 8px;
    margin-bottom: 6px;
  }
  .chips {
    display: flex;
    flex-wrap: wrap;
    gap: 4px;
  }
  .chip {
    border: 1px solid var(--border);
    background: none;
    color: var(--text-muted);
    border-radius: 999px;
    padding: 2px 10px;
    font-size: 0.8rem;
    cursor: pointer;
  }
  .chip.on {
    border-color: var(--accent);
    background: var(--surface-3);
    color: var(--text);
  }
  .link {
    border: none;
    background: none;
    color: var(--accent-3);
    cursor: pointer;
    padding: 0;
  }
  .pack {
    display: flex;
    gap: 8px;
    align-items: flex-start;
    font-size: 0.85rem;
  }
  .nav {
    display: flex;
    justify-content: space-between;
    margin-top: auto;
    padding-top: 8px;
  }
  .summary {
    display: flex;
    flex-direction: column;
    gap: 4px;
    padding: 12px;
    border-left: 1px solid var(--border);
    background: var(--gradient-surface);
    overflow-y: auto;
  }
  .big,
  .abl {
    display: grid;
    grid-template-columns: repeat(4, 1fr);
    gap: 4px;
    margin: 6px 0;
  }
  .abl {
    grid-template-columns: repeat(3, 1fr);
  }
  .big span,
  .abl span {
    display: flex;
    flex-direction: column;
    align-items: center;
    padding: 4px;
    border: 1px solid var(--border);
    border-radius: 8px;
    font-weight: 700;
  }
  .big small,
  .abl small {
    font-size: 0.6rem;
    color: var(--text-muted);
    font-weight: 400;
  }
  .abl em {
    font-style: normal;
    font-size: 0.75rem;
    color: var(--accent-3);
  }
  @media (max-width: 860px) {
    .cols {
      grid-template-columns: 1fr;
    }
    .rail {
      flex-direction: row;
      overflow-x: auto;
      border-right: none;
    }
    .summary {
      border-left: none;
    }
  }
</style>
