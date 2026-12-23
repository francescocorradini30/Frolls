<script lang="ts">
  import { abilityName, abilityShort, lookup, orList, sizeName, t } from '../i18n/index.svelte'
  import { untrack } from 'svelte'
  import type { AbilityKey, BuildChoice, BuildInput, Character } from '../net/protocol'
  import { store } from '../state/game.svelte'
  import { feetLabel } from '../canvas/rules'
  import { minimd } from '../util/minimd'
  import OriginForm from './OriginForm.svelte'
  import BuildChoices from './BuildChoices.svelte'
  import Dialog from './ui/Dialog.svelte'

  /** Character creation (and rebuild): five steps, a live preview from the server. */
  let { character, onClose }: { character: Character | null; onClose: () => void } = $props()

  const ABILITIES: AbilityKey[] = ['str', 'dex', 'con', 'int', 'wis', 'cha']
  const NAMES = $derived(Object.fromEntries(ABILITIES.map((a) => [a, abilityName(a)])) as Record<AbilityKey, string>)
  const ARRAY = [15, 14, 13, 12, 10, 8]
  // 16–18 only when the GM raises the point buy's top score (mirror of build.POINT_COST_HIGH).
  const COST: Record<number, number> = { 8: 0, 9: 1, 10: 2, 11: 3, 12: 4, 13: 5, 14: 7, 15: 9, 16: 11, 17: 13, 18: 16 }
  const STEPS = $derived([t('wiz.stepClass'), t('wiz.stepOrigin'), t('wiz.stepAbilities'), t('wiz.stepChoices'), t('wiz.stepEquipment')])
  const SIMPLE = ['srd-2024_fighter', 'srd-2024_barbarian', 'srd-2024_rogue']
  const DRAFT_KEY = 'frolls.wizardDraft'

  const existing = untrack(() => character)
  const rebuild = existing?.sheet?.build?.classes?.length ? existing.sheet.build : null

  function fresh(): BuildInput {
    return {
      classes: [{ key: 'srd-2024_fighter', subclass: '', level: Number(store.option('start_level')) || 1 }],
      background: '', species: '', lineage: '', base_scores: null, method: 'array', bg_increase: {},
      ability_bonus: {}, ability_override: {}, choices: {}, equipment: { class: 'A', background: 'A' }, size: null,
    }
  }
  function loadDraft(): BuildInput | null {
    if (existing) return null
    try {
      const raw = localStorage.getItem(DRAFT_KEY)
      return raw ? { ...fresh(), ...(JSON.parse(raw) as Partial<BuildInput>) } : null
    } catch {
      return null
    }
  }

  let draft = $state<BuildInput>(
    rebuild
      ? { classes: rebuild.classes.map((c) => ({ ...c })), background: rebuild.background, species: rebuild.species,
          lineage: rebuild.lineage, base_scores: rebuild.base_scores, method: rebuild.method, bg_increase: { ...rebuild.bg_increase },
          ability_bonus: { ...(rebuild.ability_bonus ?? {}) }, ability_override: { ...(rebuild.ability_override ?? {}) },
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
  /** Players may write their own species and backgrounds (option player_homebrew). */
  const canWrite = $derived(store.isGm || store.option<boolean>('player_homebrew') !== false)
  let writing = $state<'species' | 'background' | null>(null)
  const rec = $derived(cls ? cat?.recommended[cls.key.replace('srd-2024_', '')] : undefined)
  const methods = $derived.by(() => {
    const allowed = store.option<string>('ability_scores')
    const m: BuildInput['method'][] = ['array', 'buy']
    if (store.isGm || allowed === 'roll' || allowed === 'any') m.push('roll')
    if (store.isGm || allowed === 'any') m.push('manual')
    return m
  })
  const buyMax = $derived(Number(store.option('point_buy_max')) || 15)
  const budget = $derived(Number(store.option('point_buy_points')) || 27)
  const buyValues = $derived(Array.from({ length: buyMax - 7 }, (_, i) => 8 + i))
  const points = $derived(draft.base_scores ? ABILITIES.reduce((n, a) => n + (COST[draft.base_scores![a]] ?? 99), 0) : 0)
  /** Bonus and override scores: the GM's, or everyone's when typed scores are allowed. */
  const canCustomize = $derived(store.isGm || store.option<string>('ability_scores') === 'any')
  const parts = $derived(preview?.abilities ?? null)
  const pool = $derived(draft.method === 'roll' ? (store.rolledScores ?? []) : ARRAY)
  const modOf = (score: number) => Math.floor((score - 10) / 2)
  const stepChoices = $derived((preview?.choices ?? []).filter((c) => c.id !== 'species:lineage'))
  const pendingCount = $derived(preview?.pending.length ?? 0)
  /** The step where each pending choice is made. */
  const stepOf = (id: string) => (id === 'species:lineage' || id === 'background:increase' ? 1 : id === 'abilities' ? 2 : 3)
  const pendingHere = $derived((preview?.pending ?? []).filter((c) => stepOf(c.id) === step).length)
  /** Primary abilities in the reader's language ("Strength or Dexterity"). */
  function primaryOf(text: string): string {
    const names: Record<string, AbilityKey> = { strength: 'str', dexterity: 'dex', constitution: 'con', intelligence: 'int', wisdom: 'wis', charisma: 'cha' }
    return text.replace(/\b(Strength|Dexterity|Constitution|Intelligence|Wisdom|Charisma)\b/g, (w) => abilityName(names[w.toLowerCase()]))
      .replace(/\band\b/, t('wiz.and')).replace(/\bor\b/, t('wiz.or'))
  }
  // The species' traits and the background's feat: their rules texts for the details (and the
  // game's own species and backgrounds: their descriptions).
  $effect(() => {
    const refs = [...(species?.traits.map((tr) => tr.key) ?? []), ...(background?.feat ? [background.feat] : []),
      ...(species?.homebrew ? [species.key] : []), ...(background?.homebrew ? [background.key] : [])]
    if (refs.length) store.loadTexts(refs)
  })

  $effect(() => {
    void store.loadCatalog()
  })

  // Live preview, debounced; the draft is kept for later (new characters only).
  $effect(() => {
    const snapshot = $state.snapshot(draft) as BuildInput
    const id = existing?.id ?? null
    const timer = setTimeout(() => {
      store.previewBuild(snapshot, id)
      if (!existing) {
        try {
          localStorage.setItem(DRAFT_KEY, JSON.stringify(snapshot))
        } catch {
          /* not remembered */
        }
      }
    }, 150)
    return () => clearTimeout(timer)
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
        ability_bonus: { ...(p.build.ability_bonus ?? {}) },
        ability_override: { ...(p.build.ability_override ?? {}) },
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

  /** Point buy: a score is offered when the points left pay for it. */
  const affordable = (a: AbilityKey, v: number) => points - (COST[draft.base_scores?.[a] ?? 8] ?? 0) + COST[v] <= budget
  /** Array / roll: the other ability that holds a value now ('' = free). */
  function holder(a: AbilityKey, v: number): string {
    const other = ABILITIES.find((x) => x !== a && draft.base_scores?.[x] === v)
    return other ? abilityShort(other) : ''
  }

  function setCustom(field: 'ability_bonus' | 'ability_override', a: AbilityKey, raw: string) {
    const next = { ...draft[field] }
    const n = Math.round(Number(raw))
    const lo = field === 'ability_bonus' ? -10 : 1
    const hi = field === 'ability_bonus' ? 10 : 30
    if (raw.trim() === '' || !Number.isFinite(n) || (field === 'ability_bonus' && n === 0)) delete next[a]
    else next[a] = Math.max(lo, Math.min(hi, n))
    draft[field] = next
  }

  function pick(c: BuildChoice, keys: string[]) {
    if (c.id.endsWith(':subclass')) {
      const i = draft.classes.findIndex((x) => x.key.endsWith(c.id.split(':')[0]))
      if (i >= 0) draft.classes[i].subclass = keys[0] ?? ''
      return
    }
    draft.choices = { ...draft.choices, [c.id]: keys }
  }
  const subclassOf = (id: string) => draft.classes.find((x) => x.key.endsWith(id.split(':')[0]))?.subclass ?? ''

  function suggest(c: BuildChoice) {
    const names = c.id.endsWith(':cantrips') ? rec?.cantrips : c.id.endsWith(':spells') ? rec?.spells : c.id.endsWith(':skills') ? null : null
    let keys: string[] = []
    if (names) keys = names.map((n) => c.options.find((o) => o.name === n)?.key).filter((k): k is string => !!k)
    if (c.id.endsWith(':skills') && rec) keys = rec.skills.filter((s) => c.options.some((o) => o.key === s))
    keys = [...keys, ...c.options.map((o) => o.key).filter((k) => !keys.includes(k))].slice(0, c.count)
    draft.choices = { ...draft.choices, [c.id]: keys }
  }

  function create() {
    store.build($state.snapshot(draft) as BuildInput, { characterId: existing?.id ?? null, name: name.trim() || t('wiz.new'), avatar: existing?.avatar ?? null, place })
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
  const skillLabel = (key: string) => lookup(`skill.${key.replace(/^srd-2024_/, '')}`) ?? itemName(key)
  const featName = (key: string) => cat?.feats.find((f) => f.key === key)?.name ?? itemName(key)

  function onKey(e: KeyboardEvent) {
    const field = (e.target as HTMLElement).closest('input, textarea, select')
    if (e.key === 'Enter' && !field) {
      e.preventDefault()
      step = Math.max(0, Math.min(4, step + (e.shiftKey ? -1 : 1)))
    }
  }
</script>

<Dialog title={t('wiz.title')} size="xl" {onClose} onkey={onKey} closeOnBackdrop={false}>
  {#snippet header()}
    <strong>{existing ? t('wiz.rebuild', { name: existing.name }) : t('wiz.new')}</strong>
    {#if pendingCount}
      <button class="badge warn" title={t('wiz.pendingGo', { list: (preview?.pending ?? []).map((c) => c.label).join(', ') })}
        onclick={() => (step = stepOf(preview!.pending[0].id))}>⚠ {t('cs.pending', { n: pendingCount })}</button>
    {/if}
  {/snippet}
  <div class="cols">
    <nav class="rail">
      {#each STEPS as s, i (s)}
        <button class:active={step === i} onclick={() => (step = i)}><span class="num">{i + 1}</span>{s}
          {#if (preview?.pending ?? []).some((c) => stepOf(c.id) === i)}<i class="dot" title={t('cs.pendingTitle')}></i>{/if}</button>
      {/each}
    </nav>

    <section class="step">
      {#if !cat}
        <p class="muted">{t('common.loading')}</p>
      {:else if step === 0}
        <div class="row">
          <label>{t('s5.level')} <input type="number" min="1" max="20" value={draft.classes[0].level} aria-label={t('s5.level')}
            onchange={(e) => (draft.classes[0].level = Math.max(1, Math.min(20, Math.round(Number(e.currentTarget.value)) || 1)))} /></label>
          <button class="btn primary" onclick={quickBuild} title={t('wiz.quickTitle')}>⚡ {t('wiz.quick')}</button>
        </div>
        <div class="cards">
          {#each cat.classes as c (c.key)}
            <button class="card" class:on={draft.classes[0].key === c.key} onclick={() => setClass(c.key)}>
              <b>{c.name}</b>
              <small>d{c.hit_die} · {primaryOf(c.primary)}</small>
              <small class="muted">{c.caster === 'none' ? t('wiz.martial') : c.caster === 'pact' ? t('wiz.pact') : c.caster === 'full' ? t('wiz.fullCaster') : t('wiz.halfCaster')}</small>
              {#if SIMPLE.includes(c.key)}<span class="tag">{t('wiz.simple')}</span>{/if}
            </button>
          {/each}
        </div>

      {:else if step === 1}
        <h4>{t('featSrc.species')}</h4>
        <div class="cards">
          {#each cat.species as s (s.key)}
            <button class="card" class:on={draft.species === s.key} onclick={() => { draft.species = s.key; draft.lineage = ''; draft.size = null }}>
              <b>{#if s.homebrew}<span title={t('wiz.homebrew')}>🏠 </span>{/if}{s.name}</b>
              <small>{feetLabel(s.speed, store.measurement === 'metric')} · {orList(s.sizes.map((z) => sizeName(z.toLowerCase())))}</small>
              <small class="muted">{s.traits.map((tr) => tr.name).join(', ')}</small>
            </button>
          {/each}
          {#if canWrite}
            <button class="card write" data-testid="write-species" onclick={() => (writing = 'species')}><b>{t('origin.writeSpecies')}</b></button>
          {/if}
        </div>
        {#if species?.lineages.length}
          <label class="row">{t('wiz.lineage')}
            <select value={draft.lineage} aria-label={t('wiz.lineage')} onchange={(e) => (draft.lineage = e.currentTarget.value)}>
              <option value="">—</option>
              {#each species.lineages as l (l.key)}<option value={l.key}>{l.name}{l.notes ? ` — ${l.notes}` : ''}</option>{/each}
            </select></label>
          {@const lin = species.lineages.find((l) => l.key === draft.lineage)}
          {#if lin}
            <div class="details" data-testid="lineage-details">
              <b>{lin.name}</b>{#if lin.notes}<span> · {lin.notes}</span>{/if}
              {#if lin.spells?.length}<ul>{#each lin.spells as sp (sp.level + sp.name)}<li><small class="muted">{t('wiz.levelN', { n: sp.level })}</small> {sp.name}</li>{/each}</ul>{/if}
            </div>
          {/if}
        {/if}
        {#if species}
          <details class="details">
            <summary>{t('wiz.traits', { name: species.name })}</summary>
            {#if species.homebrew && store.ruleTexts[species.key]}<div class="md">{@html minimd(store.ruleTexts[species.key])}</div>{/if}
            {#each species.traits as tr (tr.key)}
              <p><b>{tr.name}.</b></p>{#if store.ruleTexts[tr.key]}<div class="md">{@html minimd(store.ruleTexts[tr.key])}</div>{/if}
            {/each}
          </details>
        {/if}
        {#if species && species.sizes.length > 1}
          <label class="row">{t('s5.size')}
            <select value={draft.size ?? species.sizes[species.sizes.length - 1]} aria-label={t('s5.size')}
              onchange={(e) => (draft.size = e.currentTarget.value as 'small' | 'medium')}>
              {#each species.sizes as z (z)}<option value={z}>{sizeName(z.toLowerCase())}</option>{/each}
            </select></label>
        {/if}

        <h4>{t('featSrc.background')}</h4>
        <div class="cards">
          {#each cat.backgrounds as b (b.key)}
            <button class="card" class:on={draft.background === b.key} onclick={() => { draft.background = b.key; draft.bg_increase = {} }}>
              <b>{#if b.homebrew}<span title={t('wiz.homebrew')}>🏠 </span>{/if}{b.name}</b>
              <small>{b.abilities.map((a) => abilityShort(a)).join(' · ')}</small>
              <small class="muted">{featName(b.feat)}{b.feat_option ? ` (${b.feat_option})` : ''} · {b.skills.map(skillLabel).join(', ')}</small>
            </button>
          {/each}
          {#if canWrite}
            <button class="card write" data-testid="write-background" onclick={() => (writing = 'background')}><b>{t('origin.writeBackground')}</b></button>
          {/if}
        </div>
        {#if background}
          {#if background.homebrew && store.ruleTexts[background.key]}
            <div class="details md" data-testid="background-text">{@html minimd(store.ruleTexts[background.key])}</div>
          {/if}
          <div class="row">
            <span>{t('wiz.increase')}</span>
            <span class="picks">
              {#each background.abilities as a (a)}
                <label>{abilityShort(a)}
                  <select value={draft.bg_increase[a] ?? 0} aria-label={t('wiz.increaseOne', { ability: NAMES[a] })}
                    onchange={(e) => setIncrease(a, Number(e.currentTarget.value) as 0 | 1 | 2)}>
                    <option value={0}>+0</option><option value={1}>+1</option><option value={2}>+2</option>
                  </select></label>
              {/each}
              <button class="btn small" onclick={recommendedIncrease}>{t('wiz.recommended')}</button>
            </span>
          </div>
          {#if store.ruleTexts[background.feat]}
            <details class="details">
              <summary>{featName(background.feat)}{background.feat_option ? ` (${background.feat_option})` : ''}</summary>
              <div class="md">{@html minimd(store.ruleTexts[background.feat])}</div>
            </details>
          {/if}
        {/if}
      {:else if step === 2}
        <div class="tabs">
          {#each methods as m (m)}
            <button class:active={draft.method === m} onclick={() => setMethod(m)}>
              {m === 'array' ? t('wiz.array') : m === 'buy' ? t('wiz.buy') : m === 'roll' ? t('wiz.roll') : t('wiz.manual')}</button>
          {/each}
        </div>
        <p class="muted hint">{draft.method === 'array' ? t('wiz.arrayHelp') : draft.method === 'buy' ? t('wiz.buyHelp', { points: budget, max: buyMax }) : draft.method === 'roll' ? t('wiz.rollHelp') : t('wiz.manualHelp')}</p>
        <div class="row">
          {#if draft.method === 'roll'}
            <button class="btn small" onclick={() => store.send({ type: 'char.roll_abilities' })}>🎲 {t('wiz.rollChat')}</button>
            {#if store.rolledScores}<span>{t('wiz.rolled')} <b>{store.rolledScores.join(', ')}</b></span>{/if}
          {/if}
          {#if draft.method === 'buy'}
            <span class="budget" class:over={points > budget} data-testid="points-left">{t('wiz.pointsLeft')} <b>{budget - points}</b> / {budget}</span>
          {/if}
          {#if draft.method === 'array' || draft.method === 'roll'}
            <button class="btn small" onclick={autoAssign}>{t('wiz.auto')}</button>
          {/if}
        </div>
        <div class="agrid">
          {#each ABILITIES as a (a)}
            {@const base = draft.base_scores?.[a]}
            {@const part = parts?.[a]}
            <div class="abox" data-ability={a}>
              <span class="ab">{NAMES[a]}</span>
              {#if draft.method === 'array' || draft.method === 'roll'}
                <select value={base ?? ''} aria-label={t('s5.score', { ability: NAMES[a] })} onchange={(e) => assignValue(a, Number(e.currentTarget.value))}>
                  <option value="" disabled>—</option>
                  {#each pool as v, i (i)}{@const who = holder(a, v)}<option value={v}>{who ? t('wiz.usedBy', { n: v, ability: who }) : v}</option>{/each}
                </select>
              {:else if draft.method === 'buy'}
                <select value={base ?? 8} aria-label={t('s5.score', { ability: NAMES[a] })}
                  onchange={(e) => draft.base_scores && (draft.base_scores[a] = Number(e.currentTarget.value))}>
                  {#each buyValues as v (v)}
                    <option value={v} disabled={!affordable(a, v)}>{t('wiz.costPts', { n: v, cost: COST[v] })}</option>
                  {/each}
                </select>
              {:else}
                <input type="number" min="1" max="20" value={base ?? 10} aria-label={t('s5.score', { ability: NAMES[a] })}
                  onchange={(e) => draft.base_scores && (draft.base_scores[a] = Math.max(1, Math.min(20, Math.round(Number(e.currentTarget.value)) || 10)))} />
              {/if}
              <b class="total" title={t('wiz.colTotal')}>{part?.total ?? '—'}</b>
              <span class="mod">{part ? signed(modOf(part.total)) : ''}</span>
            </div>
          {/each}
        </div>

        <h4>{t('wiz.summary')}</h4>
        <ul class="sum" data-testid="ability-summary">
          {#each ABILITIES as a (a)}
            {@const part = parts?.[a]}
            <li>
              <span class="sum-name">{NAMES[a]}</span>
              <b class="sum-total">{part?.total ?? '—'}</b>
              <span class="sum-mod">{part ? signed(modOf(part.total)) : ''}</span>
              <span class="sum-eq">
                {#if part?.override}
                  <span class="chip set">{t('wiz.partOverride', { n: part.override })}</span>
                {:else if part}
                  <span class="chip">{t('wiz.partBase', { n: part.base })}</span>
                  {#if part.background}<span class="chip">{t('wiz.partBackground', { n: part.background })}</span>{/if}
                  {#if part.asi}<span class="chip">{t('wiz.partAsi', { n: part.asi })}</span>{/if}
                  {#if part.feats}<span class="chip">{t('wiz.partFeats', { n: part.feats })}</span>{/if}
                  {#if part.set}<span class="chip set">{t('wiz.partItemSet', { n: part.set })}</span>{:else if part.items}<span class="chip">{t('wiz.partItems', { n: part.items })}</span>{/if}
                  {#if part.misc}<span class="chip">{t('wiz.partOther', { n: signed(part.misc) })}</span>{/if}
                {/if}
              </span>
              {#if canCustomize}
                <label class="sum-edit" title={t('wiz.otherHelp')}>{t('wiz.colOther')}
                  <input class="tiny" type="number" min="-10" max="10" value={draft.ability_bonus[a] ?? ''} placeholder="0"
                    aria-label={t('wiz.otherOne', { ability: NAMES[a] })} onchange={(e) => setCustom('ability_bonus', a, e.currentTarget.value)} /></label>
                <label class="sum-edit" title={t('wiz.overrideHelp')}>{t('wiz.colOverride')}
                  <input class="tiny" type="number" min="1" max="30" value={draft.ability_override[a] ?? ''} placeholder="—"
                    aria-label={t('wiz.overrideOne', { ability: NAMES[a] })} onchange={(e) => setCustom('ability_override', a, e.currentTarget.value)} /></label>
              {/if}
            </li>
          {/each}
        </ul>
        <p class="muted hint">{t('wiz.capHint')}</p>
        {#if !draft.background}
          <p class="muted hint">{t('wiz.bgHint')} <button class="link" onclick={() => (step = 1)}>{t('wiz.stepOrigin')}</button></p>
        {:else if !Object.keys(draft.bg_increase).length}
          <p class="warn hint">{t('wiz.bgIncreaseHint')} <button class="link" onclick={() => (step = 1)}>{t('wiz.stepOrigin')}</button></p>
        {/if}

      {:else if step === 3}
        <BuildChoices choices={stepChoices} picks={draft.choices} {subclassOf} errors={preview?.errors ?? []} onpick={pick} onsuggest={suggest} />

      {:else}
        {#if !existing}
          {#if cls}
            <h4>{t('wiz.equipment', { name: cls.name })}</h4>
            <label class="pack"><input type="radio" checked={draft.equipment.class !== 'B'} onchange={() => (draft.equipment = { ...draft.equipment, class: 'A' })} />
              {cls.equipment.A.map(([k, q]) => `${q > 1 ? `${q} ` : ''}${itemName(k)}`).join(', ')}, {cls.equipment.A_gp} {t('coin.gp')}</label>
            <label class="pack"><input type="radio" checked={draft.equipment.class === 'B'} onchange={() => (draft.equipment = { ...draft.equipment, class: 'B' })} /> {cls.equipment.B_gp} {t('coin.gp')}</label>
          {/if}
          {#if background}
            <h4>{t('wiz.equipment', { name: background.name })}</h4>
            <label class="pack"><input type="radio" checked={draft.equipment.background !== 'B'} onchange={() => (draft.equipment = { ...draft.equipment, background: 'A' })} />
              {background.equipment.A.map(([k, q]) => `${q > 1 ? `${q} ` : ''}${itemName(k)}`).join(', ')}, {background.equipment.A_gp} {t('coin.gp')}</label>
            <label class="pack"><input type="radio" checked={draft.equipment.background === 'B'} onchange={() => (draft.equipment = { ...draft.equipment, background: 'B' })} /> {background.equipment.B_gp} {t('coin.gp')}</label>
          {/if}
        {/if}
        <label class="row">{t('common.name')} <input bind:value={name} maxlength="120" placeholder="Mira Thorne" aria-label={t('wiz.name')} /></label>
        {#if !existing}<label class="row"><input type="checkbox" bind:checked={place} /> {t('wiz.place')}</label>{/if}
        <div class="row end">
          <button class="btn primary" onclick={create} disabled={!!preview?.errors.length}
            title={preview?.errors[0]?.message ?? ''}>{existing ? t('wiz.save') : t('wiz.create')}</button>
        </div>
      {/if}
      <div class="nav">
        <button class="btn small" disabled={step === 0} onclick={() => (step -= 1)}>{t('wiz.back')}</button>
        <span class="row">
          {#if existing && step < 4}
            <button class="btn small primary" onclick={create} disabled={!!preview?.errors.length}
              title={preview?.errors[0]?.message ?? ''}>{t('wiz.save')}</button>
          {/if}
          {#if step < 4}<button class="btn small" onclick={() => (step += 1)}>{pendingHere ? t('wiz.skip') : t('wiz.next')}</button>{/if}
        </span>
      </div>
    </section>

    <aside class="summary">
      {#if preview}
        {@const s = preview.sheet}
        <b>{name || t('wiz.new')}</b>
        <small class="muted">{s.classes} · {s.species || t('wiz.noSpecies')} · {s.background || t('wiz.noBackground')}</small>
        <div class="big">
          <span title={preview.derived.ac_formula ?? ''}><small>{t('gm.ac')}</small>{s.ac}</span>
          <span><small>{t('gm.hp')}</small>{s.hp.max}</span>
          <span><small>{t('play.init')}</small>{signed(preview.derived.initiative)}</span>
          <span><small>{t('gm.speedTitle')}</small>{feetLabel(s.speed, store.measurement === 'metric')}</span>
        </div>
        <div class="abl">
          {#each ABILITIES as a (a)}<span><small>{abilityShort(a)}</small>{#if draft.base_scores}{s.abilities[a]}<em>{signed(preview.derived.modifiers[a])}</em>{:else}<span title={t('wiz.beforeScores')}>{draft.bg_increase[a] ? signed(draft.bg_increase[a]) : '—'}</span>{/if}</span>{/each}
        </div>
        <small class="muted">{t('wiz.saves', { list: s.save_proficiencies.map((x) => abilityShort(x)).join(', ') })}</small>
        <small class="muted">{t('wiz.skills', { list: Object.keys(s.skills).map(skillLabel).join(', ') || '—' })}</small>
        {#if s.attacks.length}
          <h5>{t('wiz.attacks')}</h5>
          {#each s.attacks.slice(0, 5) as a (a.id)}<small>{a.name} {signed(preview.derived.attacks[a.id]?.to_hit)} · {preview.derived.attacks[a.id]?.damage}</small>{/each}
        {/if}
        {#if s.spells.length}<h5>{t('play.spells')}</h5><small>{s.spells.map((x) => x.name).join(', ')}</small>{/if}
        {#if preview.errors.length}<p class="warn">{preview.errors[0].message}</p>{/if}
      {:else}
        <p class="muted">{t('wiz.pickClass')}</p>
      {/if}
    </aside>
  </div>
</Dialog>

{#if writing}
  <OriginForm kind={writing} onClose={() => (writing = null)}
    onSaved={(key) => { if (writing === 'species') { draft.species = key; draft.lineage = ''; draft.size = null } else { draft.background = key; draft.bg_increase = {} } }} />
{/if}

<style>
  .badge.warn,
  .warn {
    color: var(--danger);
  }
  .cols {
    height: min(600px, 78vh);
    display: grid;
    grid-template-columns: max-content minmax(0, 1fr) 240px;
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
    white-space: nowrap;
  }
  .rail button.active {
    background: var(--surface-3);
    color: var(--text);
  }
  .num {
    flex: none;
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
  .picks {
    display: flex;
    align-items: center;
    gap: 8px;
    white-space: nowrap;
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
  .card.write {
    justify-content: center;
    border-style: dashed;
    color: var(--text-muted);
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
  .hint {
    margin: 0;
    font-size: 0.8rem;
  }
  .budget {
    padding: 2px 10px;
    border-radius: 999px;
    border: 1px solid var(--accent);
  }
  .budget.over {
    border-color: var(--danger);
    color: var(--danger);
  }
  .agrid {
    display: grid;
    grid-template-columns: repeat(auto-fill, minmax(118px, 1fr));
    gap: 6px;
  }
  .abox {
    display: flex;
    flex-direction: column;
    align-items: center;
    gap: 4px;
    padding: 8px 6px;
    border: 1px solid var(--border);
    border-radius: 12px;
    background: var(--surface-2);
  }
  .abox .ab {
    font-size: 0.72rem;
    text-transform: uppercase;
    letter-spacing: 0.04em;
    color: var(--text-muted);
  }
  .abox select,
  .abox input {
    width: 100%;
  }
  .total {
    font-size: 1.4rem;
    line-height: 1;
  }
  .mod {
    font-size: 0.8rem;
    color: var(--accent-3);
  }
  .sum {
    list-style: none;
    margin: 0;
    padding: 0;
    display: flex;
    flex-direction: column;
    gap: 4px;
  }
  .sum li {
    display: grid;
    grid-template-columns: 110px 34px 34px 1fr auto auto;
    align-items: center;
    gap: 8px;
    padding: 4px 8px;
    border-radius: calc(var(--radius) - 4px);
    background: var(--surface-2);
    border: 1px solid var(--border);
  }
  .sum-name {
    font-weight: 600;
  }
  .sum-total {
    font-size: 1.05rem;
    text-align: center;
  }
  .sum-mod {
    color: var(--text-muted);
    text-align: center;
  }
  .sum-eq {
    display: flex;
    flex-wrap: wrap;
    gap: 4px;
  }
  .sum .chip {
    font-size: 0.75rem;
    padding: 1px 7px;
    border-radius: 999px;
    border: 1px solid var(--border);
    color: var(--text-muted);
    white-space: nowrap;
  }
  .sum .chip.set {
    color: var(--accent);
    border-color: var(--accent);
  }
  .sum-edit {
    display: flex;
    align-items: center;
    gap: 4px;
    font-size: 0.72rem;
    color: var(--text-muted);
  }
  .tiny {
    width: 52px;
  }
  .link {
    border: none;
    background: none;
    color: var(--accent);
    cursor: pointer;
    padding: 0;
    font: inherit;
    text-decoration: underline;
  }
  .dot {
    width: 7px;
    height: 7px;
    border-radius: 50%;
    background: var(--danger);
  }
  .details {
    padding: 6px 8px;
    border-radius: 8px;
    background: var(--surface-2);
    font-size: 0.82rem;
  }
  .details summary {
    cursor: pointer;
  }
  .details ul {
    margin: 4px 0 0;
    padding-left: 16px;
  }
  .badge.warn {
    border: none;
    background: none;
    cursor: pointer;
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
