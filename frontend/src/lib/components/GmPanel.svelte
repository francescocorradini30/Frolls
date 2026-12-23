<script lang="ts">
  import { feetLabel } from '../canvas/rules'
  import { t } from '../i18n/index.svelte'
  import { store } from '../state/game.svelte'
  import { STATUS_ICON, statusLabel } from '../util/statuses'
  import EncounterBuilder from './EncounterBuilder.svelte'
  import GmChecklist from './GmChecklist.svelte'
  import type { Character, Effect } from '../net/protocol'

  type View = 'party' | 'encounter' | 'checklist'
  type SortKey = 'name' | 'hp' | 'ac' | 'pp' | 'ins' | 'inv' | 'speed'

  const VIEW_KEY = 'frolls.gmView'
  function loadView(): View {
    try {
      const v = localStorage.getItem(VIEW_KEY)
      return v === 'encounter' || v === 'checklist' ? v : 'party'
    } catch {
      return 'party'
    }
  }
  let view = $state<View>(loadView())
  $effect(() => {
    try {
      localStorage.setItem(VIEW_KEY, view)
    } catch {
      /* storage blocked: the view is not remembered */
    }
  })

  let sortKey = $state<SortKey>('name')
  let sortDesc = $state(false)
  let selected = $state<string[]>([])

  interface Row {
    c: Character
    tokenId: string | null
    statuses: string[]
    effects: Effect[]
    concentrating: string | null
    hp: { current: number; max: number; temp: number }
    ac: number
    speed: number
    pp: number
    ins: number
    inv: number
    online: boolean
    color: string
  }

  const rows = $derived.by<Row[]>(() => {
    void store.objectsVersion
    const list: Row[] = []
    for (const c of store.characters) {
      if (!c.player_id || c.archived || !c.sheet || !c.derived) continue
      let tokenId: string | null = null
      for (const o of store.objects.values()) {
        if (o.kind === 'token' && o.props.represents === c.id) {
          tokenId = o.id
          break
        }
      }
      const tok = tokenId ? store.objects.get(tokenId) : undefined
      const player = store.players.find((p) => p.id === c.player_id)
      list.push({
        c,
        tokenId,
        statuses: tok?.props.statuses ?? [],
        effects: tok?.props.effects ?? [],
        concentrating: tok?.props.concentrating?.name ?? null,
        hp: c.sheet.hp,
        ac: c.sheet.ac,
        speed: c.sheet.speed,
        pp: c.derived.passive_perception,
        ins: c.derived.passive_insight,
        inv: c.derived.passive_investigation,
        online: !!player?.online,
        color: player?.color ?? 'var(--text-muted)',
      })
    }
    const value = (r: Row): number | string =>
      sortKey === 'name' ? r.c.name.toLowerCase() : sortKey === 'hp' ? r.hp.current / Math.max(1, r.hp.max) : r[sortKey]
    list.sort((a, b) => {
      const va = value(a)
      const vb = value(b)
      const d = va < vb ? -1 : va > vb ? 1 : 0
      return sortDesc ? -d : d
    })
    return list
  })

  /** The rows the footer acts on: the selected ones, or every PC. */
  const targets = $derived(selected.length ? rows.filter((r) => selected.includes(r.c.id)) : rows)

  function sortBy(key: SortKey) {
    if (sortKey === key) sortDesc = !sortDesc
    else {
      sortKey = key
      sortDesc = key !== 'name'
    }
  }

  function clickRow(e: MouseEvent, r: Row) {
    if (e.ctrlKey || e.metaKey || e.shiftKey) {
      selected = selected.includes(r.c.id) ? selected.filter((id) => id !== r.c.id) : [...selected, r.c.id]
      return
    }
    selected = [r.c.id]
    const tok = r.tokenId ? store.objects.get(r.tokenId) : undefined
    if (tok) {
      store.setSelection([tok.id])
      store.focus(tok.x, tok.y)
    }
  }

  function requestRoll() {
    const ids = targets.map((r) => r.tokenId).filter((id): id is string => !!id)
    if (ids.length) store.rollRequestFor = ids
  }

  function rest(kind: 'short' | 'long') {
    for (const r of targets) store.sheetRest(r.c.id, kind)
  }

  function slots(c: Character): { level: string; max: number; used: number }[] {
    const sc = c.sheet?.spellcasting
    if (!sc) return []
    const out = Object.entries(sc.slots)
      .filter(([, s]) => s.max > 0)
      .map(([level, s]) => ({ level, max: s.max, used: s.used }))
    if (sc.pact && sc.pact.max > 0) out.push({ level: `P${sc.pact.level}`, max: sc.pact.max, used: sc.pact.used })
    return out
  }

  function xpLabel(c: Character): string {
    if (store.option<string>('advancement') === 'milestone') {
      // XP means nothing here: the levels the GM granted and not taken yet.
      const ready = c.sheet?.levels_granted ?? 0
      return ready ? t('gm.levelsReady', { n: ready }) : t('gm.milestone')
    }
    const next = c.derived?.xp_next
    return next == null ? t('gm.xp', { xp: c.sheet?.xp ?? 0 }) : t('gm.xpNext', { xp: c.sheet?.xp ?? 0, next })
  }
