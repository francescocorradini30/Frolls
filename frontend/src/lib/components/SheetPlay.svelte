<script lang="ts">
  import { abilityName, abilityShort, lookup, masteryName, num, skillName, t } from '../i18n/index.svelte'
  import type { AbilityKey, Character, RollMode, Sheet, SheetAttack, SheetFeature, SheetItem, SheetRollKind, SheetSpell, SheetUse } from '../net/protocol'
  import { store } from '../state/game.svelte'
  import { minimd } from '../util/minimd'
  import InventoryTab from './InventoryTab.svelte'

  /** Play mode of a 5e sheet: everything clickable, nothing to type. Edit mode is Sheet5e. */
  let { character }: { character: Character } = $props()

  const ABILITIES = $derived<{ key: AbilityKey; short: string; name: string }[]>(
    (['str', 'dex', 'con', 'int', 'wis', 'cha'] as AbilityKey[]).map((key) => ({ key, short: abilityShort(key), name: abilityName(key) })),
  )
  // Mirror of SKILLS in backend/app/rules5e/data.py.
  const SKILLS: [string, AbilityKey][] = [
    ['acrobatics', 'dex'], ['animal_handling', 'wis'], ['arcana', 'int'], ['athletics', 'str'],
    ['deception', 'cha'], ['history', 'int'], ['insight', 'wis'], ['intimidation', 'cha'],
    ['investigation', 'int'], ['medicine', 'wis'], ['nature', 'int'], ['perception', 'wis'],
    ['performance', 'cha'], ['persuasion', 'cha'], ['religion', 'int'], ['sleight_of_hand', 'dex'],
    ['stealth', 'dex'], ['survival', 'wis'],
  ]
  type Cost = 'action' | 'bonus' | 'reaction' | 'other'
  const COSTS = $derived<[Cost, string][]>([
    ['action', t('tracker.action')],
    ['bonus', t('play.bonusAction')],
    ['reaction', t('tracker.reaction')],
    ['other', t('play.other')],
  ])

  const sheet = $derived(character.sheet!)
  const d = $derived(character.derived)
  const editable = $derived(store.canEditCharacter(character))
  const metric = $derived(store.measurement === 'metric')
  const hasSpells = $derived(!!sheet.spellcasting.ability || sheet.spells.length > 0)
  let tab = $state<'actions' | 'spells' | 'inventory' | 'features'>('actions')
  let open = $state<string | null>(null)

  const label = (key: string) => key.replace(/_/g, ' ').replace(/\b\w/g, (c) => c.toUpperCase())
  const signed = (n: number | null | undefined) => (n === null || n === undefined ? '—' : n >= 0 ? `+${n}` : `${n}`)
  const dist = (ft: number) => (metric ? `${num(Math.round((ft / 5) * 1.5 * 10) / 10)} m` : `${ft} ft`)

  function patch(change: (s: Sheet) => void) {
    const next = structuredClone($state.snapshot(sheet)) as Sheet
    change(next)
    store.updateCharacter(character.id, { sheet: next })
  }

  /** Shift-click: advantage; Ctrl-click: disadvantage. */
  function roll(e: MouseEvent, kind: SheetRollKind, key: string | null = null) {
    const mode: RollMode = e.shiftKey ? 'advantage' : e.ctrlKey || e.metaKey ? 'disadvantage' : store.sheetMode
    const before = store.sheetMode
    store.sheetMode = mode
    store.sheetRoll(character.id, kind, key)
    store.sheetMode = before
  }

  const token = () => store.tokenFor(character.id)

  // GM: give the character a feature (homebrew or SRD), kept when the sheet is rebuilt.
  let giving = $state(false)
  let giveQuery = $state('')
  let giveRows = $state<{ key: string; name: string; sub: string; homebrew?: boolean }[]>([])

  async function searchGive() {
    const q = giveQuery
    const m = await store.request({ type: 'defs.list', kind: 'feature', query: q, limit: 12 }, 'defs.list')
    if (q === giveQuery) giveRows = m.items
  }

  function give(key: string) {
    patch((s) => (s.granted = [...new Set([...(s.granted ?? []), key])]))
    giving = false
    giveQuery = ''
  }

  function ungive(key: string) {
    patch((s) => (s.granted = (s.granted ?? []).filter((k) => k !== key)))
  }

  function attack(e: MouseEvent, a: SheetAttack) {
    const tok = token()
    if (tok) store.startAttack(tok, a)
    else roll(e, 'attack', a.id)
  }

  function use(kind: 'item' | 'feature', id: string, u: SheetUse, name: string) {
    const tok = token()
    if (!tok) return store.toast(t('play.needToken', { character: character.name, name }))
    store.startUse(tok, kind, id, u, name)
  }

  const slotOf = (level: number) => sheet.spellcasting.slots[String(level)] ?? { max: 0, used: 0 }
  /** Lowest slot level with a slot left, for a levelled spell (Pact Magic counts too). */
  function slotFor(sp: SheetSpell): number | null {
    for (let l = sp.level; l <= 9; l++) if (slotOf(l).max - slotOf(l).used > 0) return l
    const pact = sheet.spellcasting.pact
    if (pact && pact.level >= sp.level && pact.max - pact.used > 0) return pact.level
    return null
  }

  function cast(sp: SheetSpell) {
    const slot = sp.level === 0 || sp.item ? null : slotFor(sp)
    if (sp.level > 0 && slot === null) return store.toast(t('play.noSlots', { name: sp.name }))
    const tok = token()
    if (tok) store.startSpell(tok, sp, slot)
    else store.cast(character.id, sp.id, slot)
  }

  function setSlot(level: number, used: number) {
    patch((s) => {
      const slot = s.spellcasting.slots[String(level)]
      if (slot) slot.used = Math.max(0, Math.min(slot.max, used))
    })
  }

  function setResource(id: string, used: number) {
    patch((s) => {
      const r = s.resources.find((x) => x.id === id)
      if (r) r.used = Math.max(0, Math.min(r.max, used))
    })
  }

  /** Items and features that do something, by what they cost. */
  const usable = $derived.by(() => {
    const out: Record<Cost, { kind: 'item' | 'feature'; id: string; name: string; use: SheetUse; note: string; formula: string }[]> = {
      action: [], bonus: [], reaction: [], other: [],
    }
    const potion = store.option<string>('potion_action') === 'action' ? 'action' : 'bonus'
    for (const it of sheet.inventory as SheetItem[]) {
      if (!it.use) continue
      const cost = it.ref.startsWith('srd-2024_potion') ? potion : it.use.cost
      const note = it.charges ? `${it.charges.max - it.charges.used}/${it.charges.max} charges` : it.qty > 1 ? `×${it.qty}` : ''
      out[cost].push({ kind: 'item', id: it.id, name: it.name, use: it.use, note, formula: it.use.formula ?? '' })
    }
    for (const f of sheet.features as SheetFeature[]) {
      // Features used on a combat card (Indomitable) have no button here.
      if (!f.use || f.use.on) continue
      const r = sheet.resources.find((x) => x.id === f.resource_id)
      // The formula as it is now ("{dice}d8+@wis" -> "1d8+3"), from the server.
      const formula = d?.uses?.[f.id] ?? f.use.formula ?? ''
      out[f.use.cost].push({ kind: 'feature', id: f.id, name: f.name, use: f.use, note: r ? `${r.max - r.used}/${r.max}` : '', formula })
    }
    return out
  })
  const attacksBy = (cost: Cost) =>
    sheet.attacks.filter((a) => (a.cost ?? 'action') === cost || (cost === 'other' && a.cost === 'legendary'))

  const spells = $derived(
    [...sheet.spells]
      .filter((s) => s.level === 0 || s.prepared || s.always_prepared)
      .sort((a, b) => a.level - b.level || a.name.localeCompare(b.name)),
  )
  const spellLevels = $derived([...new Set(spells.map((s) => s.level))])
  const TIME: Record<string, string> = { action: 'A', bonus: 'BA', reaction: 'R', long: '1 min+' }

  const SOURCES = ['class', 'subclass', 'species', 'background', 'feat', 'granted', 'item', 'custom', 'monster'] as const

  function itemName(id: string): string {
    return sheet.inventory.find((i) => i.id === id)?.name ?? ''
  }

  /** "2/3" charges left on the item, or "at will". */
  function itemCharges(sp: SheetSpell): string {
    const it = sheet.inventory.find((i) => i.id === sp.item)
    if (it?.consumed || it?.scroll) return t('ab.left', { n: it.qty })
    if (!sp.item_charges || !it?.charges) return t('ab.atWill')
    return `${it.charges.max - it.charges.used}/${it.charges.max}`
  }
  const features = $derived(SOURCES.map((src) => [src, sheet.features.filter((f) => f.source === src)] as const).filter(([, fs]) => fs.length))

  function expand(id: string, ref: string) {
    open = open === id ? null : id
    if (open && ref) store.loadTexts([ref])
  }
