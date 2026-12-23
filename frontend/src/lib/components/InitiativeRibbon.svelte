<script lang="ts">
  import { t } from '../i18n/index.svelte'
  // Turn order at a glance, top centre of the map, only in combat: who acts now (glow),
  // who is next, how hurt monsters look, dying characters' death saves, legendary pips.
  // Shows "Your turn" when one of my creatures starts acting.
  import type { MapObject, TurnEntry } from '../net/protocol'
  import { store } from '../state/game.svelte'

  let { onOpenTracker }: { onOpenTracker: () => void } = $props()

  const order = $derived(store.game?.turn_order ?? [])
  const round = $derived(store.game?.settings.round ?? 0)
  const active = $derived(new Set(store.activeEntries.map((e) => e.id)))
  const next = $derived(order.find((e) => !active.has(e.id))?.id ?? null)

  function obj(e: TurnEntry): MapObject | undefined {
    void store.objectsVersion
    return e.object_id ? store.objects.get(e.object_id) : undefined
  }

  function initials(name: string): string {
    return name.split(/\s+/).filter(Boolean).slice(0, 2).map((w) => w[0]?.toUpperCase()).join('')
  }

  /** 0..1 health fraction a viewer may see, or null. */
  function health(o: MapObject | undefined): number | null {
    const bar = o?.props.bar1
    if (!bar || bar.max == null || !bar.max) return null
    return Math.max(0, Math.min(1, (bar.value ?? 0) / bar.max))
  }

  function defeated(o: MapObject | undefined): boolean {
    if (!o) return false
    if ((o.props.statuses ?? []).includes('dead')) return true
    const h = health(o)
    return h === 0 && !o.props.controlled_by?.length && !store.character(o.props.represents)?.player_id
  }

  function dying(o: MapObject | undefined): { s: number; f: number } | null {
    const c = o ? store.character(o.props.represents) : undefined
    if (!c?.sheet || c.sheet.kind !== 'pc' || c.sheet.hp.current > 0) return null
    return { s: c.sheet.death_saves.successes, f: c.sheet.death_saves.failures }
  }

  function legendary(o: MapObject | undefined): [number, number] | null {
    const sheet = o ? store.character(o.props.represents)?.sheet : null
    if (!o || !sheet?.legendary_uses) return null
    const npc = (o.props.npc ?? {}) as { legendary_used?: number; lair?: boolean }
    const max = sheet.legendary_uses + (npc.lair ? 1 : 0)
    return [Math.max(0, max - (npc.legendary_used ?? 0)), max]
  }

  function focus(e: TurnEntry) {
    const o = obj(e)
    if (!o) return
    store.focus(o.x, o.y)
    if (store.controls(o)) store.setSelection([o.id])
  }

  /** One of my creatures acts now, or acts next (the "up next" chip). */
  const mine = (id: string | null) => {
    const e = id ? order.find((x) => x.id === id) : undefined
    const o = e ? obj(e) : undefined
    return !!o && !store.isGm && store.controls(o)
  }
  const myTurnNow = $derived(round > 0 && [...active].some((id) => mine(id)))
  const upNext = $derived(round > 0 && !myTurnNow && mine(next))

  // The browser tab says it too, for players looking at another window.
  $effect(() => {
    document.title = myTurnNow ? `● ${t('turn.yours')} – Frolls` : 'Frolls'
  })

  /** A soft two-note chime (Web Audio), if the player turned it on. */
  function chime() {
    try {
      const ctx = new AudioContext()
      for (const [i, f] of [660, 880].entries()) {
        const osc = ctx.createOscillator()
        const gain = ctx.createGain()
        osc.frequency.value = f
        gain.gain.setValueAtTime(0.0001, ctx.currentTime + i * 0.15)
        gain.gain.exponentialRampToValueAtTime(0.15, ctx.currentTime + i * 0.15 + 0.02)
        gain.gain.exponentialRampToValueAtTime(0.0001, ctx.currentTime + i * 0.15 + 0.4)
        osc.connect(gain).connect(ctx.destination)
        osc.start(ctx.currentTime + i * 0.15)
        osc.stop(ctx.currentTime + i * 0.15 + 0.45)
      }
      setTimeout(() => ctx.close(), 1000)
    } catch {
      /* no audio: the banner and the tab title are enough */
    }
  }

  // "Your turn": when one of my creatures becomes active.
  let banner = $state(false)
  let lastKey = ''
  $effect(() => {
    const mine = store.activeEntries.filter((e) => {
      const o = obj(e)
      return !!o && !store.isGm && store.controls(o)
    })
    const key = `${round}:${store.activeEntries.map((e) => e.id).join(',')}`
    if (key === lastKey) return
    lastKey = key
    if (!mine.length) return
    banner = true
    setTimeout(() => (banner = false), 1600)
    if (store.settings.turn_chime) chime()
    const o = obj(mine[0])
    if (o && store.settings.turn_autoselect) {
      store.setSelection([o.id])
      store.reveal(o.x, o.y)
    }
  })
</script>