</script>

<div class="gm">
  <div class="views" role="tablist">
    <button class:active={view === 'party'} onclick={() => (view = 'party')}>{t('gm.party')}</button>
    <button class:active={view === 'encounter'} onclick={() => (view = 'encounter')}>{t('gm.encounter')}</button>
    {#if !store.settings.onboarding?.hidden}
      <button class:active={view === 'checklist'} onclick={() => (view = 'checklist')}>{t('gm.checklist')}</button>
    {/if}
  </div>

  {#if view === 'party'}
    {#if rows.length === 0}
      <p class="empty muted">{t('gm.noPcs')}</p>
    {:else}
      <div class="head">
        <button class="name" onclick={() => sortBy('name')}>{t('common.name')}</button>
        <button onclick={() => sortBy('hp')} title={t('gm.hpTitle')}>{t('gm.hp')}</button>
        <button onclick={() => sortBy('ac')} title={t('gm.acTitle')}>{t('gm.ac')}</button>
        <button onclick={() => sortBy('pp')} title={t('gm.ppTitle')}>{t('gm.pp')}</button>
        <button onclick={() => sortBy('ins')} title={t('gm.insTitle')}>{t('gm.ins')}</button>
        <button onclick={() => sortBy('inv')} title={t('gm.invTitle')}>{t('gm.inv')}</button>
        <button onclick={() => sortBy('speed')} title={t('gm.speedTitle')}>{t('gm.speed')}</button>
      </div>
      <ul class="rows" data-testid="party-rows">
        {#each rows as r (r.c.id)}
          <li
            class:selected={selected.includes(r.c.id)}
            onclick={(e) => clickRow(e, r)}
            ondblclick={() => (store.openCharacterId = r.c.id)}
            onkeydown={(e) => e.key === 'Enter' && (store.openCharacterId = r.c.id)}
            role="row"
            tabindex="0"
            data-character={r.c.id}
          >
            <div class="line">
              <span class="who">
                <i class="dot" class:off={!r.online} style:background={r.color}></i>
                {#if r.c.avatar}<img src={r.c.avatar} alt="" />{/if}
                <span class="cname">{r.c.name}</span>
                <span class="lvl muted">{r.c.sheet?.level}</span>
                {#if r.c.sheet?.heroic_inspiration}<span class="insp" title={t('gm.inspiration')}>★</span>{/if}
              </span>
              <span class="hp" title={r.hp.temp ? t('gm.hpTempLine', { cur: r.hp.current, max: r.hp.max, temp: r.hp.temp }) : t('gm.hpLine', { cur: r.hp.current, max: r.hp.max })}>
                <b class:low={r.hp.current <= r.hp.max / 2}>{r.hp.current}</b>{#if r.hp.temp}<em>+{r.hp.temp}</em>{/if}
              </span>
              <span class="num" data-field="ac">{r.ac}</span>
              <span class="num">{r.pp}</span>
              <span class="num">{r.ins}</span>
              <span class="num">{r.inv}</span>
              <span class="num">{feetLabel(r.speed, store.measurement === 'metric')}</span>
            </div>
            <div class="bar">
              <span class="fill" style:width="{Math.min(100, (100 * r.hp.current) / Math.max(1, r.hp.max))}%"></span>
              {#if r.hp.temp}<span class="temp" style:width="{Math.min(100, (100 * r.hp.temp) / Math.max(1, r.hp.max))}%"></span>{/if}
            </div>
            <div class="sub">
              <span class="conds" class:none={!r.tokenId} title={r.tokenId ? '' : t('gm.noToken')}>
                {#if r.concentrating}<span class="conc" title={t('gm.concentrating', { name: r.concentrating })}>◉</span>{/if}
                {#each r.statuses as s (s)}<span title={statusLabel(s)}>{STATUS_ICON.get(s) ?? '•'}</span>{/each}
                {#each r.effects as e (e.id)}<span class="effect" title={e.duration}>{e.name}</span>{/each}
              </span>
              <span class="slots">
                {#each slots(r.c) as s (s.level)}
                  <span class="slot" title={t('gm.slots', { level: s.level, left: s.max - s.used, max: s.max })}>
                    <small>{s.level}</small>{#each Array(s.max) as _, i (i)}<i class:used={i >= s.max - s.used}></i>{/each}
                  </span>
                {/each}
                {#if r.c.derived?.spell_dc}<small class="muted" title={t('gm.spellDc')}>{t('card.dc', { dc: r.c.derived.spell_dc })}</small>{/if}
              </span>
              <small class="xp muted">{xpLabel(r.c)}</small>
            </div>
          </li>
        {/each}
      </ul>
      <footer>
        <span class="muted">{selected.length ? t('gm.selected', { n: selected.length }) : t('gm.allPcs')}</span>
        <button class="btn small primary" onclick={requestRoll} disabled={!targets.some((r) => r.tokenId)}
          title={t('gm.requestTitle')}>🎲 {t('gm.request')}</button>
        <button class="btn small" onclick={() => (store.awardFor = { characterIds: targets.map((r) => r.c.id), xp: 0 })}
          title={t('gm.awardTitle')}>🏆 {t('gm.award')}</button>
        <button class="btn small" onclick={() => store.send({ type: 'game.pause', paused: !store.paused })}
          title={t('gm.pauseTitle')}>{store.paused ? `▶ ${t('show.resume')}` : `⏸ ${t('gm.pause')}`}</button>
        <button class="btn small" onclick={() => rest('short')} title={t('gm.shortRestTitle')}>{t('gm.shortRest')}</button>
        <button class="btn small" onclick={() => rest('long')} title={t('gm.longRestTitle')}>{t('gm.longRest')}</button>
      </footer>
    {/if}
  {:else if view === 'checklist' && !store.settings.onboarding?.hidden}
    <GmChecklist onEncounter={() => (view = 'encounter')} />
  {:else}
    <EncounterBuilder />
  {/if}
</div>

<style>
  .gm {
    display: flex;
    flex-direction: column;
    height: 100%;
    min-height: 0;
  }
  .views {
    display: flex;
    gap: 4px;
    padding: 8px;
  }
  .views button {
    flex: 1;
    padding: 6px;
    border-radius: 8px;
    background: var(--surface-2);
    color: var(--text-muted);
    border: 1px solid transparent;
  }
  .views button.active {
    background: var(--surface-3);
    color: var(--text);
    border-color: var(--accent);
  }
  .empty {
    padding: 16px;
    font-size: 0.85rem;
  }
  .muted {
    color: var(--text-muted);
  }
  .head,
  .line {
    display: grid;
    grid-template-columns: 1fr 52px repeat(5, 30px);
    align-items: center;
    gap: 2px;
  }
  .head {
    padding: 0 12px 4px;
  }
  .head button {
    background: none;
    border: none;
    color: var(--text-muted);
    font-size: 0.7rem;
    text-align: center;
    padding: 2px 0;
    cursor: pointer;
  }
  .head .name {
    text-align: left;
  }
  .rows {
    list-style: none;
    margin: 0;
    padding: 0 6px;
    overflow-y: auto;
    flex: 1;
  }
  li {
    padding: 6px;
    border-radius: 8px;
    cursor: pointer;
    border: 1px solid transparent;
  }
  li:hover {
    background: var(--surface-2);
  }
  li.selected {
    background: var(--surface-2);
    border-color: var(--accent-2);
  }
  .who {
    display: flex;
    align-items: center;
    gap: 6px;
    min-width: 0;
  }
  .who img {
    width: 22px;
    height: 22px;
    border-radius: 50%;
    object-fit: cover;
  }
  .cname {
    font-weight: 600;
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
  }
  .lvl {
    font-size: 0.7rem;
  }
  .insp {
    color: var(--highlight);
  }
  .dot {
    width: 8px;
    height: 8px;
    border-radius: 50%;
    flex-shrink: 0;
  }
  .dot.off {
    opacity: 0.35;
  }
  .hp,
  .num {
    text-align: center;
    font-variant-numeric: tabular-nums;
    font-size: 0.85rem;
  }
  .hp b.low {
    color: var(--danger);
  }
  .hp em {
    font-style: normal;
    color: var(--accent-3);
    font-size: 0.7rem;
  }
  .bar {
    position: relative;
    height: 3px;
    margin: 4px 0;
    border-radius: 2px;
    background: var(--surface-4);
    overflow: hidden;
  }
  .bar .fill {
    position: absolute;
    inset: 0 auto 0 0;
    background: var(--success);
  }
  .bar .temp {
    position: absolute;
    inset: 0 0 0 auto;
    background: var(--accent-3);
  }
  .sub {
    display: flex;
    align-items: center;
    gap: 6px;
    font-size: 0.75rem;
    flex-wrap: wrap;
  }
  .conds {
    display: flex;
    gap: 3px;
    flex-wrap: wrap;
  }
  .conds.none {
    opacity: 0.4;
  }
  .conc {
    color: var(--accent-3);
  }
  .effect {
    padding: 0 4px;
    border-radius: 4px;
    background: var(--surface-3);
  }
  .slots {
    display: flex;
    gap: 6px;
    align-items: center;
  }
  .slot {
    display: inline-flex;
    gap: 2px;
    align-items: center;
  }
  .slot small {
    color: var(--text-muted);
    margin-right: 1px;
  }
  .slot i {
    width: 6px;
    height: 6px;
    border-radius: 50%;
    background: var(--accent);
  }
  .slot i.used {
    background: var(--surface-4);
  }
  .xp {
    margin-left: auto;
  }
  footer {
    display: flex;
    flex-wrap: wrap;
    gap: 6px;
    align-items: center;
    padding: 8px;
    border-top: 1px solid var(--border);
  }
  footer span {
    margin-right: auto;
    font-size: 0.75rem;
  }
</style>
