<script lang="ts">
  import { abilityShort, damageType, lookup, masteryName, num, t } from '../i18n/index.svelte'
  import type { Character, Sheet, SheetItem } from '../net/protocol'
  import { store } from '../state/game.svelte'
  import { feetLabel } from '../canvas/rules'
  import { uid } from '../util/ids'
  import { minimd } from '../util/minimd'

  let { character }: { character: Character } = $props()

  const sheet = $derived(character.sheet!)
  const d = $derived(character.derived)
  const editable = $derived(store.canEditCharacter(character))
  const COINS = ['cp', 'sp', 'ep', 'gp', 'pp'] as const
  const KINDS = ['weapon', 'armor', 'shield', 'consumable', 'gear', 'tool', 'focus', 'ammo', 'wondrous'] as const
  const ICON: Record<SheetItem['kind'], string> = {
    weapon: '⚔', armor: '🛡', shield: '🛡', consumable: '🧪', gear: '🎒', tool: '🔧', focus: '🔮', ammo: '➶', wondrous: '✨',
  }

  const AUTO = { full: '●', partial: '◐', manual: '○', narrative: '¶' } as const

  let open = $state<string | null>(null)
  let menu = $state<string | null>(null)
  let picking = $state(false)
  let query = $state('')
  let category = $state('')
  let rarity = $state('')
  let bases = $state<Record<string, string>>({})

  const equipped = $derived(sheet.inventory.filter((i) => i.equipped))
  const carried = $derived(sheet.inventory.filter((i) => !i.equipped))
  const attuned = $derived(sheet.inventory.filter((i) => i.attuned).length)
  const encumbrance = $derived(store.option<boolean>('encumbrance'))
  const overloaded = $derived(!!d?.carrying && d.carrying[0] > d.carrying[1])
  /** A two-handed weapon and a shield both equipped: allowed, but worth a warning. */
  const handsFull = $derived(
    sheet.inventory.some((i) => i.equipped && i.weapon?.properties.includes('two_handed')) &&
      sheet.inventory.some((i) => i.equipped && i.kind === 'shield'),
  )
  /** Who can get an item: other characters' tokens on this page, and (GM) every other
   *  character with a sheet in the journal. */
  const receivers = $derived.by(() => {
    void store.objectsVersion
    const seen = new Set<string>([character.id])
    const out: { key: string; label: string; to: { token: string } | { character: string } }[] = []
    for (const o of store.objects.values()) {
      const rep = o.props.represents
      // Players do not know other characters: the server checks those have a sheet.
      if (o.kind !== 'token' || !rep || seen.has(rep) || store.character(rep)?.sheet === null) continue
      seen.add(rep)
      out.push({ key: o.id, label: o.props.name || store.character(rep)?.name || t('prompt.token'), to: { token: o.id } })
    }
    if (store.isGm) {
      for (const c of store.characters) {
        if (seen.has(c.id) || !c.sheet || c.archived) continue
        out.push({ key: c.id, label: `📖 ${c.name}`, to: { character: c.id } })
      }
    }
    return out
  })
  const DAMAGE_TYPES = ['acid', 'bludgeoning', 'cold', 'fire', 'force', 'lightning', 'necrotic', 'piercing',
    'poison', 'psychic', 'radiant', 'slashing', 'thunder']
  const PROPERTIES = ['finesse', 'light', 'heavy', 'thrown', 'two_handed', 'reach', 'ammunition', 'loading']
  /** The attacks an item gives on this sheet (two for a Versatile weapon). */
  const attacksOf = (item: SheetItem) => sheet.attacks.filter((a) => a.source === item.id || a.id === `${item.id.slice(0, 33)}:2h`)
  const signed = (n: number | null | undefined) => (n == null ? '—' : n >= 0 ? `+${n}` : `${n}`)

  /** A custom item's kind: weapons and armor get their numbers to fill in. */
  function setKind(id: string, kind: SheetItem['kind']) {
    setItem(id, (i) => {
      i.kind = kind
      if (kind === 'weapon') i.weapon ??= { category: 'simple', melee: true, damage: '1d6', damage_type: 'slashing', versatile: '', properties: [], range_normal: null, range_long: null, mastery: '' }
      else i.weapon = null
      if (kind === 'armor') i.armor = i.armor?.category !== 'shield' && i.armor ? i.armor : { category: 'light', base: 11, dex_cap: null, str_req: null, stealth_dis: false }
      else if (kind === 'shield') i.armor = { category: 'shield', base: 2, dex_cap: null, str_req: null, stealth_dis: false }
      else i.armor = null
    })
  }
  const int = (v: string, min: number, max: number, fallback: number) => {
    const n = Math.round(Number(v))
    return Number.isFinite(n) ? Math.min(max, Math.max(min, n)) : fallback
  }
  const feetOrNull = (v: string) => (v.trim() === '' ? null : int(v, 0, 5000, 0))

  function patch(change: (s: Sheet) => void) {
    const next = structuredClone($state.snapshot(sheet)) as Sheet
    change(next)
    store.updateCharacter(character.id, { sheet: next })
  }

  function setItem(id: string, change: (i: SheetItem) => void) {
    patch((s) => {
      const it = s.inventory.find((x) => x.id === id)
      if (it) change(it)
    })
  }

  /** A Spell Scroll: search the compendium for its spell. */
  async function pickScroll(id: string) {
    const picked = await store.pickScrollSpell()
    if (!picked) return
    setItem(id, (i) => {
      i.spells = [{ spell: picked.key, level: null, charges: 1, upcast: false, dc: null, attack: null, cost: null }]
      i.name = t('inv.scrollName', { spell: picked.name }).slice(0, 80)
    })
  }

  /** Equipping armor takes off the other armor; only one shield at a time. */
  function toggleEquip(item: SheetItem) {
    patch((s) => {
      for (const it of s.inventory) {
        if (it.id === item.id) it.equipped = !it.equipped
        else if (!item.equipped && (item.kind === 'armor' || item.kind === 'shield') && it.kind === item.kind) it.equipped = false
      }
    })
  }

  function toggleAttune(item: SheetItem) {
    if (!item.attuned && attuned >= 3) return store.toast(t('inv.attuneMax'))
    setItem(item.id, (i) => (i.attuned = !i.attuned))
  }

  /** "+50", "-3" or a plain number. */
  function setCoins(coin: (typeof COINS)[number], text: string) {
    const txt = text.trim()
    const n = Math.round(Number(txt))
    if (!txt || !Number.isFinite(n)) return
    patch((s) => {
      const v = /^[+-]/.test(txt) ? s.currency[coin] + n : n
      s.currency[coin] = Math.max(0, Math.min(10_000_000, v))
    })
  }

  function charge(item: SheetItem, i: number) {
    if (!item.charges || !editable) return
    const left = item.charges.max - item.charges.used
    setItem(item.id, (x) => {
      if (x.charges) x.charges.used = Math.max(0, Math.min(x.charges.max, x.charges.used + (i < left ? 1 : -1)))
    })
  }

  function use(item: SheetItem) {
    const token = store.tokenFor(character.id)
    if (!token) return store.toast(t('play.needToken', { character: character.name, name: item.name }))
    if (item.use) store.startUse(token, 'item', item.id, item.use, item.name)
  }

  function expand(item: SheetItem) {
    open = open === item.id ? null : item.id
    if (open && item.ref) store.loadTexts([item.ref])
  }

  function search() {
    store.searchItems(query, category || null, rarity || null)
  }

  function pick(key: string, needsBase: boolean) {
    if (needsBase && !bases[key]) return store.toast(t('inv.pickBase'))
    store.addItem(character.id, { ref: key, base: needsBase ? bases[key] : undefined })
  }

  function custom() {
    const item: SheetItem = {
      id: uid(), ref: '', name: query.trim() || 'Item', kind: (category || 'gear') as SheetItem['kind'], qty: 1, weight: 0,
      equipped: false, attuned: false, requires_attunement: false, rarity: '', proficient: null, weapon: null, armor: null,
      bonus_hit: 0, bonus_dmg: 0, bonus_ac: 0, bonus_save: 0, charges: null, use: null, notes: '',
    }
    store.addItem(character.id, { item })
    picking = false
  }

  const baseName = (key: string) => key.replace(/^srd-2024_/, '').replace(/-/g, ' ').replace(/\b\w/g, (c) => c.toUpperCase())
  /** Weights are stored in pounds; a metric game reads kilograms (1 lb = 0.5 kg, as 5 ft = 1.5 m). */
  const metric = $derived(store.measurement === 'metric')
  const units = (lb: number) => (metric ? lb / 2 : lb)
  const weight = (n: number) => (n ? (metric ? t('inv.kg', { n: num(units(n)) }) : t('inv.lb', { n: num(n, 1) })) : '')

  $effect(() => {
    if (picking) search()
  })