{#if order.length && round > 0}
  <div class="ribbon panel" aria-label={t('top.turnOrder')}>
    <span class="round">{t('turn.round', { n: round })}</span>
    {#if upNext}<span class="upnext" data-testid="up-next">{t('turn.upNext')}</span>{/if}
    <div class="chips">
      {#each order as e (e.id)}
        {@const o = obj(e)}
        {@const h = health(o)}
        {@const d = dying(o)}
        {@const l = legendary(o)}
        <button
          class="chip"
          class:now={active.has(e.id)}
          class:next={e.id === next}
          class:down={defeated(o)}
          title={e.id === next ? t('turn.chipNext', { name: e.name, value: e.value }) : `${e.name} · ${e.value}`}
          onclick={() => focus(e)}
        >
          <span class="avatar" style:--h={h ?? 1} class:ring={h !== null}>
            {#if o?.props.image}<img src={o.props.image} alt="" />{:else}{initials(e.name)}{/if}
          </span>
          <span class="name">{e.name}</span>
          {#if d}<span class="pips death">{'●'.repeat(d.s)}{'○'.repeat(3 - d.s)} {'✖'.repeat(d.f)}</span>{/if}
          {#if l}<span class="pips">{'◆'.repeat(l[0])}{'◇'.repeat(l[1] - l[0])}</span>{/if}
        </button>
      {/each}
    </div>
    <button class="icon-btn" title={t('turn.tracker')} aria-label={t('turn.tracker')} onclick={onOpenTracker}>⋯</button>
    {#if store.isGm}
      <button class="icon-btn" title={t('turn.back')} aria-label={t('turn.backShort')} onclick={() => store.send({ type: 'turn.back' })}>◀</button>
    {/if}
    {#if store.isGm || store.activeEntries.some((e) => { const o = obj(e); return !!o && store.controls(o) })}
      <button class="btn small primary" title={store.isGm ? t('turn.next') : t('turn.endMine')} onclick={() => store.send({ type: 'turn.next' })}>
        {store.isGm ? t('turn.nextShort') : t('turn.end')} ▶
      </button>
    {/if}
  </div>
{/if}

{#if banner}
  <div class="banner" aria-live="assertive"><span class="text-gradient">{t('turn.yours')}</span></div>
{/if}

<style>
  .upnext {
    padding: 2px 8px;
    border-radius: 999px;
    background: var(--surface-3);
    border: 1px solid var(--success);
    color: var(--success);
    font-size: 0.75rem;
    white-space: nowrap;
  }
  .ribbon {
    position: absolute;
    top: 10px;
    left: 50%;
    transform: translateX(-50%);
    z-index: 24;
    display: flex;
    align-items: center;
    gap: 8px;
    padding: 6px 10px;
    max-width: calc(100% - 160px);
  }
  .round {
    font-size: 0.72rem;
    font-weight: 800;
    letter-spacing: 0.06em;
    color: var(--text-muted);
    white-space: nowrap;
  }
  .chips {
    display: flex;
    gap: 6px;
    overflow-x: auto;
    scrollbar-width: thin;
  }
  .chip {
    flex: none;
    display: flex;
    flex-direction: column;
    align-items: center;
    gap: 2px;
    width: 56px;
    border: none;
    background: none;
    padding: 2px 0;
    cursor: pointer;
    color: var(--text);
  }
  .avatar {
    width: 36px;
    height: 36px;
    border-radius: 50%;
    display: grid;
    place-items: center;
    overflow: hidden;
    font-size: 0.7rem;
    font-weight: 800;
    background: var(--surface-3);
    border: 2px solid var(--border);
    transition:
      transform 0.15s,
      box-shadow 0.15s;
  }
  .avatar.ring {
    border-color: transparent;
    background:
      linear-gradient(var(--surface-3), var(--surface-3)) padding-box,
      conic-gradient(var(--success) calc(var(--h) * 360deg), var(--surface-4) 0) border-box;
  }
  .avatar img {
    width: 100%;
    height: 100%;
    object-fit: cover;
  }
  .chip.now .avatar {
    transform: scale(1.18);
    box-shadow: 0 0 0 2px var(--connecting), 0 0 16px color-mix(in srgb, var(--connecting) 60%, transparent);
  }
  .chip.next .name::after {
    content: ' ·';
    color: var(--accent-3);
  }
  .chip.down {
    opacity: 0.4;
  }
  .chip.down .name {
    text-decoration: line-through;
  }
  .name {
    max-width: 100%;
    font-size: 0.62rem;
    white-space: nowrap;
    overflow: hidden;
    text-overflow: ellipsis;
  }
  .pips {
    font-size: 0.55rem;
    color: var(--highlight);
    line-height: 1;
  }
  .pips.death {
    color: var(--danger);
  }
  .banner {
    position: absolute;
    top: 28%;
    left: 50%;
    transform: translateX(-50%);
    z-index: 40;
    pointer-events: none;
    font-size: 2.6rem;
    font-weight: 900;
    letter-spacing: 0.02em;
    animation: banner 1.6s ease-out forwards;
    filter: drop-shadow(0 0 18px color-mix(in srgb, var(--accent) 50%, transparent));
  }
  @keyframes banner {
    0% {
      opacity: 0;
      transform: translate(-50%, 12px) scale(0.92);
    }
    20%,
    70% {
      opacity: 1;
      transform: translate(-50%, 0) scale(1);
    }
    100% {
      opacity: 0;
      transform: translate(-50%, -30px) scale(0.96);
    }
  }
</style>