</script>

<div class="play">
  <div class="stats">
    <div class="stat" title={d?.ac_formula ?? t('gm.acTitle')}><small>{t('gm.ac')}</small><b>{sheet.ac}</b></div>
    <div class="stat hp" title={t('gm.hpTitle')}><small>{t('gm.hp')}</small><b>{sheet.hp.current}<span>/{sheet.hp.max}</span></b>
      {#if sheet.hp.temp}<em title={t('play.tempHp')}>+{sheet.hp.temp}</em>{/if}</div>
    <button class="stat" title={t('prompt.initiative')} onclick={(e) => roll(e, 'initiative')}><small>{t('play.init')}</small><b>{signed(d?.initiative)}</b></button>
    <div class="stat"><small>{t('gm.speedTitle')}</small><b>{dist(sheet.speed)}</b></div>
    <div class="stat"><small>{t('play.pb')}</small><b>{signed(d?.proficiency)}</b></div>
    <div class="stat"><small>{t('play.passivePerc')}</small><b>{d?.passive_perception ?? '—'}</b></div>
    {#if sheet.kind === 'pc'}
      <button class="stat star" class:on={sheet.heroic_inspiration} disabled={!editable} aria-pressed={sheet.heroic_inspiration}
        title={t('play.inspirationTitle')} onclick={() => patch((s) => (s.heroic_inspiration = !s.heroic_inspiration))}>
        <small>{t('play.inspiration')}</small><b>★</b></button>
    {/if}
  </div>
  {#if sheet.form}
    <div class="form badge" title={t('play.formTitle')}>{t('play.inForm', { name: sheet.form.name, cr: sheet.form.cr })}</div>
  {/if}
  {#if sheet.kind === 'pc' && sheet.hp.current === 0}
    <div class="death">
      {t('play.deathSaves')}
      <span class="pips ok">{#each [0, 1, 2] as i (i)}<i class:on={i < sheet.death_saves.successes}></i>{/each}</span>
      <span class="pips ko">{#each [0, 1, 2] as i (i)}<i class:on={i < sheet.death_saves.failures}></i>{/each}</span>
      <button class="btn small" onclick={(e) => roll(e, 'death_save')}>{t('prompt.rollDeathSave')}</button>
    </div>
  {/if}

  <div class="cols">
    <aside>
      {#each ABILITIES as a (a.key)}
        <div class="ability">
          <button class="ab" title={t('play.checkTitle', { ability: a.name })} onclick={(e) => roll(e, 'check', a.key)}>
            <span class="short">{a.short}</span><span class="score">{sheet.abilities[a.key]}</span><b>{signed(d?.modifiers[a.key])}</b>
          </button>
          <button class="save" title={t('play.saveTitle', { ability: a.name })} onclick={(e) => roll(e, 'save', a.key)}>
            {t('sb.save', { mod: signed(d?.saves[a.key]) })}{#if sheet.save_proficiencies.includes(a.key)}<i class="prof">●</i>{/if}
          </button>
        </div>
      {/each}
      <h5>{t('sb.skills')}</h5>
      {#each SKILLS as [skill, ab] (skill)}
        <button class="skill" title={`${skillName(skill)} (${abilityShort(ab)})`} onclick={(e) => roll(e, 'skill', skill)}>
          <i class="prof">{sheet.skills[skill] === 2 ? '◆' : sheet.skills[skill] === 1 ? '●' : ''}</i>
          <span>{skillName(skill)}</span><b>{signed(d?.skills[skill])}</b>
        </button>
      {/each}
      {#if sheet.senses || sheet.languages || sheet.proficiencies}
        <h5>{t('play.proficiencies')}</h5>
        {#if sheet.senses}<p class="muted small">{sheet.senses}</p>{/if}
        {#if sheet.languages}<p class="muted small">{t('play.languages', { list: sheet.languages })}</p>{/if}
        {#if sheet.proficiencies}<p class="muted small">{sheet.proficiencies}</p>{/if}
      {/if}
    </aside>

    <main>
      <nav class="tabs">
        <button class:active={tab === 'actions'} onclick={() => (tab = 'actions')}>{t('sb.actions')}</button>
        {#if hasSpells}<button class:active={tab === 'spells'} onclick={() => (tab = 'spells')}>{t('play.spells')}</button>{/if}
        <button class:active={tab === 'inventory'} onclick={() => (tab = 'inventory')}>{t('play.inventory')}</button>
        <button class:active={tab === 'features'} onclick={() => (tab = 'features')}>{t('play.features')}</button>
      </nav>

      {#if tab === 'actions'}
        {#each COSTS as [cost, title] (cost)}
          {@const list = attacksBy(cost)}
          {#if list.length || usable[cost].length}
            <h5>{title}{#if cost === 'action' && (sheet.extra_attack ?? 1) > 1}<span class="muted"> · {t('play.extraAttack', { n: sheet.extra_attack ?? 1 })}</span>{/if}</h5>
            {#each list as a (a.id)}
              {@const da = d?.attacks[a.id]}
              <button class="action" onclick={(e) => attack(e, a)} title={a.notes || a.name}>
                <span class="name">{a.name}</span>
                {#if a.kind === 'attack'}<span class="hit">{signed(da?.to_hit)}</span>
                {:else}<span class="hit">{t('card.dc', { dc: da?.dc ?? 0 })} {a.save ? abilityShort(a.save) : ''}</span>{/if}
                {#if da?.damage}<span class="dmg">{da.damage} {a.damage_type}</span>{/if}
                <span class="range muted">{a.range_normal ? `${dist(a.range_normal)}/${dist(a.range_long ?? a.range_normal)}` : a.reach ? dist(a.reach) : ''}</span>
                {#if a.mastery}<span class="muted tag" title={t('play.masteryTitle')}>{masteryName(a.mastery)}</span>{/if}
              </button>
            {/each}
            {#each usable[cost] as u (u.id)}
              <button class="action" disabled={!editable} onclick={() => use(u.kind, u.id, u.use, u.name)}>
                <span class="name">{u.name}{#if u.note}<small class="muted"> {u.note}</small>{/if}</span>
                {#if u.formula}<span class="dmg">{u.formula} {u.use.kind === 'heal' ? t('play.healing') : u.use.kind === 'temp' ? t('play.tempHpShort') : u.use.damage_type}</span>{/if}
                {#each u.use.effects ?? [] as a, i (i)}<span class="muted tag">{lookup(`effectPreset.${a.effect.preset}`) ?? a.effect.name}</span>{/each}
              </button>
            {/each}
          {/if}
        {/each}
        {#if sheet.resources.length}
          <h5>{t('play.limitedUses')}</h5>
          {#each sheet.resources as r (r.id)}
            <div class="resource">
              <span class="name">{r.name}</span>
              {#if r.max <= 12}
                <span class="pips">
                  {#each Array.from({ length: r.max }, (_, i) => i) as i (i)}
                    {@const left = i < r.max - r.used}
                    <button class="pip" class:on={left} disabled={!editable} aria-label={`${r.name} ${i + 1}`}
                      onclick={() => setResource(r.id, r.used + (left ? 1 : -1))}></button>
                  {/each}
                </span>
              {:else}
                <span><input class="count" type="number" min="0" max={r.max} value={r.max - r.used} disabled={!editable} aria-label={t('play.left', { name: r.name })}
                  onchange={(e) => setResource(r.id, r.max - Math.round(Number(e.currentTarget.value) || 0))} /> / {r.max}</span>
              {/if}
              <small class="muted">{r.reset === 'short' ? t('play.shortRest') : r.reset === 'long' ? t('play.longRest') : ''}</small>
            </div>
          {/each}
        {/if}
        {#if !sheet.attacks.length && !usable.action.length && !usable.bonus.length && !usable.reaction.length && !sheet.resources.length}
          <p class="muted">{t('play.noActions')}</p>
        {/if}

      {:else if tab === 'spells'}
        <p class="muted line">{t('play.spellAttack')} <b>{signed(d?.spell_attack)}</b> · {t('effect.saveDcAria')} <b>{d?.spell_dc ?? '—'}</b></p>
        <div class="slots">
          {#each [1, 2, 3, 4, 5, 6, 7, 8, 9] as level (level)}
            {@const slot = slotOf(level)}
            {#if slot.max}
              <span class="slot"><small>{t('play.lv', { n: level })}</small>
                {#each Array.from({ length: slot.max }, (_, i) => i) as i (i)}
                  {@const left = i < slot.max - slot.used}
                  <button class="pip" class:on={left} disabled={!editable} aria-label={t('play.slotN', { level, n: i + 1 })}
                    onclick={() => setSlot(level, slot.used + (left ? 1 : -1))}></button>
                {/each}
              </span>
            {/if}
          {/each}
          {#if sheet.spellcasting.pact?.max}
            {@const pact = sheet.spellcasting.pact}
            <span class="slot"><small>{t('play.pactLv', { n: pact.level })}</small>
              {#each Array.from({ length: pact.max }, (_, i) => i) as i (i)}
                {@const left = i < pact.max - pact.used}
                <button class="pip" class:on={left} disabled={!editable} aria-label={t('play.pactSlot', { n: i + 1 })}
                  onclick={() => patch((s) => { if (s.spellcasting.pact) s.spellcasting.pact.used = Math.max(0, Math.min(pact.max, pact.used + (left ? 1 : -1))) })}></button>
              {/each}
            </span>
          {/if}
        </div>
        {#each spellLevels as level (level)}
          <h5>{level === 0 ? t('play.cantrips') : t('play.level', { n: level })}</h5>
          {#each spells.filter((s) => s.level === level) as sp (sp.id)}
            <div class="spell-row">
              <button class="action" onclick={() => cast(sp)} title={t('play.cast', { name: sp.name })}>
                <span class="tag time">{TIME[sp.casting_time ?? 'action']}</span>
                <span class="name">{sp.name}{#if sp.item}<small class="muted" title={t('play.fromItem', { name: itemName(sp.item) })}> ◈ {itemCharges(sp)}</small>{/if}{#if sp.concentration}<small title={t('card.concentration')}> ◎</small>{/if}{#if sp.ritual}<small title={t('play.ritual')}> ®</small>{/if}</span>
                {#if sp.damage}<span class="dmg">{sp.damage} {sp.heal ? 'healing' : sp.damage_type}</span>{/if}
                {#if sp.save}<span class="hit">{t('card.save', { ability: abilityShort(sp.save) })}</span>{:else if sp.attack}<span class="hit">{t('play.attack')}</span>{/if}
              </button>
              <button class="mini" aria-label={t('play.about', { name: sp.name })} onclick={() => expand(sp.id, '')}>ⓘ</button>
            </div>
            {#if open === sp.id && sp.description}<div class="text md">{@html minimd(sp.description)}</div>{/if}
          {/each}
        {:else}
          <p class="muted">{t('play.noSpells')}</p>
        {/each}

      {:else if tab === 'inventory'}
        <InventoryTab {character} />

      {:else}
        {#each features as [src, list] (src)}
          <h5>{lookup(`featSrc.${src}`) ?? label(src)}</h5>
          {#each list as f (f.id)}
            {@const r = sheet.resources.find((x) => x.id === f.resource_id)}
            <div class="feature">
              <button class="fname" onclick={() => expand(f.id, f.ref)}>
                {f.name}{#if f.level}<small class="muted"> {t('play.lv', { n: f.level })}</small>{/if}
              </button>
              {#if r}<small class="muted">{r.max - r.used}/{r.max}</small>{/if}
              {#if f.use && !f.use.on}<button class="chip" disabled={!editable} onclick={() => use('feature', f.id, f.use!, f.name)}>{t('play.use')}</button>{/if}
              {#if f.source === 'granted' && store.isGm && f.ref}
                <button class="chip" aria-label={t('play.ungive', { name: f.name })} title={t('play.ungive', { name: f.name })} onclick={() => ungive(f.ref!)}>✕</button>
              {/if}
            </div>
            {#if open === f.id}
              <div class="text md">
                {#if f.text}{@html minimd(f.text)}{:else if f.ref && store.ruleTexts[f.ref]}{@html minimd(store.ruleTexts[f.ref])}{:else}<p class="muted">…</p>{/if}
              </div>
            {/if}
          {/each}
        {:else}
          <p class="muted">{t('play.noFeatures')}</p>
        {/each}
        {#if store.isGm}
          <div class="give">
            {#if giving}
              <!-- svelte-ignore a11y_autofocus -->
              <input type="search" autofocus placeholder={t('play.giveSearch')} aria-label={t('play.giveSearch')} bind:value={giveQuery}
                oninput={() => void searchGive()} onkeydown={(e) => e.key === 'Escape' && (e.stopPropagation(), (giving = false))} />
              <ul>
                {#each giveRows as r (r.key)}
                  <li><button class="row" onclick={() => give(r.key)}>{#if r.homebrew}🏠 {/if}{r.name}{#if r.sub}<small class="muted"> {r.sub}</small>{/if}</button></li>
                {:else}
                  <li class="muted">{t('play.giveNone')}</li>
                {/each}
              </ul>
            {:else}
              <button class="btn small" onclick={() => ((giving = true), void searchGive())}>{t('play.give')}</button>
            {/if}
          </div>
        {/if}
        {#if sheet.notes}<h5>{t('play.notes')}</h5><div class="text md">{@html minimd(sheet.notes)}</div>{/if}
      {/if}
    </main>
  </div>
</div>

<style>
  .play {
    display: flex;
    flex-direction: column;
    gap: 10px;
  }
  .stats {
    display: flex;
    flex-wrap: wrap;
    gap: 6px;
  }
  .stat {
    display: flex;
    flex-direction: column;
    align-items: center;
    min-width: 64px;
    padding: 4px 10px;
    border: 1px solid var(--border);
    border-radius: 10px;
    background: var(--surface-2);
    color: var(--text);
    font: inherit;
  }
  button.stat {
    cursor: pointer;
  }
  button.stat:hover:not(:disabled) {
    border-color: var(--accent);
  }
  .stat small {
    font-size: 0.65rem;
    letter-spacing: 0.06em;
    text-transform: uppercase;
    color: var(--text-muted);
  }
  .stat b {
    font-size: 1.15rem;
  }
  .stat b span {
    font-size: 0.8rem;
    color: var(--text-muted);
  }
  .stat em {
    font-style: normal;
    font-size: 0.75rem;
    color: var(--accent-3);
  }
  .star b {
    color: var(--text-muted);
  }
  .star.on b {
    color: var(--highlight);
  }
  .form {
    align-self: flex-start;
  }
  .death {
    display: flex;
    align-items: center;
    gap: 10px;
  }
  .pips {
    display: inline-flex;
    gap: 3px;
  }
  .pips i {
    width: 10px;
    height: 10px;
    border-radius: 50%;
    border: 1px solid var(--border);
  }
  .pips.ok i.on {
    background: var(--success);
  }
  .pips.ko i.on {
    background: var(--danger);
  }
  .cols {
    display: grid;
    grid-template-columns: 220px minmax(0, 1fr);
    gap: 14px;
  }
  aside {
    display: flex;
    flex-direction: column;
    gap: 2px;
  }
  .ability {
    display: flex;
    gap: 4px;
  }
  .ab,
  .save,
  .skill,
  .action,
  .fname {
    border: none;
    background: none;
    color: var(--text);
    font: inherit;
    cursor: pointer;
    border-radius: 6px;
    text-align: left;
  }
  .ab {
    flex: 1;
    display: grid;
    grid-template-columns: 3ch 3ch 1fr;
    gap: 6px;
    align-items: center;
    padding: 3px 6px;
  }
  .ab .short {
    font-size: 0.75rem;
    color: var(--text-muted);
  }
  .ab .score {
    color: var(--text-muted);
  }
  .save {
    padding: 3px 6px;
    font-size: 0.8rem;
    color: var(--text-muted);
  }
  .skill {
    display: grid;
    grid-template-columns: 1.2em 1fr auto;
    padding: 1px 6px;
    font-size: 0.85rem;
  }
  .ab:hover,
  .save:hover,
  .skill:hover,
  .action:hover:not(:disabled),
  .fname:hover {
    background: var(--surface-3);
  }
  .prof {
    font-style: normal;
    color: var(--accent);
    margin-left: 4px;
  }
  .small {
    font-size: 0.8rem;
    margin: 0;
  }
  h5 {
    margin: 10px 0 2px;
    font-size: 0.7rem;
    letter-spacing: 0.08em;
    text-transform: uppercase;
    color: var(--text-muted);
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
    border-bottom: 2px solid transparent;
    color: var(--text-muted);
  }
  .tabs button.active {
    color: var(--text);
    border-bottom-color: var(--accent);
  }
  .action {
    width: 100%;
    display: flex;
    align-items: center;
    gap: 8px;
    padding: 4px 6px;
  }
  .action .name {
    flex: 1;
    min-width: 0;
  }
  .hit {
    padding: 0 6px;
    border: 1px solid var(--roll-attack);
    border-radius: 999px;
    font-size: 0.8rem;
  }
  .dmg {
    padding: 0 6px;
    border-radius: 999px;
    background: var(--roll-damage);
    color: var(--accent-contrast);
    font-size: 0.8rem;
  }
  .range {
    min-width: 5em;
    text-align: right;
    font-size: 0.8rem;
  }
  .tag {
    font-size: 0.75rem;
  }
  .time {
    min-width: 2.4em;
    color: var(--accent-3);
  }
  .resource,
  .feature,
  .spell-row {
    display: flex;
    align-items: center;
    gap: 8px;
    padding: 2px 6px;
  }
  .resource .name,
  .feature .fname {
    flex: 1;
  }
  .give {
    margin-top: 10px;
    display: flex;
    flex-direction: column;
    gap: 4px;
  }
  .give ul {
    list-style: none;
    margin: 0;
    padding: 0;
    max-height: 220px;
    overflow: auto;
  }
  .give .row {
    width: 100%;
    text-align: left;
    border: none;
    background: none;
    color: var(--text);
    padding: 3px 6px;
    border-radius: 6px;
    cursor: pointer;
  }
  .give .row:hover {
    background: var(--surface-2);
  }
  .pip {
    width: 11px;
    height: 11px;
    padding: 0;
    border-radius: 50%;
    border: 1px solid var(--accent);
    background: none;
    cursor: pointer;
  }
  .pip.on {
    background: var(--accent);
  }
  .count {
    width: 6ch;
  }
  .slots {
    display: flex;
    flex-wrap: wrap;
    gap: 10px;
  }
  .slot {
    display: inline-flex;
    align-items: center;
    gap: 3px;
  }
  .slot small {
    margin-right: 3px;
    color: var(--text-muted);
  }
  .line {
    margin: 6px 0;
  }
  .chip {
    border: 1px solid var(--roll-attack);
    background: none;
    color: var(--text);
    border-radius: 999px;
    padding: 1px 10px;
    font-size: 0.75rem;
    cursor: pointer;
  }
  .mini {
    border: none;
    background: none;
    color: var(--text-muted);
    cursor: pointer;
  }
  .text {
    margin: 0 6px 6px 22px;
    font-size: 0.85rem;
  }
  .md :global(p) {
    margin: 0 0 6px;
  }
  .md :global(table) {
    border-collapse: collapse;
    font-size: 0.8rem;
  }
  .md :global(td),
  .md :global(th) {
    border: 1px solid var(--border);
    padding: 2px 6px;
  }
  @media (max-width: 760px) {
    .cols {
      grid-template-columns: 1fr;
    }
  }
</style>