</script>

{#snippet row(item: SheetItem)}
  <div class="item" class:open={open === item.id}>
    <span class="icon" aria-hidden="true">{ICON[item.kind]}</span>
    <button class="name" onclick={() => expand(item)} title={t('inv.details')}>
      {item.name}{#if item.qty > 1}<small> ×{item.qty}</small>{/if}
      {#if item.rarity}<small class="rarity">{lookup(`rarity.${item.rarity}`) ?? item.rarity}</small>{/if}
      {#if item.automation}<span class="auto {item.automation}" title={t(`comp.auto.${item.automation}`)}>{AUTO[item.automation]}</span>{/if}
    </button>
    {#if item.charges}
      <span class="pips" title={t('inv.charges', { left: item.charges.max - item.charges.used, max: item.charges.max })}>
        {#each Array.from({ length: item.charges.max }, (_, i) => i) as i (i)}
          <button class="pip" class:on={i < item.charges.max - item.charges.used} disabled={!editable}
            aria-label={t('inv.chargeN', { n: i + 1 })} onclick={() => charge(item, i)}></button>
        {/each}
      </span>
    {/if}
    {#if item.use}
      <button class="chip use" onclick={() => use(item)} disabled={!editable}
        title={`${item.use.kind} ${item.use.formula}`}>{t('play.use')}{#if item.use.formula} <span class="dmg">{item.use.formula}</span>{/if}</button>
    {/if}
    {#if item.requires_attunement}
      <button class="chip" class:on={item.attuned} disabled={!editable} onclick={() => toggleAttune(item)}
        title={item.attuned ? t('inv.attunedTitle') : t('inv.attuneTitle')}>♦ {item.attuned ? t('inv.attuned') : t('inv.attune')}</button>
    {/if}
    {#if item.weapon || item.armor || item.kind === 'focus' || item.kind === 'wondrous'}
      <button class="chip" class:on={item.equipped} disabled={!editable} onclick={() => toggleEquip(item)}
        title={item.equipped ? t('inv.unequipTitle') : t('inv.equipTitle')}>◉ {item.equipped ? t('inv.equipped') : t('inv.equip')}</button>
    {/if}
    <span class="weight">{weight(item.weight * item.qty)}</span>
    {#if editable}
      <button class="mini" aria-label={t('inv.more', { name: item.name })} onclick={() => (menu = menu === item.id ? null : item.id)}>⋯</button>
    {/if}
  </div>
  {#if menu === item.id}
    <div class="menu">
      <label>{t('inv.qty')} <input type="number" min="0" max="9999" value={item.qty}
        onchange={(e) => setItem(item.id, (i) => (i.qty = Math.max(0, Math.min(9999, Math.round(Number(e.currentTarget.value)) || 0))))} /></label>
      <label>{t('inv.giveTo')}
        <select value="" aria-label={t('inv.giveTo')}
          onchange={(e) => {
            const to = receivers.find((r) => r.key === e.currentTarget.value)?.to
            if (to) store.giveItem(character.id, item.id, item.qty, to)
            menu = null
          }}>
          <option value="">— {receivers.length ? t('inv.giveWho') : t('inv.giveNobody')} —</option>
          {#each receivers as rc (rc.key)}<option value={rc.key}>{rc.label}</option>{/each}
        </select></label>
      {#if store.isGm}
        <button class="btn small" onclick={() => store.saveHomebrew('item', item.name, $state.snapshot(item) as unknown as Record<string, unknown>)}>{t('cs.homebrew')}</button>
      {/if}
      <button class="btn small danger" onclick={() => patch((s) => (s.inventory = s.inventory.filter((x) => x.id !== item.id)))}>{t('common.delete')}</button>
    </div>
  {/if}
  {#if open === item.id}
    <div class="details">
      {#if item.weapon}<p class="muted">{item.weapon.damage} {damageType(item.weapon.damage_type)}{item.weapon.versatile ? ` (${t('inv.twoHanded', { dice: item.weapon.versatile })})` : ''}
        · {[...item.weapon.properties.map((p) => p.replace('_', '-')), item.weapon.mastery && sheet.attacks.some((a) => a.source === item.id && a.mastery) && t('inv.mastery', { name: masteryName(item.weapon.mastery) })].filter(Boolean).join(', ')}
        {#if item.weapon.range_normal}· {t('inv.range', { normal: feetLabel(item.weapon.range_normal, store.measurement === 'metric'), long: feetLabel(item.weapon.range_long ?? item.weapon.range_normal, store.measurement === 'metric') })}{/if}</p>{/if}
      {#if item.weapon}
        {@const attacks = attacksOf(item)}
        {#if attacks.length}
          <p class="linked" data-testid="item-attacks">
            {#each attacks as a (a.id)}<span>⚔ {a.name}: <b>{signed(d?.attacks[a.id]?.to_hit)}</b> · {d?.attacks[a.id]?.damage ?? a.damage} {damageType(a.damage_type)}</span>{/each}
          </p>
        {:else}<p class="muted small">{t('inv.equipToAttack')}</p>{/if}
      {/if}
      {#if item.armor}<p class="muted">{t('gm.ac')} {item.armor.category === 'shield' ? `+${item.armor.base}` : item.armor.base}
        {item.armor.dex_cap === null ? `+ ${abilityShort('dex')}` : item.armor.dex_cap ? t('inv.dexCap', { dex: abilityShort('dex'), max: item.armor.dex_cap }) : ''}
        {#if item.armor.str_req}· {abilityShort('str')} {item.armor.str_req}{/if}{#if item.armor.stealth_dis} · {t('inv.stealthDis')}{/if}</p>{/if}
      {#if item.passive?.choose}
        {@const choose = item.passive.choose}
        {@const options = choose.options.length ? choose.options : []}
        <label class="choice">{t('inv.choice')}
          <select value={item.choice ?? ''} disabled={!editable} aria-label={t('inv.choice')}
            onchange={(e) => setItem(item.id, (i) => (i.choice = e.currentTarget.value))}>
            <option value="">—</option>
            {#each options as o (o)}<option value={o}>{choose.kind === 'damage_type' ? damageType(o) : o}</option>{/each}
          </select></label>
      {/if}
      {#if item.scroll}
        <div class="choice">{t('inv.scrollSpell')}
          <button class="btn small" disabled={!editable} onclick={() => pickScroll(item.id)}>
            {item.spells?.length ? item.name : t('inv.scrollPick')}</button></div>
      {/if}
      {#if !item.ref && editable}
        <div class="custom" data-testid="custom-item">
          <label>{t('s5.kind')} <select value={item.kind} onchange={(e) => setKind(item.id, e.currentTarget.value as SheetItem['kind'])}>
            {#each KINDS as k (k)}<option value={k}>{lookup(`itemKind.${k}`) ?? k}</option>{/each}</select></label>
          <label>{metric ? t('inv.weightKg') : t('inv.weight')} <input type="number" min="0" step={metric ? 0.25 : 0.5} value={units(item.weight)}
            onchange={(e) => setItem(item.id, (i) => (i.weight = Math.max(0, Math.min(9999, (Number(e.currentTarget.value) || 0) * (metric ? 2 : 1)))))} /></label>
          {#if item.weapon}
            <label>{t('inv.category')} <select value={item.weapon.category} onchange={(e) => setItem(item.id, (i) => i.weapon && (i.weapon.category = e.currentTarget.value as 'simple' | 'martial'))}>
              <option value="simple">{t('inv.simple')}</option><option value="martial">{t('inv.martial')}</option></select></label>
            <label>{t('inv.melee')} <select value={item.weapon.melee ? 'melee' : 'ranged'} onchange={(e) => setItem(item.id, (i) => i.weapon && (i.weapon.melee = e.currentTarget.value === 'melee'))}>
              <option value="melee">{t('inv.meleeOpt')}</option><option value="ranged">{t('inv.rangedOpt')}</option></select></label>
            <label>{t('card.damage')} <input value={item.weapon.damage} maxlength="40" placeholder="1d8" aria-label={t('inv.weaponDamage')}
              onchange={(e) => setItem(item.id, (i) => i.weapon && (i.weapon.damage = e.currentTarget.value.trim() || '1d4'))} /></label>
            <label>{t('page.type')} <select value={item.weapon.damage_type} onchange={(e) => setItem(item.id, (i) => i.weapon && (i.weapon.damage_type = e.currentTarget.value))}>
              {#each DAMAGE_TYPES as dt (dt)}<option value={dt}>{damageType(dt)}</option>{/each}</select></label>
            <label title={t('inv.versatileTitle')}>{t('inv.versatile')} <input value={item.weapon.versatile} maxlength="40" placeholder="1d10"
              onchange={(e) => setItem(item.id, (i) => i.weapon && (i.weapon.versatile = e.currentTarget.value.trim()))} /></label>
            <label>{t('inv.rangeFt')} <span class="pair">
              <input type="number" min="0" value={item.weapon.range_normal ?? ''} aria-label={t('s5.normalRange')}
                onchange={(e) => setItem(item.id, (i) => i.weapon && (i.weapon.range_normal = feetOrNull(e.currentTarget.value)))} />
              <input type="number" min="0" value={item.weapon.range_long ?? ''} aria-label={t('s5.longRange')}
                onchange={(e) => setItem(item.id, (i) => i.weapon && (i.weapon.range_long = feetOrNull(e.currentTarget.value)))} /></span></label>
            <div class="props wide">
              {#each PROPERTIES as pr (pr)}
                <label class="check"><input type="checkbox" checked={item.weapon.properties.includes(pr)}
                  onchange={(e) => setItem(item.id, (i) => i.weapon && (i.weapon.properties = e.currentTarget.checked ? [...i.weapon.properties, pr] : i.weapon.properties.filter((x) => x !== pr)))} />
                  {lookup(`weaponProp.${pr}`) ?? pr}</label>
              {/each}
            </div>
            <label>{t('inv.bonusHit')} <input type="number" value={item.bonus_hit} onchange={(e) => setItem(item.id, (i) => (i.bonus_hit = int(e.currentTarget.value, -10, 10, 0)))} /></label>
            <label>{t('inv.bonusDmg')} <input type="number" value={item.bonus_dmg} onchange={(e) => setItem(item.id, (i) => (i.bonus_dmg = int(e.currentTarget.value, -10, 10, 0)))} /></label>
          {/if}
          {#if item.armor}
            {#if item.armor.category !== 'shield'}
              <label>{t('inv.category')} <select value={item.armor.category} onchange={(e) => setItem(item.id, (i) => i.armor && (i.armor.category = e.currentTarget.value as 'light' | 'medium' | 'heavy'))}>
                <option value="light">{t('inv.light')}</option><option value="medium">{t('inv.medium')}</option><option value="heavy">{t('inv.heavy')}</option></select></label>
            {/if}
            <label>{t('gm.ac')} <input type="number" min="0" max="30" value={item.armor.base} aria-label={t('inv.baseAc')}
              onchange={(e) => setItem(item.id, (i) => i.armor && (i.armor.base = int(e.currentTarget.value, 0, 30, 10)))} /></label>
            {#if item.armor.category !== 'shield'}
              <label title={t('inv.dexCapTitle')}>{t('inv.dexMax')} <input type="number" min="0" max="10" value={item.armor.dex_cap ?? ''}
                onchange={(e) => setItem(item.id, (i) => i.armor && (i.armor.dex_cap = e.currentTarget.value === '' ? null : int(e.currentTarget.value, 0, 10, 2)))} /></label>
              <label class="check"><input type="checkbox" checked={item.armor.stealth_dis}
                onchange={(e) => setItem(item.id, (i) => i.armor && (i.armor.stealth_dis = e.currentTarget.checked))} /> {t('inv.stealthDis')}</label>
            {/if}
            <label>{t('inv.bonusAc')} <input type="number" value={item.bonus_ac} onchange={(e) => setItem(item.id, (i) => (i.bonus_ac = int(e.currentTarget.value, -10, 10, 0)))} /></label>
          {/if}
          <label class="check"><input type="checkbox" checked={item.requires_attunement}
            onchange={(e) => setItem(item.id, (i) => (i.requires_attunement = e.currentTarget.checked))} /> {t('inv.needsAttune')}</label>
        </div>
      {/if}
      {#if item.by_hand}<p class="small hand">✋ {t('card.byHand', { text: item.by_hand })}</p>{/if}
      {#if item.ref && store.ruleTexts[item.ref]}
        <div class="md">{@html minimd(store.ruleTexts[item.ref])}</div>
      {/if}
      {#if editable}
        <input value={item.notes} maxlength="2000" placeholder={t('play.notes')} aria-label={t('play.notes')}
          onchange={(e) => setItem(item.id, (i) => (i.notes = e.currentTarget.value))} />
      {:else if item.notes}<p>{item.notes}</p>{/if}
    </div>
  {/if}
{/snippet}

<div class="inventory">
  <div class="top">
    <div class="coins">
      {#each COINS as c (c)}
        <label class="coin" title={t('inv.coinTitle')}>
          <span>{lookup(`coin.${c}`) ?? c}</span>
          <input value={sheet.currency[c]} disabled={!editable} aria-label={lookup(`coin.${c}`) ?? c}
            onchange={(e) => { setCoins(c, e.currentTarget.value); e.currentTarget.value = String(sheet.currency[c]) }} />
        </label>
      {/each}
    </div>
    <span class="muted" class:warn={attuned > 3}>{t('inv.attunedCount', { n: attuned })}</span>
    {#if encumbrance && d?.carrying}
      <span class="load" class:warn={overloaded} title={t('inv.load')}>
        <span class="bar"><i style={`width:${Math.min(100, (d.carrying[0] / Math.max(1, d.carrying[1])) * 100)}%`}></i></span>
        {num(units(d.carrying[0]), 1)} / {weight(d.carrying[1])}
      </span>
    {/if}
  </div>
  {#if d?.ac_formula}<p class="muted ac">{t('gm.ac')} {sheet.ac} = {d.ac_formula}</p>{/if}
  {#if handsFull}<p class="warn ac">⚠ {t('inv.handsFull')}</p>{/if}

  {#if equipped.length}<h5>{t('inv.equippedHead')}</h5>{#each equipped as item (item.id)}{@render row(item)}{/each}{/if}
  <h5>{t('inv.carried')}</h5>
  {#each carried as item (item.id)}{@render row(item)}{:else}<p class="muted">{t('inv.nothing')}</p>{/each}

  {#if editable}
    {#if picking}
      <div class="picker">
        <div class="search">
          <input bind:value={query} placeholder={t('inv.search')} aria-label={t('inv.searchAria')} oninput={search} />
          <select bind:value={category} aria-label={t('s5.kind')} onchange={search}>
            <option value="">{t('inv.allKinds')}</option>
            {#each KINDS as k (k)}<option value={k}>{lookup(`itemKind.${k}`) ?? k}</option>{/each}
          </select>
          <select bind:value={rarity} aria-label={t('inv.rarity')} onchange={search}>
            <option value="">{t('inv.anyRarity')}</option>
            {#each ['mundane', 'common', 'uncommon', 'rare', 'very rare', 'legendary', 'artifact'] as r (r)}<option value={r}>{lookup(`rarity.${r}`) ?? r}</option>{/each}
          </select>
          <button class="icon-btn" aria-label={t('common.close')} onclick={() => (picking = false)}>✕</button>
        </div>
        <div class="results">
          {#each store.itemResults as r (r.key)}
            <div class="result">
              <span class="icon" aria-hidden="true">{ICON[r.kind ?? 'gear']}</span>
              <span class="name">{#if r.homebrew}<span title={t('inv.homebrew')}>🏠 </span>{/if}{r.name}{#if r.automation}<span class="auto {r.automation}" title={t(`comp.auto.${r.automation}`)}>{AUTO[r.automation]}</span>{/if}{#if r.rarity}<small class="rarity">{lookup(`rarity.${r.rarity}`) ?? r.rarity}</small>{/if}{#if r.attunement}<small> ♦</small>{/if}</span>
              {#if r.bases}
                <select value={bases[r.key] ?? ''} aria-label={t('inv.baseFor', { name: r.name })}
                  onchange={(e) => (bases = { ...bases, [r.key]: e.currentTarget.value })}>
                  <option value="">{t('inv.base')}</option>
                  {#each r.bases as b (b)}<option value={b}>{baseName(b)}</option>{/each}
                </select>
              {/if}
              <button class="btn small" onclick={() => pick(r.key, !!r.bases)}>{t('common.add')}</button>
            </div>
          {:else}
            <p class="muted">{t('inv.none')}</p>
          {/each}
        </div>
        <button class="btn small" onclick={custom}>{query.trim() ? t('inv.customNamed', { name: query.trim() }) : t('inv.custom')}</button>
      </div>
    {:else}
      <button class="btn small" onclick={() => (picking = true)}>{t('inv.add')}</button>
    {/if}
  {/if}
</div>

<style>
  .linked {
    display: flex;
    flex-direction: column;
    gap: 2px;
    margin: 0;
  }
  .custom {
    display: grid;
    grid-template-columns: repeat(auto-fill, minmax(150px, 1fr));
    gap: 6px;
    padding: 6px;
    border: 1px dashed var(--border);
    border-radius: 8px;
    font-size: 0.8rem;
  }
  .custom label {
    display: flex;
    flex-direction: column;
    gap: 2px;
  }
  .custom label.check {
    flex-direction: row;
    align-items: center;
  }
  .custom .wide {
    grid-column: 1 / -1;
  }
  .custom .props {
    display: flex;
    flex-wrap: wrap;
    gap: 8px;
  }
  .custom .pair {
    display: flex;
    gap: 4px;
  }
  .custom input {
    min-width: 0;
  }
  .inventory {
    display: flex;
    flex-direction: column;
    gap: 4px;
  }
  .top {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 10px;
  }
  .coins {
    display: flex;
    gap: 4px;
  }
  .coin {
    display: flex;
    align-items: center;
    gap: 3px;
    padding: 2px 6px;
    border: 1px solid var(--border);
    border-radius: 999px;
    font-size: 0.75rem;
    color: var(--text-muted);
    text-transform: uppercase;
  }
  .coin input {
    width: 5ch;
    border: none;
    background: none;
    padding: 0;
    color: var(--text);
    text-align: right;
  }
  .warn {
    color: var(--danger);
  }
  .load {
    display: flex;
    align-items: center;
    gap: 6px;
    font-size: 0.8rem;
  }
  .bar {
    width: 80px;
    height: 6px;
    border-radius: 3px;
    background: var(--surface-3);
    overflow: hidden;
  }
  .bar i {
    display: block;
    height: 100%;
    background: var(--gradient-accent);
  }
  .load.warn .bar i {
    background: var(--danger);
  }
  .ac {
    margin: 0;
    font-size: 0.8rem;
  }
  h5 {
    margin: 8px 0 2px;
    font-size: 0.7rem;
    letter-spacing: 0.08em;
    text-transform: uppercase;
    color: var(--text-muted);
  }
  .item,
  .result {
    display: flex;
    align-items: center;
    gap: 6px;
    padding: 3px 6px;
    border-radius: 8px;
  }
  .item:hover,
  .item.open {
    background: var(--surface-2);
  }
  .icon {
    width: 1.4em;
    text-align: center;
  }
  .name {
    flex: 1;
    min-width: 0;
    text-align: left;
    border: none;
    background: none;
    padding: 0;
    color: var(--text);
    cursor: pointer;
    font: inherit;
    overflow-wrap: anywhere;
  }
  .auto {
    margin-left: 6px;
    font-size: 0.75rem;
  }
  .auto.full {
    color: var(--success);
  }
  .auto.partial,
  .hand {
    color: var(--connecting);
  }
  .auto.manual,
  .auto.narrative {
    color: var(--text-muted);
  }
  .choice {
    display: flex;
    gap: 6px;
    align-items: center;
  }
  .rarity {
    margin-left: 6px;
    color: var(--accent-3);
  }
  .chip {
    border: 1px solid var(--border);
    background: none;
    color: var(--text-muted);
    border-radius: 999px;
    padding: 1px 8px;
    font-size: 0.75rem;
    cursor: pointer;
  }
  .chip.on {
    border-color: var(--accent);
    color: var(--text);
  }
  .chip.use {
    border-color: var(--roll-attack);
    color: var(--text);
  }
  .dmg {
    padding: 0 4px;
    border-radius: 4px;
    background: var(--roll-damage);
    color: var(--accent-contrast);
  }
  .weight {
    min-width: 4.5em;
    text-align: right;
    font-size: 0.75rem;
    color: var(--text-muted);
  }
  .pips {
    display: flex;
    gap: 2px;
  }
  .pip {
    width: 10px;
    height: 10px;
    padding: 0;
    border-radius: 50%;
    border: 1px solid var(--accent);
    background: none;
    cursor: pointer;
  }
  .pip.on {
    background: var(--accent);
  }
  .mini {
    border: none;
    background: none;
    color: var(--text-muted);
    cursor: pointer;
  }
  .menu {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 8px;
    margin: 0 0 4px 28px;
    font-size: 0.8rem;
  }
  .menu input {
    width: 6ch;
  }
  .details {
    margin: 0 0 6px 28px;
    font-size: 0.85rem;
    display: flex;
    flex-direction: column;
    gap: 4px;
  }
  .details p {
    margin: 0;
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
  .md :global(p) {
    margin: 0 0 6px;
  }
  .picker {
    display: flex;
    flex-direction: column;
    gap: 6px;
    padding: 8px;
    border: 1px solid var(--border);
    border-radius: 10px;
    background: var(--surface-2);
  }
  .search {
    display: flex;
    gap: 6px;
  }
  .search input {
    flex: 1;
    min-width: 0;
  }
  .results {
    max-height: 260px;
    overflow-y: auto;
  }
  .result:hover {
    background: var(--surface-3);
  }
</style>
