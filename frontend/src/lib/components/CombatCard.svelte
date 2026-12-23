<script lang="ts">
  import type { CardRow, ChatMessage, CombatCard, Roll } from '../net/protocol'
  import { store } from '../state/game.svelte'
  import { feetLabel } from '../canvas/rules'
  import { ui } from '../state/ui.svelte'
  import { STATUSES, statusLabel } from '../util/statuses'
  import RollView from './RollView.svelte'
  import { abilityShort, damageType, t } from '../i18n/index.svelte'

  let { msg, card }: { msg: ChatMessage; card: CombatCard } = $props()

  let open = $state(false)
  let showAll = $state(false)
  /** Row whose "+ Damage" field is open. */
  let adding = $state<string | null>(null)
  let extra = $state('')

  const inline = $derived(msg.roll?.inline ?? [])
  const undone = $derived(!!card.undone_by)
  // Undone, or countered by a reaction: nothing more can be done with it.
  const countered = $derived(store.isCountered(card))
  const stale = $derived(undone || countered)
  const mine = $derived(store.isGm || card.author_id === store.me?.id)
  const rows = $derived(showAll ? card.rows : card.rows.slice(0, 3))
  const targets = $derived(card.rows.filter((r) => r.token_id))

  const OUTCOME = $derived<Record<string, { label: string; cls: string }>>({
    hit: { label: t('card.hit'), cls: 'hit' },
    'critical hit': { label: t('card.crit'), cls: 'crit' },
    miss: { label: t('card.miss'), cls: 'miss' },
    'critical miss': { label: t('card.miss'), cls: 'miss' },
    rolled: { label: t('card.rolled'), cls: 'rolled' },
    saved: { label: t('card.saved'), cls: 'miss' },
    failed: { label: t('card.failed'), cls: 'hit' },
    passed: { label: t('card.pass'), cls: 'miss' },
    pending: { label: t('card.roll'), cls: 'pending' },
    healed: { label: t('card.healed'), cls: 'hit' },
    affected: { label: t('card.on'), cls: 'rolled' },
  })

  /** Outcome badge of the whole card: the best result among its targets, or the save counts. */
  const badge = $derived.by(() => {
    if (card.check) {
      const waiting = card.rows.some((r) => r.outcome === 'pending')
      if (card.group) return { label: t('card.group', { mark: card.group.success ? '✓' : '✗', passed: card.group.passed, total: card.group.total }), cls: card.group.success ? 'miss' : 'hit' }
      return { label: card.check.dc ? t('card.dc', { dc: card.check.dc }) : card.check.mode === 'blind' ? t('card.blind') : t('card.check'), cls: waiting ? 'pending' : 'rolled' }
    }
    if (card.save) {
      const failed = card.rows.filter((r) => r.outcome === 'failed').length
      const saved = card.rows.filter((r) => r.outcome === 'saved').length
      const waiting = card.rows.some((r) => r.outcome === 'pending')
      return {
        label: `${abilityShort(card.save.ability)} ${card.save.dc} · ${failed}✗ ${saved}✓`,
        cls: waiting ? 'pending' : 'rolled',
      }
    }
    const order = ['critical hit', 'hit', 'healed', 'affected', 'rolled', 'miss', 'critical miss']
    const best = order.find((o) => card.rows.some((r) => r.outcome === o))
    return best ? OUTCOME[best] : null
  })
  const waiting = $derived(card.rows.filter((r) => r.outcome === 'pending'))

  let menuFor = $state<string | null>(null)
  // The GM menu is fixed to the window: the card clips anything that overflows it.
  let menuPos = $state({ left: 0, top: 0 })

  function toggleMenu(e: MouseEvent, id: string) {
    if (menuFor === id) {
      menuFor = null
      return
    }
    const r = (e.currentTarget as HTMLElement).getBoundingClientRect()
    menuPos = { left: Math.max(8, Math.min(r.left, window.innerWidth - 200)), top: r.bottom + 4 }
    menuFor = id
  }

  function closeMenu(e: Event) {
    if (menuFor && !(e.target as HTMLElement).closest?.('.gm-menu')) menuFor = null
  }
  const applyMode = $derived(store.option<string>('auto_apply'))

  function canApply(r: CardRow): boolean {
    if (store.isGm) return true
    const o = r.token_id ? store.objects.get(r.token_id) : undefined
    return applyMode === 'manual' && !!o && store.controls(o)
  }

  async function editDamage(r: CardRow) {
    menuFor = null
    const raw = await ui.ask(t('card.damageAsk', { name: r.name }), String(r.taken ?? 0))
    const n = Math.round(Number(raw))
    if (raw !== null && Number.isFinite(n) && n >= 0 && r.token_id)
      store.send({ type: 'combat.override', card_id: msg.id, target_id: r.token_id, damage: n })
  }

  function flip(r: CardRow) {
    menuFor = null
    if (r.token_id) store.send({ type: 'combat.override', card_id: msg.id, target_id: r.token_id, flip: true })
  }

  /** Can use a feature of the token `by` (the target or the attacker of a hit). */
  function canUse(by: string | undefined): boolean {
    const o = by ? store.objects.get(by) : undefined
    return !!o && (store.isGm || store.controls(o))
  }

  function canRoll(r: CardRow): boolean {
    const o = r.token_id ? store.objects.get(r.token_id) : undefined
    return !!o && (store.isGm || store.controls(o))
  }

  const heading = $derived.by(() => {
    if (card.check) return card.check.mode === 'blind' ? t('card.blindRoll') : card.check.mode === 'gm' ? t('card.gmAsksPrivate') : t('card.gmAsks')
    if (!targets.length) return card.actor_name
    const names = targets.length > 2 ? t('card.targets', { n: targets.length }) : targets.map((r) => r.name).join(', ')
    return `${card.actor_name} → ${names}`
  })

  function roll(i: number | null | undefined): Roll | null {
    return typeof i === 'number' ? (inline[i] ?? null) : null
  }

  function icon(status: string): string {
    return STATUSES.find((s) => s.id === status)?.icon ?? status
  }

  function damageText(r: CardRow): string {
    const parts = (r.damage ?? []).filter((d) => !card.undone_seqs.includes(d.seq ?? -1))
    if (r.taken != null) {
      const types = [...new Set(parts.map((d) => damageType(d.type)).filter(Boolean))].join(', ')
      return `−${r.taken}${types ? ` ${types}` : ''}`
    }
    return parts.map((d) => `${d.total} ${damageType(d.type)}`.trim()).join(' + ')
  }

  function health(r: CardRow): string {
    if (r.hp) return `${r.hp.current}/${r.hp.max}${r.hp.temp ? ` +${r.hp.temp}` : ''}`
    return r.state && r.monster ? r.state : ''
  }

  function submitExtra(r: CardRow) {
    const m = /^\s*([0-9d+\-*\s()]+?)\s*([a-z]*)\s*$/i.exec(extra)
    if (m && r.token_id) store.addDamage(msg.id, r.token_id, m[1].replace(/\s+/g, ''), m[2] || null)
    adding = null
    extra = ''
  }
