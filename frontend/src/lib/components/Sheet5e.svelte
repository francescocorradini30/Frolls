<script lang="ts">
  import { abilityName, abilityShort, damageType, lookup, sizeName, skillName, t } from '../i18n/index.svelte'
  import type { AbilityKey, ActionCost, Area, Character, DamagePart, Sheet, SheetAttack, SheetRollKind, SheetSpell } from '../net/protocol'
  import { store } from '../state/game.svelte'
  import { EFFECT_PRESETS } from '../util/effects'
  import { uid } from '../util/ids'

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
  const DAMAGE_TYPES = ['acid', 'bludgeoning', 'cold', 'fire', 'force', 'lightning', 'necrotic', 'piercing',
    'poison', 'psychic', 'radiant', 'slashing', 'thunder']
  const CRS = ['0', '1/8', '1/4', '1/2', ...Array.from({ length: 30 }, (_, i) => String(i + 1))]
  const SIZES = ['tiny', 'small', 'medium', 'large', 'huge', 'gargantuan'] as const

  const sheet = $derived(character.sheet!)
  const d = $derived(character.derived)
  const editable = $derived(store.canEditCharacter(character))
  /** A built sheet: level, scores, proficiencies, hit points, speed and slots follow from the build. */
  const built = $derived(!!sheet.build?.classes?.length)
  /** Fields computed from the build: only a Rebuild changes them. */
  const fixed = $derived(!editable || built)
  const fixedTitle = $derived(built ? t('s5.fromBuild') : '')
  /** AC comes from the armor worn (or the build) when the server gives its formula. */
  const acComputed = $derived(!!d?.ac_formula)
  const metric = $derived(store.measurement === 'metric')
  let editingAttack = $state<string | null>(null)
  let editingSpell = $state<string | null>(null)
  /** Slot level chosen for each spell's next cast. */
  let castLevel = $state<Record<string, number>>({})
  const LEVELS = [1, 2, 3, 4, 5, 6, 7, 8, 9]

  const slotOf = (level: number) => sheet.spellcasting.slots[String(level)] ?? { max: 0, used: 0 }
  /** Slot levels a spell can be cast with now (its level or higher, with slots left). */
  const castable = (s: SheetSpell) => LEVELS.filter((l) => l >= s.level && slotOf(l).max - slotOf(l).used > 0)
  const spells = $derived([...sheet.spells].sort((a, b) => a.level - b.level || a.name.localeCompare(b.name)))

  function setSlot(level: number, change: (slot: { max: number; used: number }) => void) {
    patch((s) => {
      const slot = s.spellcasting.slots[String(level)] ?? { max: 0, used: 0 }
      change(slot)
      slot.used = Math.min(slot.used, slot.max)
      if (slot.max) s.spellcasting.slots[String(level)] = slot
      else delete s.spellcasting.slots[String(level)]
    })
  }

  function setSpell(id: string, change: (sp: SheetSpell) => void) {
    patch((s) => {
      const sp = s.spells.find((x) => x.id === id)
      if (sp) change(sp)
    })
  }

  function addSpell() {
    const id = uid()
    patch((s) => {
      s.spells.push({
        id, name: 'Spell', level: 1, prepared: true, concentration: false, ritual: false, attack: false,
        save: null, half_on_save: true, damage: '', damage_type: '', upcast: '', duration: '', description: '',
        effects: [],
      })
    })
    editingSpell = id
  }

  function castSpell(s: SheetSpell) {
    if (s.level === 0) return store.cast(character.id, s.id, null)
    const options = castable(s)
    const level = castLevel[s.id] && options.includes(castLevel[s.id]) ? castLevel[s.id] : options[0]
    if (!level) return store.toast(t('play.noSlots', { name: s.name }))
    store.cast(character.id, s.id, level)
  }

  const label = (key: string) => key.replace(/_/g, ' ').replace(/\b\w/g, (c) => c.toUpperCase())
  const signed = (n: number | null | undefined) => (n === null || n === undefined ? '—' : n >= 0 ? `+${n}` : `${n}`)

  /** Change the sheet and send it whole: the server validates it and recomputes the derived values. */
  function patch(change: (s: Sheet) => void) {
    const next = structuredClone($state.snapshot(sheet)) as Sheet
    change(next)
    store.updateCharacter(character.id, { sheet: next })
  }

  const AREAS: Area['shape'][] = ['sphere', 'cylinder', 'emanation', 'cone', 'cube', 'line']

  /** Empty = none; otherwise a whole number of feet. */
  function feet(value: string): number | null {
    if (value.trim() === '') return null
    const n = Math.round(Number(value))
    return Number.isFinite(n) ? Math.min(5000, Math.max(0, n)) : null
  }

  function extraPart(formula: string, type: string): DamagePart[] {
    return formula.trim() ? [{ formula: formula.trim(), type }] : []
  }

  function areaOf(shape: string, size: number, width?: number | null): Area | null {
    if (!shape || !Number.isFinite(size)) return null
    const ft = (v: number, max: number) => Math.min(max, Math.max(5, Math.round(v / 5) * 5))
    const area: Area = { shape: shape as Area['shape'], size_ft: ft(size, 500) }
    if (shape === 'line' && width && Number.isFinite(width) && width > 5) area.width_ft = ft(width, 100)
    return area
  }

  function int(value: string, min: number, max: number, fallback: number): number {
    const n = Math.round(Number(value))
    return Number.isFinite(n) ? Math.min(max, Math.max(min, n)) : fallback
  }

  function roll(kind: SheetRollKind, key: string | null = null) {
    store.sheetRoll(character.id, kind, key)
  }

  function cycleSkill(skill: string) {
    patch((s) => {
      const next = ((s.skills[skill] ?? 0) + 1) % 3
      if (next) s.skills[skill] = next as 1 | 2
      else delete s.skills[skill]
    })
  }

  function toggleSave(a: AbilityKey) {
    patch((s) => {
      s.save_proficiencies = s.save_proficiencies.includes(a)
        ? s.save_proficiencies.filter((x) => x !== a)
        : [...s.save_proficiencies, a]
    })
  }

  function addAttack() {
    const id = uid()
    patch((s) => {
      s.attacks.push({
        id, name: 'Attack', kind: 'attack', ability: 'str', proficient: true, bonus: 0, to_hit: null,
        damage: '1d6', damage_type: 'slashing', add_modifier: true, save: null, dc: null, half_on_save: true,
        range: '', notes: '',
      })
    })
    editingAttack = id
  }

  function setAttack(id: string, change: (a: SheetAttack) => void) {
    patch((s) => {
      const a = s.attacks.find((x) => x.id === id)
      if (a) change(a)
    })
  }

  // Speed is stored in feet; in metric games it is shown and typed in metres (5 ft = 1.5 m).
  const speedShown = $derived(metric ? Math.round((sheet.speed / 5) * 1.5 * 10) / 10 : sheet.speed)
  function toFeet(value: string): number | null {
    const n = Number(value)
    if (value.trim() === '' || !Number.isFinite(n)) return null
    return Math.max(0, Math.min(500, metric ? Math.round(n / 1.5) * 5 : Math.round(n)))
  }
  /** Hand-made sheets keep the typed Speed; a built one keeps it as an override. */
  function setSpeed(value: string) {
    const feet = toFeet(value)
    if (built) patch((s) => (s.overrides.speed = feet))
    else if (feet !== null) patch((s) => (s.speed = feet))
  }
  function setAcOverride(value: string) {
    patch((s) => (s.overrides.ac = value.trim() === '' ? null : int(value, 0, 40, 10)))
  }

  const list = (v: string) => v.split(',').map((x) => x.trim().toLowerCase()).filter(Boolean).slice(0, 20)
  const targetName = $derived(store.sheetTarget ? store.objects.get(store.sheetTarget)?.props.name ?? t('prompt.token') : null)
