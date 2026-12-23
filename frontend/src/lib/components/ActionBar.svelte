<script lang="ts">
  import { abilityShort, damageType, lookup, masteryName, orList, skillName, t } from '../i18n/index.svelte'
  import { ui } from '../state/ui.svelte'
  import type { Character, Effect, MapObject, SheetAttack, SheetFeature, SheetSpell, TurnAction, TurnEntry } from '../net/protocol'
  import { feetLabel } from '../canvas/rules'
  import { store } from '../state/game.svelte'
  import { keyIsBusy } from '../util/keys'

  let { token }: { token: MapObject } = $props()

  interface Slot {
    key: string
    glyph: string
    name: string
    info: string
    /** Slot pips for leveled spells: [left, max]. */
    pips?: [number, number]
    dim: boolean
    run: () => void
  }

  const character = $derived<Character | undefined>(store.character(token.props.represents))
  const sheet = $derived(character?.sheet ?? null)
  /** Dead, unconscious, or a character at 0 hit points: no actions (death saves have their own prompt). */
  const down = $derived.by(() => {
    void store.objectsVersion
    const st = (token.props.statuses ?? []) as string[]
    return st.includes('dead') || st.includes('unconscious') || (sheet?.kind === 'pc' && sheet.hp.current <= 0)
  })
  const metric = $derived(store.measurement === 'metric')

  const entry = $derived.by<TurnEntry | null>(() => {
    const g = store.game
    if (!g || (g.settings.round ?? 0) < 1) return null
    return g.turn_order.find((e) => e.object_id === token.id) ?? null
  })
  const myTurn = $derived(!!entry && store.activeEntries.some((e) => e.id === entry.id))

  function signed(n: number | null | undefined): string {
    return n == null ? '' : n >= 0 ? `+${n}` : String(n)
  }

  /** Per-token monster state: recharge, X/Day uses, legendary actions spent (GM only). */
  const npc = $derived(
    (token.props.npc ?? {}) as { charged?: Record<string, boolean>; uses?: Record<string, number>; legendary_used?: number; lair?: boolean; once?: string[] },
  )
  const legendaryLeft = $derived(Math.max(0, (sheet?.legendary_uses ?? 0) + (npc.lair ? 1 : 0) - (npc.legendary_used ?? 0)))

  function spent(a: SheetAttack): boolean {
    if (a.recharge && npc.charged?.[a.id] === false) return true
    if (a.uses && (npc.uses?.[a.id] ?? 0) >= a.uses.max) return true
    if (a.once && npc.once?.includes(a.id)) return true
    return a.cost === 'legendary' && legendaryLeft < (a.legendary_cost ?? 1)
  }

  function limits(a: SheetAttack): string {
    const out: string[] = []
    if (a.recharge) out.push(npc.charged?.[a.id] === false ? t('ab.rechargeSpent', { n: a.recharge }) : t('ab.recharge', { n: a.recharge }))
    if (a.uses) out.push(t('ab.uses', { left: a.uses.max - (npc.uses?.[a.id] ?? 0), max: a.uses.max, reset: lookup(`reset.${a.uses.reset}`) ?? a.uses.reset }))
    if (a.cost === 'legendary') out.push(t('ab.legendaryCost', { n: a.legendary_cost ?? 1 }))
    if (a.once) out.push(npc.once?.includes(a.id) ? t('ab.onceSpent') : t('ab.once'))
    return out.join(' · ')
  }

  function attackSlot(a: SheetAttack): Slot {
    const d = character?.derived?.attacks[a.id]
    const ranged = a.range_normal != null && a.reach == null
    const dmg = d?.parts?.map(([f, ty]) => `${f} ${damageType(ty)}`.trim()).join(' + ') || d?.damage || ''
    const hit =
      a.kind === 'save' ? `${t('rr.dc')} ${d?.dc ?? '?'} ${a.save ? abilityShort(a.save) : ''}`
      : a.kind === 'spell' ? t('ab.castsSpell')
      : a.kind === 'other' ? t('ab.gmResolves')
      : signed(d?.to_hit)
    return {
      key: `a:${a.id}`,
      glyph: a.kind === 'save' ? '✷' : a.kind === 'spell' ? '✦' : a.kind === 'other' ? '✎' : ranged ? '🏹' : '⚔',
      name: a.name,
      info: [hit, dmg, a.mastery ? masteryName(a.mastery) : '', costLabel(a.cost), limits(a)].filter(Boolean).join(' · '),
      dim: spent(a),
      run: () => startAttack(a),
    }
  }

  function spellSlot(sp: SheetSpell): Slot {
    const slots = sheet?.spellcasting.slots[String(sp.level)]
    const left = slots ? slots.max - slots.used : 0
    const what = sp.heal ? `${sp.damage} ${sp.heal === 'temp' ? t('play.tempHpShort') : t('play.healing')}` : `${sp.damage} ${damageType(sp.damage_type)}`.trim()
    if (sp.item) {
      // From an item: no slot, its charges (at will without a cost).
      const level = sp.cast_level ?? sp.level
      const it = sheet?.inventory.find((i) => i.id === sp.item)
      const left = store.itemCharges(sheet, sp)
      const cost = sp.item_charges ?? 0
      return {
        key: `s:${sp.id}`,
        glyph: sp.heal ? '♥' : '✦',
        name: sp.name,
        info: [
          it?.name ?? '',
          level ? t('play.lv', { n: level }) : t('s5.cantrip'),
          it?.consumed || it?.scroll ? t('ab.left', { n: it.qty }) : cost ? t('ab.charges', { n: cost }) : t('ab.atWill'),
          what,
          sp.save ? t('card.save', { ability: abilityShort(sp.save) }) : '',
          costLabel(sp.cost ?? sp.casting_time),
        ].filter(Boolean).join(' · '),
        pips: cost && it?.charges ? [left ?? 0, it.charges.max] : undefined,
        dim: !!cost && (left ?? 0) < cost,
        run: () => startSpell(sp),
      }
    }
    if (sp.per_day != null) {
      // A monster's spell: no slot, at will or X per day (this token's uses).
      const level = sp.cast_level ?? sp.level
      const usesLeft = sp.per_day ? Math.max(0, sp.per_day - (npc.uses?.[sp.id] ?? 0)) : 0
      return {
        key: `s:${sp.id}`,
        glyph: sp.heal ? '♥' : '✦',
        name: sp.name,
        info: [
          level ? t('play.lv', { n: level }) : t('s5.cantrip'),
          sp.per_day ? t('ab.perDay', { left: usesLeft, max: sp.per_day }) : t('ab.atWill'),
          what,
          sp.save ? t('card.save', { ability: abilityShort(sp.save) }) : '',
          costLabel(sp.cost ?? sp.casting_time),
        ].filter(Boolean).join(' · '),
        pips: sp.per_day ? [usesLeft, sp.per_day] : undefined,
        dim: !!sp.per_day && usesLeft <= 0,
        run: () => startSpell(sp),
      }
    }
    return {
      key: `s:${sp.id}`,
      glyph: sp.heal ? '♥' : '✦',
      name: sp.name,
      info: [sp.level ? t('play.lv', { n: sp.level }) : t('s5.cantrip'), what, sp.save ? t('card.save', { ability: abilityShort(sp.save) }) : ''].filter(Boolean).join(' · '),
      pips: sp.level ? [left, slots?.max ?? 0] : undefined,
      dim: sp.level > 0 && left <= 0,
      run: () => (hasSlot(sp) ? startSpell(sp) : store.toast(t('ab.noSlot', { name: sp.name }), 'error')),
    }
  }

  /** A slot of the spell's level or higher (or the Pact's) is left to cast it. */
  function hasSlot(sp: SheetSpell): boolean {
    if (!sp.level || !sheet) return true
    const sc = sheet.spellcasting
    const pact = sc.pact
    if (pact && pact.level >= sp.level && pact.used < pact.max) return true
    return Object.entries(sc.slots).some(([lv, x]) => Number(lv) >= sp.level && x.max - x.used > 0)
  }

  /** An effect stops it from casting (Wild Shape before Beast Spells): no spells in the bar. */
  const noCasting = $derived.by(() => {
    void store.objectsVersion
    return ((token.props.effects ?? []) as Effect[]).some((e) => e.modifiers.some((m) => m.kind === 'cant' && (m.types ?? []).includes('cast')))
  })

  const slots = $derived.by<Slot[]>(() => {
    if (!sheet) return []
    const spells = (noCasting ? [] : sheet.spells).filter((sp) => sp.prepared && sp.on !== 'hit' && (sp.damage || sp.effects?.length))
    const leveled = spells.filter((sp) => sp.level > 0).sort((a, b) => a.level - b.level)
    const cantrips = spells.filter((sp) => sp.level === 0)
    const multi: Slot[] = sheet.multiattack?.length
      ? [{
          key: 'multi',
          glyph: '⚔⚔',
          name: t('ab.multiattack'),
          info: sheet.multiattack.map((st) => `${st.count}× ${sheet.attacks.find((a) => a.id === st.attack_id)?.name ?? '?'}`).join(', '),
          dim: false,
          run: startMultiattack,
        }]
      : []
    const attacks = sheet.attacks.filter((a) => a.cost !== 'legendary').map(attackSlot)
    return [...multi, ...attacks, ...leveled.map(spellSlot), ...cantrips.map(spellSlot)].slice(0, 9)
  })
  const legendary = $derived((sheet?.attacks ?? []).filter((a) => a.cost === 'legendary'))
  let legendaryOpen = $state(false)
  let actionsOpen = $state(false)
  let asBonus = $state(false)

  /** Speed this turn: from the conditions and effects (data from the server), each Dash adds it. */
  const speed = $derived.by(() => {
    void store.objectsVersion
    const base = store.speedOf(token) ?? 0
    const dashes = Number(entry?.used?.dash ?? 0)
    return base * (1 + dashes)
  })

  /** What holds this creature (an effect with an escape DC, Web included, or a plain grapple): the
   *  Escape action, with the DC when known. */
  const holds = $derived.by(() => {
    void store.objectsVersion
    return ((token.props.effects ?? []) as Effect[]).filter(
      (e) => e.escape_dc || e.modifiers.some((m) => m.kind === 'condition' && (m.types ?? []).includes('grappled')),
    )
  })
  const escapeDc = $derived(Math.max(0, ...holds.map((e) => e.escape_dc ?? 0)))
  const escapeSkill = $derived.by(() => {
    const only = holds.find((e) => e.escape_with)?.escape_with
    return only ? skillName(only) : orList([skillName('athletics'), skillName('acrobatics')])
  })

  const STANDARD = $derived<{ id: string; label: string; target: boolean; bonus: boolean; hint: string }[]>([
    { id: 'dash', label: `🏃 ${t('ab.dash')}`, target: false, bonus: true, hint: t('ab.dashHint') },
    { id: 'disengage', label: `🌀 ${t('ab.disengage')}`, target: false, bonus: true, hint: t('ab.disengageHint') },
    { id: 'dodge', label: `🛡 ${t('ab.dodge')}`, target: false, bonus: false, hint: t('ab.dodgeHint') },
    { id: 'help', label: `🤝 ${t('ab.help')}`, target: true, bonus: false, hint: t('ab.helpHint') },
    { id: 'stand_up', label: `⬆ ${t('ab.standUp')}`, target: false, bonus: false, hint: t('ab.standUpHint') },
    { id: 'grapple', label: `🤼 ${t('ab.grapple')}`, target: true, bonus: false, hint: t('ab.grappleHint') },
    { id: 'shove', label: `💥 ${t('ab.shove')}`, target: true, bonus: false, hint: t('ab.shoveHint') },
    ...(holds.length
      ? [{ id: 'escape', label: `🔓 ${t('ab.escape')}`, target: false, bonus: false,
           hint: escapeDc ? t('ab.escapeHintDc', { dc: escapeDc, skill: escapeSkill }) : t('ab.escapeHint') }]
      : []),
    { id: 'hide', label: `🫥 ${t('ab.hide')}`, target: false, bonus: true, hint: t('ab.hideHint') },
    { id: 'search', label: `🔍 ${t('ab.search')}`, target: false, bonus: false, hint: t('ab.searchHint') },
    { id: 'study', label: `📜 ${t('ab.study')}`, target: false, bonus: false, hint: t('ab.studyHint') },
    { id: 'influence', label: `🗣 ${t('ab.influence')}`, target: false, bonus: false, hint: t('ab.influenceHint') },
    { id: 'utilize', label: `🔧 ${t('ab.utilize')}`, target: false, bonus: false, hint: t('ab.utilizeHint') },
    { id: 'magic', label: `✨ ${t('ab.magic')}`, target: false, bonus: false, hint: t('ab.magicHint') },
    { id: 'other', label: `… ${t('play.other')}`, target: false, bonus: false, hint: t('ab.otherHint') },
  ])

  /** Skills of the actions that are a check (mirror of CHECK_ACTIONS in actions.py). */
  const CHECK_SKILLS: Record<string, string[]> = {
    search: ['perception', 'insight', 'medicine', 'survival'],
    study: ['investigation', 'arcana', 'history', 'nature', 'religion'],
    influence: ['persuasion', 'deception', 'intimidation', 'performance', 'animal_handling'],
  }

  async function standard(s: (typeof STANDARD)[number]) {
    actionsOpen = false
    const id = asBonus && s.bonus ? `${s.id}:bonus` : s.id
    const skills = CHECK_SKILLS[s.id]
    if (skills) {
      const choice = await ui.choose(t('ab.pickSkill', { action: s.label.replace(/^\S+ /, '') }),
        skills.map((k) => ({ value: k, label: skillName(k) })))
      if (choice) store.act(token.id, { kind: 'standard', id }, [], { choice })
      return
    }
    if (s.target) {
      store.startTargeting({
        actorId: token.id,
        action: { kind: 'standard', id },
        label: s.label.replace(/^\S+ /, ''),
        multi: false,
        range: { reach: 5, normal: null, long: null },
      })
    } else store.act(token.id, { kind: 'standard', id }, [])
  }

  /** Features used from the bar (Rage, Action Surge); those used on a card stay off. */
  const features = $derived((sheet?.features ?? []).filter((f) => f.use && !f.use.on && (f.use.kind !== 'unshape' || !!sheet?.form)))
  /** Items with a use (a Potion of Healing): drunk or given from the bar too. */
  const items = $derived((sheet?.inventory ?? []).filter((i) => i.use && !i.use.on && i.qty > 0))
  const potionCost = $derived(store.option<string>('potion_action') === 'action' ? 'action' : 'bonus')

  function costLabel(cost: string | undefined): string {
    return cost === 'bonus' ? t('play.bonusAction') : cost === 'reaction' ? t('tracker.reaction') : cost === 'other' || cost === 'free' ? t('ab.free') : ''
  }

  function useFeature(f: SheetFeature) {
    actionsOpen = false
    if (f.use) store.startUse(token.id, 'feature', f.id, f.use, f.name)
  }

  function startMultiattack() {
    const first = sheet?.attacks.find((a) => a.id === sheet?.multiattack?.[0]?.attack_id)
    store.startTargeting({
      actorId: token.id,
      action: { kind: 'multiattack', id: '' },
      label: t('ab.multiTarget'),
      multi: false,
      range: { reach: first?.range_normal == null ? (first?.reach ?? 5) : (first?.reach ?? null), normal: first?.range_normal ?? null, long: first?.range_long ?? null },
    })
  }

  const allSpells = $derived(
    // Smites are cast from the card of a hit.
    (noCasting ? [] : (sheet?.spells ?? [])).filter((sp) => (sp.prepared || sp.level === 0) && sp.on !== 'hit').sort((a, b) => a.level - b.level),
  )
  let spellsOpen = $state(false)

  function startAttack(a: SheetAttack) {
    store.startAttack(token.id, a)
  }

  function startSpell(sp: SheetSpell) {
    spellsOpen = false
    if (character) store.startSpell(token.id, sp)
  }

  function togglePip(what: TurnAction) {
    if (entry) store.turnUse(entry.id, what, !entry.used?.[what])
  }

  function endTurn() {
    store.send({ type: 'turn.next' })
  }

  function onKey(e: KeyboardEvent) {
    if (keyIsBusy(e)) return
    if (e.ctrlKey && e.key === 'Enter' && myTurn) {
      e.preventDefault()
      endTurn()
      return
    }
    if (e.ctrlKey || e.metaKey || e.altKey || store.targeting) return
    const n = Number(e.key)
    if (Number.isInteger(n) && n >= 1 && n <= 9 && slots[n - 1]) {
      e.preventDefault()
      slots[n - 1].run()
    }
  }

  const PIPS = $derived<{ what: TurnAction; label: string; title: string }[]>([
    { what: 'action', label: t('ab.pipA'), title: t('tracker.action') },
    { what: 'bonus_action', label: t('ab.pipB'), title: t('play.bonusAction') },
    { what: 'reaction', label: t('ab.pipR'), title: t('tracker.reaction') },
  ])