</script>

<svelte:window onpointerdown={closeMenu} onscrollcapture={() => (menuFor = null)} />

<div class="card" class:undone={stale} class:hidden={card.hidden}>
  <header>
    <button class="title" onclick={() => (open = !open)} aria-expanded={open} title={`${heading} · ${card.action}\n${t('card.showDice')}`}>
      <span class="dot" style:background={msg.color}></span>
      <span class="who">{heading}</span>
      <span class="action">· {card.action}</span>
    </button>
    {#if badge}<span class="badge-out {badge.cls}">{badge.label}</span>{/if}
    {#if mine && card.seqs.length}
      {#if undone}
        <button class="icon" title={t('tools.redo')} aria-label={t('tools.redo')} onclick={() => store.redoCard(msg.id)}>↷</button>
      {:else}
        <button class="icon" title={t('card.undoAction')} aria-label={t('tools.undo')} onclick={() => store.undoCard(msg.id)}>↶</button>
      {/if}
    {/if}
  </header>

  {#each rows as r, i (i)}
    <div class="row">
      {#if r.token_id}<span class="name">{r.name}</span>{/if}
      {#if r.attack}<span class="hp">{r.attack}</span>{/if}
      {#if r.outcome === 'pending'}
        {#if canRoll(r) && !stale}
          <button class="rollbtn" title={t('card.rollSave')}
            onclick={(e) => r.token_id && store.rollPending(msg.id, r.token_id, e.shiftKey ? 'advantage' : e.ctrlKey ? 'disadvantage' : 'normal')}
            >🎲 {card.check ? t('card.rollButton') : t('card.save', { ability: abilityShort(r.save ?? '') })}</button
          >
        {:else}
          <span class="mini pending">⏳ {card.check ? t('card.waiting') : t('card.save', { ability: abilityShort(r.save ?? '') })}</span>
        {/if}
      {:else if card.check}
        <span class="mini {OUTCOME[r.outcome]?.cls ?? 'rolled'}" data-outcome={r.outcome}
          >{r.total != null ? r.total : ''}{r.outcome === 'passed' ? ' ✓' : r.outcome === 'failed' ? ' ✗' : ''}{r.notes?.length ? ` ${r.notes[0]}` : ''}</span
        >
      {:else if r.outcome && OUTCOME[r.outcome] && (targets.length > 1 || card.save)}
        <span class="mini {OUTCOME[r.outcome].cls}">{OUTCOME[r.outcome].label}{r.total != null && card.save ? ` ${r.total}` : ''}</span>
      {/if}
      {#if !stale && r.outcome === 'failed' && r.options?.some((o) => !o.on) && canRoll(r)}
        {#each r.options.filter((o) => !o.on) as o (o.id)}
          <button class="lr" title={t('card.optionTitle', { name: o.name })}
            onclick={() => r.token_id && store.send({ type: 'combat.option', card_id: msg.id, target_id: r.token_id, feature_id: o.id })}
            >↻ {o.name}</button
          >
        {/each}
      {/if}
      {#if !stale && (r.outcome === 'hit' || r.outcome === 'critical hit') && r.options?.length}
        {#each r.options.filter((o) => o.on !== 'damaged' && canUse(o.by)) as o (o.id)}
          {#if o.slots?.length}
            {#each o.slots as slot (slot)}
              <button class="lr" title={o.no_stop ? t('card.critNoStop', { name: o.name }) : o.on === 'hit_by' ? t('card.reactCastTitle', { name: o.name, slot }) : t('card.castOnHitTitle', { name: o.name, slot })}
                onclick={() => r.token_id && store.send({ type: 'combat.option', card_id: msg.id, target_id: r.token_id, feature_id: o.id, row: i, slot })}
                >{o.no_stop ? '⚠' : '✦'} {o.slots.length > 1 ? t('card.castOnHit', { name: o.name, slot }) : o.name}</button
              >
            {/each}
          {:else}
            <button class="lr" title={o.no_stop ? t('card.critNoStop', { name: o.name }) : o.cost === 'reaction' ? t('card.reactTitle', { name: o.name }) : t('card.hitOptionTitle', { name: o.name })}
              onclick={() => r.token_id && store.send({ type: 'combat.option', card_id: msg.id, target_id: r.token_id, feature_id: o.id, row: i })}
              >{o.no_stop ? '⚠' : '✦'} {o.name}</button
            >
          {/if}
        {/each}
      {/if}
      {#if !stale && r.options?.some((o) => o.on === 'damaged')}
        {#each r.options.filter((o) => o.on === 'damaged' && canUse(o.by)) as o (o.id)}
          {#each o.slots?.length ? o.slots : [undefined] as slot (slot ?? 0)}
            <button class="lr" title={slot ? t('card.reactCastTitle', { name: o.name, slot }) : t('card.reactTitle', { name: o.name })}
              onclick={() => r.token_id && store.send({ type: 'combat.option', card_id: msg.id, target_id: r.token_id, feature_id: o.id, row: i, ...(slot ? { slot } : {}) })}
              >⟲ {slot && o.slots && o.slots.length > 1 ? t('card.castOnHit', { name: o.name, slot }) : o.name}</button
            >
          {/each}
        {/each}
      {/if}
      {#if !stale && r.outcome === 'miss' && r.options?.length}
        {#each r.options.filter((o) => canUse(o.by)) as o (o.id)}
          <button class="lr" title={o.on === 'follow_up' ? t('card.hitOptionTitle', { name: o.name }) : t('card.missOptionTitle', { name: o.name })}
            onclick={() => r.token_id && store.send({ type: 'combat.option', card_id: msg.id, target_id: r.token_id, feature_id: o.id, row: i })}
            >{o.on === 'follow_up' ? '✦' : '↻'} {o.name}</button
          >
        {/each}
      {/if}
      {#if store.isGm && !stale && r.outcome === 'failed' && r.lr}
        <button class="lr" title={t('card.lrTitle')}
          onclick={() => r.token_id && store.send({ type: 'combat.legendary_resistance', card_id: msg.id, target_id: r.token_id })}
          >◆ {t('card.lr', { n: r.lr })}</button
        >
      {/if}
      {#if r.pending_apply}
        <span class="dmg">≈{r.proposed}</span>
        {#if canApply(r) && !stale}
          <button class="rollbtn" onclick={() => r.token_id && store.send({ type: 'combat.apply_row', card_id: msg.id, target_id: r.token_id })}>{t('card.apply')}</button>
        {:else}
          <span class="mini pending">{t('card.waitingGm')}</span>
        {/if}
      {/if}
      {#if store.isGm && !stale && r.token_id && (r.outcome === 'hit' || r.outcome === 'critical hit' || r.outcome === 'miss' || r.taken != null)}
        <span class="gm-menu">
          <button class="icon small" title={t('card.changeTitle')} aria-label={t('card.change')} onclick={(e) => r.token_id && toggleMenu(e, r.token_id)}>⋯</button>
          {#if menuFor === r.token_id}
            <span class="menu panel" style:left="{menuPos.left}px" style:top="{menuPos.top}px">
              {#if r.taken != null}<button onclick={() => editDamage(r)}>{t('card.editDamage')}</button>{/if}
              {#if card.kind === 'attack' && (r.outcome === 'hit' || r.outcome === 'critical hit' || r.outcome === 'miss')}
                <button onclick={() => flip(r)}>{r.outcome === 'miss' ? t('card.makeHit') : t('card.makeMiss')}</button>
              {/if}
            </span>
          {/if}
        </span>
      {/if}
      {#if r.healed}<span class="heal">+{r.heal_kind === 'temp' ? t('card.healedTemp', { n: r.healed }) : r.healed}</span>{/if}
      {#if r.effect}<span class="effect">{r.effect}</span>{/if}
      {#if r.total != null && !r.token_id}<span class="num">{r.total}</span>{/if}
      {#if damageText(r)}<span class="dmg" class:applied={r.taken != null}>{damageText(r)}</span>{/if}
      {#if health(r)}<span class="hp">{health(r)}</span>{/if}
      {#each r.added ?? [] as s (s)}<span class="status" title={statusLabel(s)}>{icon(s)}</span>{/each}
      {#if r.conc}<span class="conc" title={t('card.concentration')}>◎ {r.conc === 'kept' ? t('card.concKept') : t('card.concLost')}</span>{/if}
      {#if mine && !stale && r.token_id && (r.outcome === 'hit' || r.outcome === 'critical hit')}
        {#if adding === r.token_id}
          <form class="extra" onsubmit={(e) => (e.preventDefault(), submitExtra(r))}>
            <!-- svelte-ignore a11y_autofocus -->
            <input bind:value={extra} placeholder={t('card.extraPlaceholder')} aria-label={t('card.extraDamage')} autofocus onblur={() => !extra && (adding = null)} />
          </form>
        {:else}
          <button class="plus" title={t('card.addDamageTitle')} onclick={() => ((adding = r.token_id), (extra = ''))}>＋ {t('card.damage')}</button>
        {/if}
      {/if}
    </div>
    {#if r.notes?.length}<div class="sub">{r.notes.join(' · ')}</div>{/if}
  {/each}
  {#if card.rows.length > 3 && !showAll}
    <button class="more" onclick={() => (showAll = true)}>{t('card.more', { n: card.rows.length - 3 })} ▸</button>
  {/if}
  {#if card.note}<p class="note" data-testid="attack-note">{card.note}</p>{/if}
  {#if card.notes?.length}<div class="sub">{card.notes.join(' · ')}</div>{/if}
  {#if card.warnings?.length}<div class="warn">{card.warnings.join(' · ')}</div>{/if}
  {#if card.by_hand}<div class="hand" data-testid="by-hand">✋ {t('card.byHand', { text: card.by_hand })}</div>{/if}
  {#if store.isGm && waiting.length && !stale}
    <button class="more" onclick={() => store.rollRest(msg.id)}>{t('card.rollRest', { n: waiting.length })}</button>
  {/if}
  {#if card.duration}<div class="sub">{t('card.duration', { duration: card.duration })}</div>{/if}
  {#if undone}<div class="sub">{t('card.undoneBy', { name: card.undone_by ?? '' })}</div>{/if}
  {#if countered && !undone}<div class="warn">{t('card.counteredBy', { name: card.countered?.by ?? '' })}</div>{/if}
  {#if !stale && card.options?.length}
    <div class="row">
      {#each card.options.filter((o) => canUse(o.by)) as o (o.id)}
        {#each o.slots?.length ? o.slots : [undefined] as slot (slot ?? 0)}
          <button class="lr" title={slot ? t('card.reactCastTitle', { name: o.name, slot }) : t('card.reactTitle', { name: o.name })}
            onclick={() => o.at && store.send({ type: 'combat.option', card_id: msg.id, target_id: o.at, feature_id: o.id, ...(slot ? { slot } : {}) })}
            >⟲ {store.objects.get(o.by ?? '')?.props.name ?? ''}: {slot && o.slots && o.slots.length > 1 ? t('card.castOnHit', { name: o.name, slot }) : o.name}</button
          >
        {/each}
      {/each}
    </div>
  {/if}

  {#if open}
    <div class="details">
      {#each card.rows as r, i (i)}
        {@const d20 = roll(r.d20)}
        {#if d20}
          <div class="label">
            {card.check ? card.action : card.save ? t('card.save', { ability: abilityShort(card.save.ability) }) : t('card.attack')}{r.token_id ? ` · ${r.name}` : ''}{r.dc != null ? ` · ${t('card.dc', { dc: r.dc })}` : ''}{r.ac != null ? ` · ${t('card.ac', { ac: r.ac })}` : ''}{r.distance ? ` · ${feetLabel(r.distance, store.measurement === 'metric')}` : ''}
          </div>
          <RollView roll={d20} />
        {/if}
        {#each r.damage ?? [] as d, j (j)}
          {@const dr = roll(d.roll)}
          {#if dr}
            <div class="label">{d.extra ? t('card.extraDamageType', { type: damageType(d.type) }) : t('card.damageType', { type: damageType(d.type) })}</div>
            <RollView roll={dr} />
          {/if}
        {/each}
      {/each}
      {#if card.reasons?.length}<div class="sub">{card.reasons.join(' · ')}</div>{/if}
      {#if card.text}<p class="text">{card.text}</p>{/if}
    </div>
  {/if}
</div>

<style>
  .card {
    margin-top: 4px;
    border: 1px solid var(--border);
    border-radius: 10px;
    background: var(--gradient-surface);
    overflow: hidden;
  }
  .card.hidden {
    border-style: dashed;
  }
  .card.undone {
    opacity: 0.55;
  }
  .card.undone .row {
    text-decoration: line-through;
  }
  header {
    display: flex;
    align-items: center;
    gap: 6px;
    padding: 6px 8px;
  }
  .title {
    flex: 1;
    min-width: 0;
    display: flex;
    align-items: center;
    gap: 6px;
    border: none;
    background: none;
    padding: 0;
    cursor: pointer;
    text-align: left;
  }
  .dot {
    flex: none;
    width: 8px;
    height: 8px;
    border-radius: 50%;
  }
  .who {
    font-weight: 700;
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
  }
  .action {
    color: var(--text-muted);
    white-space: nowrap;
    overflow: hidden;
    text-overflow: ellipsis;
  }
  .badge-out,
  .mini {
    flex: none;
    font-size: 0.68rem;
    font-weight: 800;
    letter-spacing: 0.06em;
    padding: 2px 7px;
    border-radius: 999px;
    border: 1px solid currentColor;
  }
  .mini {
    font-size: 0.6rem;
    padding: 0 5px;
  }
  .hit {
    color: var(--success);
  }
  .crit {
    color: var(--highlight);
    box-shadow: 0 0 10px color-mix(in srgb, var(--highlight) 45%, transparent);
  }
  .miss {
    color: var(--text-muted);
  }
  .rolled {
    color: var(--accent-3);
  }
  .pending {
    color: var(--connecting);
  }
  .rollbtn {
    border: 1px solid var(--connecting);
    background: color-mix(in srgb, var(--connecting) 16%, transparent);
    color: var(--text);
    border-radius: 999px;
    padding: 1px 9px;
    font-size: 0.74rem;
    font-weight: 700;
    cursor: pointer;
  }
  .gm-menu {
    position: relative;
  }
  .icon.small {
    width: 20px;
    height: 18px;
    font-size: 0.7rem;
  }
  .menu {
    position: fixed;
    z-index: var(--z-menu);
    display: flex;
    flex-direction: column;
    padding: 4px;
    white-space: nowrap;
  }
  .menu button {
    border: none;
    background: none;
    text-align: left;
    padding: 4px 8px;
    border-radius: 6px;
    cursor: pointer;
    font-size: 0.78rem;
  }
  .menu button:hover {
    background: var(--surface-3);
  }
  .lr {
    border: 1px solid var(--highlight);
    background: color-mix(in srgb, var(--highlight) 15%, transparent);
    color: var(--text);
    border-radius: 999px;
    padding: 0 8px;
    font-size: 0.72rem;
    cursor: pointer;
  }
  .heal {
    font-weight: 700;
    color: var(--success);
  }
  .effect {
    font-size: 0.74rem;
    padding: 0 6px;
    border-radius: 999px;
    border: 1px solid var(--accent-2);
    color: var(--accent-2);
  }
  .icon {
    flex: none;
    border: 1px solid var(--border);
    background: var(--surface-3);
    border-radius: 6px;
    width: 24px;
    height: 22px;
    padding: 0;
    cursor: pointer;
    color: var(--text);
  }
  .icon:hover {
    border-color: var(--accent);
  }
  .row {
    display: flex;
    align-items: center;
    flex-wrap: wrap;
    gap: 6px;
    padding: 3px 10px;
    font-size: 0.86rem;
    border-top: 1px solid color-mix(in srgb, var(--border) 60%, transparent);
  }
  .name {
    font-weight: 600;
  }
  .num {
    font-weight: 800;
  }
  .dmg {
    font-weight: 700;
    color: var(--text);
  }
  .dmg.applied {
    color: var(--danger);
  }
  .hp {
    font-size: 0.78rem;
    color: var(--text-muted);
  }
  .status {
    font-size: 0.85rem;
  }
  .conc {
    font-size: 0.75rem;
    color: var(--accent-3);
  }
  .plus,
  .more {
    margin-left: auto;
    border: 1px dashed var(--border);
    background: none;
    border-radius: 999px;
    font-size: 0.72rem;
    padding: 1px 8px;
    cursor: pointer;
    color: var(--text-muted);
  }
  .plus:hover,
  .more:hover {
    color: var(--text);
    border-color: var(--accent);
  }
  .more {
    margin: 2px 10px 4px;
  }
  .extra {
    margin-left: auto;
  }
  .extra input {
    width: 120px;
    padding: 2px 6px;
    font-size: 0.78rem;
  }
  .sub,
  .warn {
    padding: 0 10px 4px;
    font-size: 0.74rem;
    color: var(--text-muted);
  }
  .warn {
    color: var(--danger);
  }
  .hand {
    padding: 0 10px 4px;
    font-size: 0.74rem;
    color: var(--connecting);
  }
  .details {
    border-top: 1px solid var(--border);
    padding: 6px 8px;
    display: flex;
    flex-direction: column;
    gap: 4px;
  }
  .label {
    font-size: 0.72rem;
    color: var(--text-muted);
    text-transform: uppercase;
    letter-spacing: 0.05em;
  }
  .note {
    margin: 4px 0 0;
    padding: 3px 8px;
    border-left: 2px solid var(--accent);
    font-size: 0.8rem;
    white-space: pre-wrap;
  }
  .text {
    margin: 4px 0 0;
    font-size: 0.78rem;
    color: var(--text-muted);
    white-space: pre-wrap;
  }
</style>