</script>

<div class="sheet">
  <div class="rollbar">
    <div class="seg" role="radiogroup" aria-label={t('s5.rollMode')}>
      {#each [['normal', t('s5.normal')], ['advantage', t('prompt.adv')], ['disadvantage', t('prompt.dis')]] as [mode, text] (mode)}
        <button class:on={store.sheetMode === mode} role="radio" aria-checked={store.sheetMode === mode}
          onclick={() => (store.sheetMode = mode as typeof store.sheetMode)}>{text}</button>
      {/each}
    </div>
    <label class="check" title={t('s5.gmOnlyTitle')}><input type="checkbox" bind:checked={store.sheetGmOnly} /> {t('s5.toGm')}</label>
    <span class="target">
      🎯
      {#if store.pickingSheetTarget}
        <em>{t('s5.clickToken')}</em>
      {:else if targetName}
        <strong>{targetName}</strong>
        <button class="mini" title={t('s5.noTarget')} onclick={() => (store.sheetTarget = null)}>✕</button>
      {:else}
        <button class="link" onclick={() => (store.pickingSheetTarget = true)}>{t('s5.pickTarget')}</button>
      {/if}
    </span>
  </div>

  {#if built && editable}<p class="muted note" data-testid="built-note">{t('s5.builtNote')}</p>{/if}
  <div class="identity">
    {#if sheet.kind === 'pc'}
      <label title={fixedTitle}>{t('s5.level')} <input type="number" min="1" max="20" value={sheet.level} disabled={fixed}
        onchange={(e) => patch((s) => (s.level = int(e.currentTarget.value, 1, 20, s.level)))} /></label>
      <label class="grow" title={fixedTitle}>{t('cs.class')} <input value={sheet.classes} maxlength="120" disabled={fixed}
        onchange={(e) => patch((s) => (s.classes = e.currentTarget.value))} /></label>
      <label class="grow" title={fixedTitle}>{t('featSrc.species')} <input value={sheet.species} maxlength="120" disabled={fixed}
        onchange={(e) => patch((s) => (s.species = e.currentTarget.value))} /></label>
      <label class="grow" title={fixedTitle}>{t('featSrc.background')} <input value={sheet.background} maxlength="120" disabled={fixed}
        onchange={(e) => patch((s) => (s.background = e.currentTarget.value))} /></label>
    {:else}
      <label>{t('enc.crLabel')} <select value={sheet.cr} disabled={!editable} onchange={(e) => patch((s) => (s.cr = e.currentTarget.value))}>
        {#each CRS as cr (cr)}<option value={cr}>{cr}</option>{/each}</select></label>
      <label class="grow">{t('page.type')} <input value={sheet.creature_type} maxlength="120" disabled={!editable} placeholder={t('s5.typePlaceholder')}
        onchange={(e) => patch((s) => (s.creature_type = e.currentTarget.value))} /></label>
      <span class="stat">{t('award.xp')} <b>{d?.xp ?? '—'}</b></span>
    {/if}
    <label>{t('s5.size')} <select value={sheet.size} disabled={!editable}
      onchange={(e) => patch((s) => (s.size = e.currentTarget.value as Sheet['size']))}>
      {#each SIZES as size (size)}<option value={size}>{sizeName(size)}</option>{/each}</select></label>
  </div>

  <div class="abilities">
    {#each ABILITIES as a (a.key)}
      <div class="ability">
        <span class="short" title={a.name}>{a.short}</span>
        <input class="score" type="number" min="1" max="30" value={sheet.abilities[a.key]} disabled={fixed} title={fixedTitle}
          aria-label={t('s5.score', { ability: a.name })}
          onchange={(e) => patch((s) => (s.abilities[a.key] = int(e.currentTarget.value, 1, 30, s.abilities[a.key])))} />
        <button class="roll mod" title={t('rr.check', { ability: a.name })} onclick={() => roll('check', a.key)}>{signed(d?.modifiers[a.key])}</button>
        <div class="save">
          <button class="dot" class:on={sheet.save_proficiencies.includes(a.key)} disabled={fixed}
            title={fixedTitle || t('s5.saveProfTitle')} aria-label={t('s5.saveProf', { ability: a.name })} onclick={() => toggleSave(a.key)}></button>
          <button class="roll" title={t('rr.save', { ability: a.name })} onclick={() => roll('save', a.key)}>{t('sb.save', { mod: signed(d?.saves[a.key]) })}</button>
        </div>
      </div>
    {/each}
  </div>

  <div class="combat">
    {#if acComputed}
      <label class="box" title={d?.ac_formula ?? ''}>{t('gm.ac')}<b class="big" data-testid="ac-value">{sheet.ac}</b>
        <input class="override" type="number" min="0" max="40" value={sheet.overrides.ac ?? ''} placeholder={t('s5.auto')} disabled={!editable}
          aria-label={t('s5.acOverride')} title={t('s5.acOverrideTitle')} onchange={(e) => setAcOverride(e.currentTarget.value)} /></label>
    {:else}
      <label class="box">{t('gm.ac')}<input type="number" min="0" max="40" value={sheet.ac} disabled={!editable}
        onchange={(e) => patch((s) => (s.ac = int(e.currentTarget.value, 0, 40, s.ac)))} /></label>
    {/if}
    <label class="box">{t('gm.hp')}<span class="hp">
      <input type="number" min="0" value={sheet.hp.current} disabled={!editable} aria-label={t('s5.currentHp')}
        onchange={(e) => patch((s) => (s.hp.current = int(e.currentTarget.value, 0, 9999, s.hp.current)))} />/<input
        type="number" min="0" value={sheet.hp.max} disabled={fixed} aria-label={t('s5.maxHp')} title={fixedTitle}
        onchange={(e) => patch((s) => (s.hp.max = int(e.currentTarget.value, 0, 9999, s.hp.max)))} /></span>
      {#if built}
        <input class="override" type="number" min="-999" max="999" value={sheet.overrides.hp_max_bonus || ''} placeholder="±0" disabled={!editable}
          aria-label={t('s5.hpBonus')} title={t('s5.hpBonusTitle')}
          onchange={(e) => patch((s) => (s.overrides.hp_max_bonus = int(e.currentTarget.value || '0', -999, 999, 0)))} />
      {/if}</label>
    <label class="box">{t('s5.temp')}<input type="number" min="0" value={sheet.hp.temp} disabled={!editable} aria-label={t('play.tempHp')}
      onchange={(e) => patch((s) => (s.hp.temp = int(e.currentTarget.value, 0, 9999, s.hp.temp)))} /></label>
    {#if built}
      <label class="box">{t('s5.speedUnit', { unit: metric ? 'm' : 'ft' })}<b class="big">{speedShown}</b>
        <input class="override" type="number" min="0" step={metric ? 1.5 : 5} disabled={!editable} placeholder={t('s5.auto')}
          value={sheet.overrides.speed == null ? '' : metric ? Math.round((sheet.overrides.speed / 5) * 1.5 * 10) / 10 : sheet.overrides.speed}
          aria-label={t('s5.speedOverride')} title={t('s5.speedOverrideTitle')} onchange={(e) => setSpeed(e.currentTarget.value)} /></label>
    {:else}
      <label class="box">{t('s5.speedUnit', { unit: metric ? 'm' : 'ft' })}<input type="number" min="0" step={metric ? 1.5 : 5} value={speedShown}
        disabled={!editable} onchange={(e) => setSpeed(e.currentTarget.value)} /></label>
    {/if}
    <div class="box">{t('tracker.init')}<button class="roll big" onclick={() => roll('initiative')}>{signed(d?.initiative)}</button></div>
    <div class="box">{t('s5.proficiency')}<b class="big">{signed(d?.proficiency)}</b></div>
    <div class="box">{t('play.passivePerc')}<b class="big">{d?.passive_perception ?? '—'}</b></div>
    <label class="box">{t('s5.exhaustion')}<select value={sheet.exhaustion} disabled={!editable}
      onchange={(e) => patch((s) => (s.exhaustion = Number(e.currentTarget.value)))}>
      {#each [0, 1, 2, 3, 4, 5, 6] as n (n)}<option value={n}>{n}</option>{/each}</select></label>
    {#if sheet.kind === 'pc'}
      <label class="box">{t('s5.hitDice')}<span class="hp">
        <select value={sheet.hit_dice.die} disabled={fixed} title={fixedTitle} aria-label={t('cs.hitDie')}
          onchange={(e) => patch((s) => (s.hit_dice.die = Number(e.currentTarget.value) as 6 | 8 | 10 | 12))}>
          {#each [6, 8, 10, 12] as die (die)}<option value={die}>d{die}</option>{/each}</select>
        <small>{(d?.hit_dice_total ?? 0) - sheet.hit_dice.spent}/{d?.hit_dice_total ?? 0}</small></span></label>
    {/if}
  </div>

  {#if sheet.kind === 'pc'}
    <div class="rest">
      {#if sheet.hp.current === 0}
        <div class="death" aria-label={t('play.deathSaves')}>
          <span>{t('play.deathSaves')}</span>
          <span class="pips ok" title={t('s5.successes')}>{#each [0, 1, 2] as i (i)}<i class:on={i < sheet.death_saves.successes}></i>{/each}</span>
          <span class="pips ko" title={t('s5.failures')}>{#each [0, 1, 2] as i (i)}<i class:on={i < sheet.death_saves.failures}></i>{/each}</span>
          <button class="btn small" onclick={() => roll('death_save')}>{t('prompt.rollDeathSave')}</button>
        </div>
      {/if}
      {#if store.isGm}<button class="btn small" onclick={() => store.sheetRest(character.id, 'hit_die')}
        title={t('s5.hitDieTitle')}>{t('s5.spendHitDie')}</button>{/if}
      <button class="btn small" onclick={() => store.shortRest(character.id)}>{t('gm.shortRest')}</button>
      <button class="btn small" onclick={() => store.sheetRest(character.id, 'long')}
        title={t('s5.longRestTitle')}>{t('gm.longRest')}</button>
    </div>
  {/if}

  {#if sheet.kind === 'pc' && sheet.build?.classes?.length}
  <section>
    <h4>{t('s5.attacks')}</h4>
    <p class="muted" data-testid="pc-attacks-note">{t('s5.pcAttacks')}</p>
  </section>
  {:else}
  <section>
    <h4>{t('s5.attacks')}</h4>
    {#each sheet.attacks as a (a.id)}
      {@const da = d?.attacks[a.id]}
      <div class="attack">
        <span class="name">{a.name}</span>
        {#if a.kind === 'attack'}
          <button class="roll" title={t('s5.attackRoll')} onclick={() => roll('attack', a.id)}>{signed(da?.to_hit)}</button>
        {:else}
          <button class="roll" title={t('s5.showSave')} onclick={() => roll('attack', a.id)}>{t('card.dc', { dc: da?.dc ?? 0 })} {a.save ? abilityShort(a.save) : ''}</button>
        {/if}
        {#if da?.damage}
          <button class="roll" title={t('s5.damageRoll')} onclick={() => roll('damage', a.id)}>{da.damage} {damageType(a.damage_type)}</button>
        {/if}
        {#if editable}
          <button class="mini" title={t('common.edit')} aria-label={t('macros.editOne', { name: a.name })}
            onclick={() => (editingAttack = editingAttack === a.id ? null : a.id)}>✎</button>
        {/if}
      </div>
      {#if editingAttack === a.id && editable}
        <div class="attack-edit">
          <label>{t('common.name')} <input value={a.name} maxlength="120" onchange={(e) => setAttack(a.id, (x) => (x.name = e.currentTarget.value))} /></label>
          <label>{t('s5.kind')} <select value={a.kind} onchange={(e) => setAttack(a.id, (x) => (x.kind = e.currentTarget.value as SheetAttack['kind']))}>
            <option value="attack">{t('s5.attackRoll')}</option><option value="save">{t('sb.saveTitle')}</option>
            <option value="spell">{t('s5.castsSpell')}</option><option value="other">{t('s5.gmResolves')}</option></select></label>
          {#if a.kind === 'spell'}
            <label title={t('s5.spellKeyTitle')}>{t('s5.spellKey')} <input value={a.spell ?? ''} maxlength="80" placeholder="srd-2024_fear"
              onchange={(e) => setAttack(a.id, (x) => (x.spell = e.currentTarget.value.trim()))} /></label>
            <label>{t('s5.spellLevel')} <input type="number" min="1" max="9" value={a.spell_level ?? ''}
              onchange={(e) => setAttack(a.id, (x) => (x.spell_level = e.currentTarget.value === '' ? null : int(e.currentTarget.value, 1, 9, 1)))} /></label>
          {/if}
          <label class="check" title={t('s5.onceTitle')}><input type="checkbox" checked={!!a.once} onchange={(e) => setAttack(a.id, (x) => (x.once = e.currentTarget.checked))} /> {t('s5.once')}</label>
          <label>{t('s5.ability')} <select value={a.ability} onchange={(e) => setAttack(a.id, (x) => (x.ability = e.currentTarget.value as SheetAttack['ability']))}>
            {#each ABILITIES as ab (ab.key)}<option value={ab.key}>{ab.short}</option>{/each}
            <option value="spell">{t('s5.spellcasting')}</option><option value="none">{t('common.none')}</option></select></label>
          {#if a.kind === 'attack'}
            <label class="check"><input type="checkbox" checked={a.proficient} onchange={(e) => setAttack(a.id, (x) => (x.proficient = e.currentTarget.checked))} /> {t('s5.proficient')}</label>
            <label>{t('s5.extraBonus')} <input type="number" value={a.bonus} onchange={(e) => setAttack(a.id, (x) => (x.bonus = int(e.currentTarget.value, -99, 99, 0)))} /></label>
            <label title={t('s5.fixedHitTitle')}>{t('s5.fixedHit')} <input type="number" value={a.to_hit ?? ''}
              onchange={(e) => setAttack(a.id, (x) => (x.to_hit = e.currentTarget.value === '' ? null : int(e.currentTarget.value, -99, 99, 0)))} /></label>
          {:else}
            <label>{t('s5.save')} <select value={a.save ?? ''} onchange={(e) => setAttack(a.id, (x) => (x.save = (e.currentTarget.value || null) as AbilityKey | null))}>
              <option value="">—</option>{#each ABILITIES as ab (ab.key)}<option value={ab.key}>{ab.short}</option>{/each}</select></label>
            <label title={t('s5.fixedDcTitle')}>{t('s5.fixedDc')} <input type="number" value={a.dc ?? ''}
              onchange={(e) => setAttack(a.id, (x) => (x.dc = e.currentTarget.value === '' ? null : int(e.currentTarget.value, 1, 40, 10)))} /></label>
            <label class="check"><input type="checkbox" checked={a.half_on_save} onchange={(e) => setAttack(a.id, (x) => (x.half_on_save = e.currentTarget.checked))} /> {t('s5.halfDamage')}</label>
          {/if}
          <label>{t('card.damage')} <input value={a.damage} maxlength="80" placeholder="1d8" onchange={(e) => setAttack(a.id, (x) => (x.damage = e.currentTarget.value))} /></label>
          <label>{t('page.type')} <select value={a.damage_type} onchange={(e) => setAttack(a.id, (x) => (x.damage_type = e.currentTarget.value))}>
            {#each DAMAGE_TYPES as dt (dt)}<option value={dt}>{damageType(dt)}</option>{/each}</select></label>
          <label class="check"><input type="checkbox" checked={a.add_modifier} onchange={(e) => setAttack(a.id, (x) => (x.add_modifier = e.currentTarget.checked))} /> add modifier to damage</label>
          <label title={t('s5.reachTitle')}>{t('s5.reach')} <input type="number" min="0" value={a.reach ?? ''} placeholder="5"
            onchange={(e) => setAttack(a.id, (x) => (x.reach = feet(e.currentTarget.value)))} /></label>
          <label title={t('s5.rangeTitle')}>{t('s5.rangeFt')}
            <span class="pair">
              <input type="number" min="0" value={a.range_normal ?? ''} aria-label={t('s5.normalRange')}
                onchange={(e) => setAttack(a.id, (x) => (x.range_normal = feet(e.currentTarget.value)))} />
              <input type="number" min="0" value={a.range_long ?? ''} aria-label={t('s5.longRange')}
                onchange={(e) => setAttack(a.id, (x) => (x.range_long = feet(e.currentTarget.value)))} />
            </span></label>
          <label>{t('s5.uses')} <select value={a.cost ?? 'action'} onchange={(e) => setAttack(a.id, (x) => (x.cost = e.currentTarget.value as ActionCost))}>
            <option value="action">{t('tracker.action')}</option><option value="bonus">{t('play.bonusAction')}</option>
            <option value="reaction">{t('tracker.reaction')}</option><option value="legendary">{t('s5.legendary')}</option></select></label>
          <label title={t('s5.rechargeTitle')}>{t('s5.recharge')} <select value={a.recharge ?? ''}
            onchange={(e) => setAttack(a.id, (x) => (x.recharge = e.currentTarget.value ? Number(e.currentTarget.value) : null))}>
            <option value="">—</option>{#each [6, 5, 4, 3, 2] as r (r)}<option value={r}>{r === 6 ? '6' : `${r}–6`}</option>{/each}</select></label>
          <label title={t('s5.extraDamageTitle')}>{t('card.extraDamage')}
            <span class="pair">
              <input value={a.extra_damage?.[0]?.formula ?? ''} maxlength="80" placeholder="1d8" aria-label={t('s5.extraDice')}
                onchange={(e) => setAttack(a.id, (x) => (x.extra_damage = extraPart(e.currentTarget.value, x.extra_damage?.[0]?.type ?? 'acid')))} />
              <select value={a.extra_damage?.[0]?.type ?? ''} aria-label={t('s5.extraType')}
                onchange={(e) => setAttack(a.id, (x) => (x.extra_damage = extraPart(x.extra_damage?.[0]?.formula ?? '', e.currentTarget.value)))}>
                <option value="">—</option>{#each DAMAGE_TYPES as dt (dt)}<option value={dt}>{damageType(dt)}</option>{/each}</select>
            </span></label>
          <label title={t('s5.areaTitle')}>{t('s5.area')}
            <span class="pair">
              <select value={a.area?.shape ?? ''} aria-label={t('s5.areaShape')}
                onchange={(e) => setAttack(a.id, (x) => (x.area = areaOf(e.currentTarget.value, x.area?.size_ft ?? 15)))}>
                <option value="">—</option>{#each AREAS as sh (sh)}<option value={sh}>{lookup(`shape.${sh}`) ?? sh}</option>{/each}</select>
              <input type="number" min="5" step="5" value={a.area?.size_ft ?? ''} aria-label={t('s5.areaSize')}
                onchange={(e) => setAttack(a.id, (x) => (x.area = areaOf(x.area?.shape ?? 'sphere', Number(e.currentTarget.value), x.area?.width_ft)))} />
              {#if a.area?.shape === 'line'}
                <input type="number" min="5" step="5" value={a.area.width_ft ?? 5} aria-label={t('s5.areaWidth')} title={t('s5.areaWidth')}
                  onchange={(e) => setAttack(a.id, (x) => (x.area = areaOf('line', x.area?.size_ft ?? 15, Number(e.currentTarget.value))))} />
              {/if}
            </span></label>
          <label>{t('s5.rangeText')} <input value={a.range} maxlength="120" onchange={(e) => setAttack(a.id, (x) => (x.range = e.currentTarget.value))} /></label>
          <label class="wide">{t('play.notes')} <input value={a.notes} maxlength="2000" onchange={(e) => setAttack(a.id, (x) => (x.notes = e.currentTarget.value))} /></label>
          <button class="btn small danger" onclick={() => patch((s) => (s.attacks = s.attacks.filter((x) => x.id !== a.id)))}>{t('common.remove')}</button>
        </div>
      {/if}
    {:else}
      <p class="muted">{t('s5.noAttacks')}</p>
    {/each}
    {#if editable}<button class="btn small" onclick={addAttack}>{t('s5.addAttack')}</button>{/if}
  </section>
  {/if}

  <section>
    <h4>{t('s5.spellcasting')}</h4>
    <div class="casting">
      <label>{t('s5.ability')}
        <select value={sheet.spellcasting.ability ?? ''} disabled={fixed} title={fixedTitle} aria-label={t('s5.spellAbility')}
          onchange={(e) => patch((s) => (s.spellcasting.ability = (e.currentTarget.value || null) as AbilityKey | null))}>
          <option value="">—</option>
          {#each ABILITIES as ab (ab.key)}<option value={ab.key}>{ab.name}</option>{/each}
        </select>
      </label>
      <span class="stat">{t('effect.saveDcAria')} <b>{d?.spell_dc ?? '—'}</b></span>
      <span class="stat">{t('play.spellAttack')} <b>{signed(d?.spell_attack)}</b></span>
    </div>
    <div class="slots" aria-label={t('s5.slots')}>
      {#each LEVELS as level (level)}
        {@const slot = slotOf(level)}
        <div class="slot">
          <small>{level}</small>
          <input type="number" min="0" max="9" value={slot.max} disabled={fixed} title={fixedTitle} aria-label={t('s5.levelSlots', { level })}
            onchange={(e) => setSlot(level, (sl) => (sl.max = int(e.currentTarget.value, 0, 9, sl.max)))} />
          <span class="pips">
            {#each Array.from({ length: slot.max }, (_, i) => i) as i (i)}
              {@const left = i < slot.max - slot.used}
              <button class="pip" class:on={left} disabled={!editable} title={left ? t('s5.useSlot') : t('s5.slotBack')}
                aria-label={t('play.slotN', { level, n: i + 1 })}
                onclick={() => setSlot(level, (sl) => (sl.used = Math.max(0, sl.used + (left ? 1 : -1))))}></button>
            {/each}
          </span>
        </div>
      {/each}
    </div>
    {#each spells as s (s.id)}
      {@const options = castable(s)}
      <div class="spell">
        <span class="level" title={s.level === 0 ? t('s5.cantrip') : t('play.level', { n: s.level })}>{s.level === 0 ? 'C' : s.level}</span>
        <span class="name">{s.name}
          {#if s.concentration}<small title={t('card.concentration')}>◎</small>{/if}
          {#if s.ritual}<small title={t('play.ritual')}>®</small>{/if}
        </span>
        {#if s.level > 0 && options.length > 1}
          <select class="slot-pick" value={castLevel[s.id] ?? options[0]} aria-label={t('s5.slotFor', { name: s.name })}
            onchange={(e) => (castLevel[s.id] = Number(e.currentTarget.value))}>
            {#each options as l (l)}<option value={l}>{t('play.lv', { n: l })}</option>{/each}
          </select>
        {/if}
        <button class="roll" disabled={s.level > 0 && !options.length} title={t('s5.castTitle')}
          onclick={() => castSpell(s)}>{t('s5.cast')}</button>
        {#if editable}
          <button class="mini" aria-label={t('macros.editOne', { name: s.name })} onclick={() => (editingSpell = editingSpell === s.id ? null : s.id)}>✎</button>
        {/if}
      </div>
      {#if editingSpell === s.id && editable}
        <div class="attack-edit">
          <label>{t('common.name')} <input value={s.name} maxlength="120" onchange={(e) => setSpell(s.id, (x) => (x.name = e.currentTarget.value))} /></label>
          <label>{t('s5.level')} <select value={s.level} onchange={(e) => setSpell(s.id, (x) => (x.level = Number(e.currentTarget.value)))}>
            <option value={0}>{t('s5.cantrip')}</option>{#each LEVELS as l (l)}<option value={l}>{l}</option>{/each}</select></label>
          <label class="check"><input type="checkbox" checked={s.concentration} onchange={(e) => setSpell(s.id, (x) => (x.concentration = e.currentTarget.checked))} /> {t('s5.concentration')}</label>
          <label class="check"><input type="checkbox" checked={s.ritual} onchange={(e) => setSpell(s.id, (x) => (x.ritual = e.currentTarget.checked))} /> {t('s5.ritual')}</label>
          <label class="check"><input type="checkbox" checked={s.attack} onchange={(e) => setSpell(s.id, (x) => (x.attack = e.currentTarget.checked))} /> {t('s5.spellAttack')}</label>
          <label>{t('s5.save')} <select value={s.save ?? ''} onchange={(e) => setSpell(s.id, (x) => (x.save = (e.currentTarget.value || null) as AbilityKey | null))}>
            <option value="">—</option>{#each ABILITIES as ab (ab.key)}<option value={ab.key}>{ab.short}</option>{/each}</select></label>
          <label class="check"><input type="checkbox" checked={s.half_on_save} onchange={(e) => setSpell(s.id, (x) => (x.half_on_save = e.currentTarget.checked))} /> {t('s5.halfOnSuccess')}</label>
          <label>{t('card.damage')} <input value={s.damage} maxlength="80" placeholder="8d6" onchange={(e) => setSpell(s.id, (x) => (x.damage = e.currentTarget.value))} /></label>
          <label>{t('page.type')} <select value={s.damage_type} onchange={(e) => setSpell(s.id, (x) => (x.damage_type = e.currentTarget.value))}>
            <option value="">—</option>{#each DAMAGE_TYPES as dt (dt)}<option value={dt}>{damageType(dt)}</option>{/each}</select></label>
          <label title={t('s5.upcastTitle')}>{t('s5.upcast')} <input value={s.upcast} maxlength="80" placeholder="1d6"
            onchange={(e) => setSpell(s.id, (x) => (x.upcast = e.currentTarget.value))} /></label>
          <label>{t('effect.effect')} <select value={s.effects[0]?.effect.preset ?? ''} onchange={(e) => setSpell(s.id, (x) => {
            x.effects = []
            x.effect = e.currentTarget.value || null
          })}>
            <option value="">—</option>{#each EFFECT_PRESETS as p (p.key)}<option value={p.key}>{p.label}</option>{/each}</select></label>
          <label>{t('s5.duration')} <input value={s.duration} maxlength="120" placeholder={t('s5.durationPlaceholder')} onchange={(e) => setSpell(s.id, (x) => (x.duration = e.currentTarget.value))} /></label>
          <label>{t('s5.castingTime')} <select value={s.casting_time ?? 'action'} onchange={(e) => setSpell(s.id, (x) => (x.casting_time = e.currentTarget.value as SheetSpell['casting_time']))}>
            <option value="action">{t('tracker.action')}</option><option value="bonus">{t('play.bonusAction')}</option><option value="reaction">{t('tracker.reaction')}</option>
            <option value="long">{t('s5.longCast')}</option></select></label>
          <label title={t('s5.spellRangeTitle')}>{t('s5.rangeFt')} <input type="number" min="0" value={s.range_ft ?? ''}
            onchange={(e) => setSpell(s.id, (x) => (x.range_ft = feet(e.currentTarget.value)))} /></label>
          <label>{t('s5.area')}
            <span class="pair">
              <select value={s.area?.shape ?? ''} aria-label={t('s5.areaShape')}
                onchange={(e) => setSpell(s.id, (x) => (x.area = areaOf(e.currentTarget.value, x.area?.size_ft ?? 20)))}>
                <option value="">—</option>{#each AREAS as sh (sh)}<option value={sh}>{lookup(`shape.${sh}`) ?? sh}</option>{/each}</select>
              <input type="number" min="5" step="5" value={s.area?.size_ft ?? ''} aria-label={t('s5.areaSize')}
                onchange={(e) => setSpell(s.id, (x) => (x.area = areaOf(x.area?.shape ?? 'sphere', Number(e.currentTarget.value), x.area?.width_ft)))} />
              {#if s.area?.shape === 'line'}
                <input type="number" min="5" step="5" value={s.area.width_ft ?? 5} aria-label={t('s5.areaWidth')} title={t('s5.areaWidth')}
                  onchange={(e) => setSpell(s.id, (x) => (x.area = areaOf('line', x.area?.size_ft ?? 20, Number(e.currentTarget.value))))} />
              {/if}
            </span></label>
          <label class="wide">{t('s5.description')} <textarea rows="2" maxlength="4000" value={s.description}
            onchange={(e) => setSpell(s.id, (x) => (x.description = e.currentTarget.value))}></textarea></label>
          {#if store.isGm}
            <button class="btn small" onclick={() => store.saveHomebrew('spell', s.name, $state.snapshot(s) as unknown as Record<string, unknown>)}>{t('cs.homebrew')}</button>
          {/if}
          <button class="btn small danger" onclick={() => patch((sh) => (sh.spells = sh.spells.filter((x) => x.id !== s.id)))}>{t('common.remove')}</button>
        </div>
      {/if}
    {:else}
      <p class="muted">{t('s5.noSpells')}</p>
    {/each}
    {#if editable}<button class="btn small" onclick={addSpell}>{t('s5.addSpell')}</button>{/if}
  </section>

  <section>
    <h4>{t('s5.resources')}</h4>
    {#each sheet.resources as r (r.id)}
      <div class="resource">
        <input class="grow" value={r.name} maxlength="120" disabled={!editable} aria-label={t('s5.resourceName')}
          onchange={(e) => patch((s) => { const x = s.resources.find((y) => y.id === r.id); if (x) x.name = e.currentTarget.value })} />
        <input type="number" min="0" value={r.max - r.used} disabled={!editable} aria-label={t('play.left', { name: r.name })}
          onchange={(e) => patch((s) => { const x = s.resources.find((y) => y.id === r.id); if (x) x.used = Math.max(0, x.max - int(e.currentTarget.value, 0, 99, 0)) })} />
        <span>/</span>
        <input type="number" min="0" value={r.max} disabled={!editable} aria-label={t('hud.barMax', { bar: r.name })}
          onchange={(e) => patch((s) => { const x = s.resources.find((y) => y.id === r.id); if (x) x.max = int(e.currentTarget.value, 0, 99, x.max) })} />
        <select value={r.reset} disabled={!editable} aria-label={t('s5.resourceRecharge', { name: r.name })}
          onchange={(e) => patch((s) => { const x = s.resources.find((y) => y.id === r.id); if (x) x.reset = e.currentTarget.value as 'short' | 'long' | 'none' })}>
          <option value="short">{t('play.shortRest')}</option><option value="long">{t('play.longRest')}</option><option value="none">{t('s5.never')}</option>
        </select>
        {#if editable}<button class="mini" aria-label={t('hud.removeOne', { name: r.name })} onclick={() => patch((s) => (s.resources = s.resources.filter((y) => y.id !== r.id)))}>✕</button>{/if}
      </div>
    {:else}
      <p class="muted">{t('s5.noResources')}</p>
    {/each}
    {#if editable}
      <button class="btn small" onclick={() => patch((s) => s.resources.push({ id: uid(), name: t('s5.resource'), max: 1, used: 0, reset: 'long' }))}>{t('s5.addResource')}</button>
    {/if}
  </section>

  <section>
    <h4>{t('sb.skills')}</h4>
    <div class="skills">
      {#each SKILLS as [skill, ability] (skill)}
        {@const level = sheet.skills[skill] ?? 0}
        <div class="skill">
          <button class="dot" class:on={level === 1} class:expert={level === 2} disabled={fixed}
            title={fixedTitle || (level === 2 ? t('s5.expertise') : level === 1 ? t('s5.proficientTitle') : t('s5.notProficient'))}
            aria-label={t('s5.skillProf', { skill: skillName(skill) })} onclick={() => cycleSkill(skill)}></button>
          <button class="roll skill-roll" onclick={() => roll('skill', skill)}>
            <span>{skillName(skill)} <small>{abilityShort(ability)}</small></span><b>{signed(d?.skills[skill])}</b>
          </button>
        </div>
      {/each}
    </div>
  </section>

  <section class="defenses">
    <h4>{t('s5.defenses')}</h4>
    {#each [['resistances', t('sb.resistances')], ['immunities', t('sb.immunities')], ['vulnerabilities', t('sb.vulnerabilities')]] as [key, text] (key)}
      <label>{text}
        <input value={(sheet[key as 'resistances'] ?? []).join(', ')} disabled={!editable} placeholder={t('s5.defensesPlaceholder')}
          onchange={(e) => patch((s) => (s[key as 'resistances'] = list(e.currentTarget.value)))} /></label>
    {/each}
  </section>

  <section>
    <h4>{t('s5.features')}</h4>
    <textarea rows="4" value={sheet.notes} disabled={!editable} maxlength="20000" aria-label={t('play.notes')}
      onchange={(e) => patch((s) => (s.notes = e.currentTarget.value))}></textarea>
  </section>
  {#if editable}<p class="muted saved">{t('s5.saved')}</p>{/if}
</div>

<style>
  .note {
    margin: 0 0 6px;
    font-size: 0.78rem;
  }
  .override {
    width: 64px;
    margin-top: 2px;
    font-size: 0.75rem;
  }
  .sheet {
    display: flex;
    flex-direction: column;
    gap: 12px;
  }
  .rollbar {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 10px;
    position: sticky;
    top: -14px;
    z-index: 1;
    padding: 6px 0;
    background: var(--surface);
  }
  .seg {
    display: flex;
    border: 1px solid var(--border);
    border-radius: 8px;
    overflow: hidden;
  }
  .seg button {
    border: none;
    background: none;
    color: var(--text-muted);
    padding: 4px 10px;
    cursor: pointer;
  }
  .seg button.on {
    background: var(--gradient-accent);
    color: var(--accent-contrast);
    font-weight: 700;
  }
  .target {
    display: inline-flex;
    align-items: center;
    gap: 4px;
    font-size: 0.85rem;
  }
  .identity {
    display: flex;
    flex-wrap: wrap;
    gap: 8px;
    align-items: end;
    font-size: 0.75rem;
    color: var(--text-muted);
  }
  .identity label {
    display: flex;
    flex-direction: column;
    gap: 2px;
  }
  .identity .grow {
    flex: 1;
    min-width: 110px;
  }
  .identity input[type='number'] {
    width: 60px;
  }
  .stat b {
    color: var(--text);
  }
  .abilities {
    display: grid;
    grid-template-columns: repeat(6, minmax(0, 1fr));
    gap: 6px;
  }
  .ability {
    display: flex;
    flex-direction: column;
    align-items: center;
    gap: 3px;
    padding: 6px 4px;
    border: 1px solid var(--border);
    border-radius: 10px;
    background: var(--surface-2);
  }
  .short {
    font-size: 0.7rem;
    font-weight: 700;
    color: var(--text-muted);
    letter-spacing: 0.06em;
  }
  .score {
    width: 52px;
    text-align: center;
  }
  .roll {
    border: 1px solid var(--border);
    background: var(--surface-3);
    color: var(--text);
    border-radius: 6px;
    padding: 2px 8px;
    cursor: pointer;
    font: inherit;
  }
  .roll:hover {
    border-color: var(--accent);
    background: color-mix(in srgb, var(--accent) 20%, var(--surface-3));
  }
  .mod {
    font-size: 1.1rem;
    font-weight: 700;
    min-width: 48px;
  }
  .save {
    display: flex;
    align-items: center;
    gap: 3px;
    font-size: 0.72rem;
  }
  .save .roll {
    padding: 1px 5px;
    font-size: 0.72rem;
  }
  .dot {
    width: 12px;
    height: 12px;
    padding: 0;
    border-radius: 50%;
    border: 1.5px solid var(--text-muted);
    background: transparent;
    cursor: pointer;
    flex-shrink: 0;
  }
  .dot.on {
    background: var(--accent);
    border-color: var(--accent);
  }
  .dot.expert {
    background: var(--highlight);
    border-color: var(--highlight);
    border-radius: 2px;
  }
  .combat {
    display: grid;
    grid-template-columns: repeat(auto-fill, minmax(96px, 1fr));
    gap: 6px;
  }
  .box {
    display: flex;
    flex-direction: column;
    align-items: center;
    gap: 3px;
    padding: 6px;
    border: 1px solid var(--border);
    border-radius: 10px;
    font-size: 0.7rem;
    color: var(--text-muted);
  }
  .box input,
  .box select {
    width: 64px;
    text-align: center;
  }
  .hp {
    display: flex;
    align-items: center;
    gap: 2px;
  }
  .hp input {
    width: 48px;
  }
  .big {
    font-size: 1.05rem;
    font-weight: 700;
    color: var(--text);
  }
  section {
    display: flex;
    flex-direction: column;
    gap: 6px;
  }
  h4 {
    margin: 0;
    font-size: 0.75rem;
    letter-spacing: 0.08em;
    text-transform: uppercase;
    color: var(--text-muted);
  }
  .rest {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 6px;
  }
  .death {
    display: flex;
    align-items: center;
    gap: 8px;
    padding: 4px 8px;
    border: 1px solid var(--danger);
    border-radius: 8px;
    font-size: 0.8rem;
  }
  .pips {
    display: inline-flex;
    gap: 3px;
  }
  .pips i {
    width: 10px;
    height: 10px;
    border-radius: 50%;
    border: 1.5px solid currentColor;
  }
  .pips.ok {
    color: var(--success);
  }
  .pips.ko {
    color: var(--danger);
  }
  .pips i.on {
    background: currentColor;
  }
  .attack {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 6px;
  }
  .attack .name {
    flex: 1;
    min-width: 100px;
    font-weight: 600;
  }
  .attack-edit {
    display: grid;
    grid-template-columns: repeat(auto-fill, minmax(140px, 1fr));
    gap: 6px;
    padding: 8px;
    border: 1px solid var(--border);
    border-radius: 8px;
    background: var(--surface-2);
    font-size: 0.75rem;
  }
  .attack-edit .pair {
    display: flex;
    gap: 4px;
  }
  .attack-edit .pair > * {
    min-width: 0;
    flex: 1;
  }
  .attack-edit label {
    display: flex;
    flex-direction: column;
    gap: 2px;
  }
  .attack-edit .wide {
    grid-column: 1 / -1;
  }
  .attack-edit input,
  .attack-edit select {
    min-width: 0;
  }
  .casting {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 12px;
    font-size: 0.8rem;
  }
  .casting label {
    display: flex;
    align-items: center;
    gap: 6px;
  }
  .slots {
    display: grid;
    grid-template-columns: repeat(9, minmax(0, 1fr));
    gap: 4px;
  }
  .slot {
    display: flex;
    flex-direction: column;
    align-items: center;
    gap: 3px;
    padding: 4px 2px;
    border: 1px solid var(--border);
    border-radius: 8px;
  }
  .slot small {
    color: var(--text-muted);
    font-size: 0.65rem;
  }
  .slot input {
    width: 38px;
    text-align: center;
    padding: 1px;
  }
  .pips {
    display: flex;
    flex-wrap: wrap;
    justify-content: center;
    gap: 2px;
    min-height: 10px;
  }
  .pip {
    width: 9px;
    height: 9px;
    padding: 0;
    border-radius: 50%;
    border: 1.5px solid var(--accent);
    background: transparent;
    cursor: pointer;
  }
  .pip.on {
    background: var(--accent);
  }
  .spell {
    display: flex;
    align-items: center;
    gap: 6px;
  }
  .spell .level {
    width: 22px;
    height: 22px;
    display: grid;
    place-items: center;
    border-radius: 6px;
    background: var(--surface-3);
    font-size: 0.75rem;
    font-weight: 700;
  }
  .spell .name {
    flex: 1;
    min-width: 0;
    font-weight: 600;
  }
  .spell .name small {
    color: var(--accent-3);
    margin-left: 3px;
  }
  .slot-pick {
    width: 72px;
  }
  .resource {
    display: flex;
    align-items: center;
    gap: 6px;
  }
  .resource input[type='number'] {
    width: 52px;
  }
  .resource .grow {
    flex: 1;
    min-width: 0;
  }
  .skills {
    display: grid;
    grid-template-columns: repeat(2, minmax(0, 1fr));
    gap: 3px 10px;
  }
  .skill {
    display: flex;
    align-items: center;
    gap: 6px;
  }
  .skill-roll {
    flex: 1;
    display: flex;
    justify-content: space-between;
    border-color: transparent;
    background: transparent;
    font-size: 0.82rem;
  }
  .skill-roll small {
    color: var(--text-muted);
    font-size: 0.65rem;
  }
  .defenses label {
    display: grid;
    grid-template-columns: 110px 1fr;
    align-items: center;
    font-size: 0.8rem;
  }
  .check {
    display: flex;
    align-items: center;
    gap: 5px;
    font-size: 0.8rem;
    flex-direction: row !important;
  }
  .mini {
    border: none;
    background: none;
    color: var(--text-muted);
    cursor: pointer;
  }
  .link {
    border: none;
    background: none;
    padding: 0;
    color: var(--accent-3);
    cursor: pointer;
    font: inherit;
  }
  textarea {
    width: 100%;
    resize: vertical;
  }
  .saved {
    font-size: 0.7rem;
    margin: 0;
  }
  @media (max-width: 560px) {
    .abilities {
      grid-template-columns: repeat(3, minmax(0, 1fr));
    }
    .skills {
      grid-template-columns: 1fr;
    }
  }
</style>