</script>

<svelte:window onkeydown={onKey} />

{#if sheet && down}
  <div class="bar panel" role="toolbar" aria-label={t('sb.actions')}><span class="muted">{t('ab.down', { name: token.props.name ?? '' })}</span></div>
{:else if sheet}
  <div class="bar panel" role="toolbar" aria-label={t('sb.actions')}>
    {#if entry}
      <div class="economy">
        {#each PIPS as p (p.what)}
          {@const used = !!entry.used?.[p.what]}
          {@const extra = Number((entry.used as Record<string, unknown> | null)?.[`${p.what}_extra`] ?? 0)}
          {@const granted = Number((entry.used as Record<string, unknown> | null)?.[`granted_${p.what}`] ?? 0)}
          <button
            class="pip"
            class:used={used && extra >= granted}
            class:over={extra > granted}
            title={granted ? t('ab.pipGranted', { what: p.title, n: granted + 1, spent: used ? extra + 1 : 0 }) : extra ? t('ab.pipSpent', { what: p.title, n: extra + 1 }) : used ? t('ab.pipUsed', { what: p.title }) : t('ab.pipFree', { what: p.title })}
            onclick={() => togglePip(p.what)}>{p.label}{granted ? `×${granted + 1}` : ''}</button
          >
        {/each}
        <div class="move" class:over={(entry.moved ?? 0) > speed} title={t('ab.moveTitle')}>
          <div class="track"><div class="fill" style:width={`${Math.min(100, ((entry.moved ?? 0) / Math.max(1, speed)) * 100)}%`}></div></div>
          <span>{feetLabel(entry.moved ?? 0, metric)} / {feetLabel(speed, metric)}</span>
        </div>
        {#if (sheet.extra_attack ?? 1) > 1}
          <span class="atk" title={t('ab.atkTitle')}>{t('ab.atk', { n: (entry as TurnEntry & { attacks?: number }).attacks ?? 0, max: sheet.extra_attack ?? 1 })}</span>
        {/if}
      </div>
    {/if}

    <div class="slots">
      {#each slots as slot, i (slot.key)}
        <button class="slot" class:dim={slot.dim} title={`${slot.name}\n${slot.info}`} onclick={slot.run}>
          <span class="n">{i + 1}</span>
          <span class="glyph">{slot.glyph}</span>
          <span class="name">{slot.name}</span>
          {#if slot.pips}
            <span class="spips">{#each Array(slot.pips[1]) as _, k (k)}<i class:on={k < slot.pips[0]}></i>{/each}</span>
          {/if}
        </button>
      {/each}
    </div>

    {#if allSpells.length}
      <div class="pop-wrap">
        <button class="btn small" onclick={() => ((spellsOpen = !spellsOpen), (actionsOpen = legendaryOpen = false))} aria-expanded={spellsOpen}>✦ {t('play.spells')} ▾</button>
        {#if spellsOpen}
          <div class="pop panel">
            {#each allSpells as sp (sp.id)}
              {@const s = spellSlot(sp)}
              <button class="spell" class:dim={s.dim} onclick={s.run} title={sp.description}>
                <span class="glyph">{s.glyph}</span>
                <span class="name">{sp.name}</span>
                <small class="muted">{s.info}</small>
              </button>
            {/each}
          </div>
        {/if}
      </div>
    {/if}

    <div class="pop-wrap">
      <button class="btn small" onclick={() => ((actionsOpen = !actionsOpen), (spellsOpen = legendaryOpen = false))} aria-expanded={actionsOpen}>⚑ {t('sb.actions')} ▾</button>
      {#if actionsOpen}
        <div class="pop panel">
          <label class="check bonus-toggle"><input type="checkbox" bind:checked={asBonus} /> {t('ab.asBonus')}</label>
          {#each STANDARD as s (s.id)}
            <button class="spell" onclick={() => standard(s)} title={s.hint}>
              <span class="glyph">{s.label.split(' ')[0]}</span>
              <span class="name">{s.label.slice(s.label.indexOf(' ') + 1)}</span>
              <small class="muted">{s.hint}</small>
            </button>
          {/each}
          {#if entry}
            <button class="spell" onclick={() => ((actionsOpen = false), store.startReady(token.id))} title={t('ab.readyHint')}>
              <span class="glyph">⏳</span>
              <span class="name">{t('ab.ready')}</span>
              <small class="muted">{t('ab.readyHint')}</small>
            </button>
          {/if}
          {#each features as f (f.id)}
            {@const r = sheet.resources.find((x) => x.id === f.resource_id)}
            {@const left = r ? r.max - r.used : null}
            <button class="spell" class:dim={left !== null && left < (f.use?.amount ?? 1)} onclick={() => useFeature(f)} title={f.name}>
              <span class="glyph">✧</span>
              <span class="name">{f.name}</span>
              <small class="muted">{[costLabel(f.use?.cost), left !== null && r ? `${left}/${r.max}` : ''].filter(Boolean).join(' · ')}</small>
            </button>
          {/each}
          {#each items as it (it.id)}
            {@const charges = it.charges ? it.charges.max - it.charges.used : null}
            <button class="spell" class:dim={charges !== null && charges < 1}
              onclick={() => ((actionsOpen = false), it.use && store.startUse(token.id, 'item', it.id, it.use, it.name))} title={it.name}>
              <span class="glyph">🧪</span>
              <span class="name">{it.name}</span>
              <small class="muted">{[costLabel(it.ref.startsWith('srd-2024_potion') ? potionCost : it.use?.cost), charges !== null ? t('ab.charges', { n: charges }) : it.qty > 1 ? `×${it.qty}` : ''].filter(Boolean).join(' · ')}</small>
            </button>
          {/each}
        </div>
      {/if}
    </div>

    {#if legendary.length}
      <div class="pop-wrap">
        <button class="btn small" onclick={() => ((legendaryOpen = !legendaryOpen), (spellsOpen = actionsOpen = false))} aria-expanded={legendaryOpen}
          title={t('ab.legendaryLeft')}>◆ {legendaryLeft}/{(sheet.legendary_uses ?? 0) + (npc.lair ? 1 : 0)} ▾</button>
        {#if legendaryOpen}
          <div class="pop panel">
            {#each legendary as a (a.id)}
              {@const s = attackSlot(a)}
              <button class="spell" class:dim={s.dim} onclick={() => ((legendaryOpen = false), startAttack(a))} title={a.notes}>
                <span class="glyph">◆</span>
                <span class="name">{a.name}</span>
                <small class="muted">{s.info}</small>
              </button>
            {/each}
          </div>
        {/if}
      </div>
    {/if}

    {#if store.isGm}
      <button class="btn small" class:active-toggle={store.hiddenActions} aria-pressed={store.hiddenActions}
        title={t('ab.hidden')}
        onclick={() => (store.hiddenActions = !store.hiddenActions)}>{store.hiddenActions ? '🙈' : '👁'}</button>
    {/if}

    {#each store.movableZones(token) as { effect, zone } (effect.id)}
      {@const cost = zone.move_cost === 'bonus' ? t('ab.costBonus') : zone.move_cost === 'free' ? t('ab.costFree') : t('ab.costAction')}
      <button class="btn small" onclick={() => store.startZoneMove(token.id, effect)}
        title={t('ab.moveZoneHint', { feet: feetLabel(zone.move_ft ?? 0, store.measurement === 'metric'), cost })}>✥ {t('ab.moveZone', { zone: zone.name })}</button>
    {/each}

    {#each store.sparingZones(token) as { effect, zone } (effect.id)}
      <button class="btn small" onclick={() => store.spareZone(token.id, effect)}
        title={t('ab.spareZoneHint')}>🛡 {t('ab.spareZone', { zone: zone.name })}</button>
    {/each}

    {#if entry?.ready}
      <button class="btn small primary" onclick={() => store.releaseReady(token.id)}
        title={t('prompt.readied', { name: entry.ready.name, trigger: entry.ready.trigger })}>⏳ {t('ab.release', { name: entry.ready.name })}</button>
    {/if}

    {#if myTurn}
      <button class="btn small primary end" onclick={endTurn} title={t('turn.endMine')}>{t('turn.end')} ⏎</button>
    {/if}
  </div>
{/if}

<style>
  .bar {
    display: flex;
    align-items: center;
    gap: 10px;
    padding: 6px 8px;
    max-width: min(92vw, 980px);
  }
  .economy {
    display: flex;
    align-items: center;
    gap: 5px;
    padding-right: 10px;
    border-right: 1px solid var(--border);
  }
  .pip {
    width: 24px;
    height: 24px;
    border-radius: 50%;
    border: 1.5px solid var(--success);
    background: color-mix(in srgb, var(--success) 22%, transparent);
    color: var(--text);
    font-size: 0.7rem;
    font-weight: 800;
    padding: 0;
    cursor: pointer;
  }
  .pip.used {
    border-color: var(--border);
    background: var(--surface-3);
    color: var(--text-muted);
  }
  .pip.over {
    box-shadow: 0 0 0 2px var(--danger);
  }
  .move {
    display: flex;
    flex-direction: column;
    gap: 2px;
    min-width: 92px;
    font-size: 0.68rem;
    color: var(--text-muted);
  }
  .track {
    height: 5px;
    border-radius: 3px;
    background: var(--surface-3);
    overflow: hidden;
  }
  .fill {
    height: 100%;
    background: var(--gradient-accent);
  }
  .move.over .fill {
    background: var(--danger);
  }
  .atk {
    font-size: 0.72rem;
    font-weight: 700;
    color: var(--text-muted);
  }
  .slots {
    display: flex;
    gap: 5px;
    overflow-x: auto;
  }
  .slot {
    position: relative;
    flex: none;
    width: 62px;
    height: 54px;
    display: flex;
    flex-direction: column;
    align-items: center;
    justify-content: center;
    gap: 1px;
    border: 1px solid var(--border);
    border-radius: 10px;
    background: var(--surface-2);
    cursor: pointer;
    padding: 2px 3px;
  }
  .slot:hover {
    border-color: var(--accent);
    box-shadow: 0 0 12px color-mix(in srgb, var(--accent) 35%, transparent);
  }
  .slot.dim {
    opacity: 0.5;
  }
  .n {
    position: absolute;
    top: 2px;
    left: 5px;
    font-size: 0.6rem;
    color: var(--text-muted);
  }
  .glyph {
    font-size: 1.05rem;
    line-height: 1;
  }
  .name {
    max-width: 100%;
    font-size: 0.64rem;
    white-space: nowrap;
    overflow: hidden;
    text-overflow: ellipsis;
  }
  .spips {
    display: flex;
    gap: 2px;
  }
  .spips i {
    width: 5px;
    height: 5px;
    border-radius: 50%;
    background: var(--surface-4);
  }
  .spips i.on {
    background: var(--accent-3);
  }
  .pop-wrap {
    position: relative;
  }
  .pop {
    position: absolute;
    bottom: calc(100% + 8px);
    right: 0;
    width: 280px;
    max-height: 340px;
    overflow-y: auto;
    display: flex;
    flex-direction: column;
    gap: 3px;
    padding: 6px;
    z-index: 5;
  }
  .spell {
    display: grid;
    grid-template-columns: 22px 1fr;
    grid-template-rows: auto auto;
    text-align: left;
    border: 1px solid transparent;
    background: none;
    border-radius: 8px;
    padding: 4px 6px;
    cursor: pointer;
  }
  .spell:hover {
    border-color: var(--accent);
    background: var(--surface-3);
  }
  .spell .glyph {
    grid-row: span 2;
  }
  .spell small {
    font-size: 0.7rem;
  }
  .spell.dim {
    opacity: 0.55;
  }
  .active-toggle {
    border-color: var(--highlight);
    box-shadow: 0 0 10px color-mix(in srgb, var(--highlight) 40%, transparent);
  }
  .bonus-toggle {
    font-size: 0.75rem;
    padding: 2px 6px 6px;
  }
  .end {
    margin-left: auto;
    white-space: nowrap;
  }
</style>
