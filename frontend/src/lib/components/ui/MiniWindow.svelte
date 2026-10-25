<script lang="ts">
  import { t } from '../../i18n/index.svelte'
  // A minimized window: a small chip that can be dragged anywhere and reopens on double click.
  // Its position is remembered per kind of window (`storeKey`).
  import type { Snippet } from 'svelte'
  import { untrack } from 'svelte'

  let {
    label,
    storeKey,
    onRestore,
    onClose,
    children,
  }: {
    /** The accessible name: what reopens. */
    label: string
    storeKey: string
    onRestore: () => void
    onClose?: () => void
    children: Snippet
  } = $props()

  const MARGIN = 8
  let box: HTMLDivElement | undefined = $state()
  let pos = $state(readPos())
  let drag: { dx: number; dy: number; x0: number; y0: number; moved: boolean } | null = null

  function readPos(): { x: number; y: number } {
    try {
      const p = JSON.parse(localStorage.getItem(storeKey) ?? '')
      if (typeof p?.x === 'number' && typeof p?.y === 'number') return p
    } catch {
      /* nothing saved, or no storage */
    }
    return { x: 16, y: 72 }
  }

  function savePos() {
    try {
      localStorage.setItem(storeKey, JSON.stringify(pos))
    } catch {
      /* private window: the position is just not remembered */
    }
  }

  /** Keep the whole chip inside the window. */
  function clamp(x: number, y: number) {
    const w = box?.offsetWidth ?? 160
    const h = box?.offsetHeight ?? 40
    return {
      x: Math.round(Math.min(Math.max(MARGIN, x), window.innerWidth - w - MARGIN)),
      y: Math.round(Math.min(Math.max(MARGIN, y), window.innerHeight - h - MARGIN)),
    }
  }

  // Once mounted (the size is known) and on every window resize, pull the chip back inside.
  $effect(() => {
    if (!box) return
    const fit = () => (pos = clamp(pos.x, pos.y))
    untrack(fit)
    window.addEventListener('resize', fit)
    return () => window.removeEventListener('resize', fit)
  })

  function onDown(e: PointerEvent) {
    if (e.button !== 0 || (e.target as HTMLElement).closest('button')) return
    drag = { dx: e.clientX - pos.x, dy: e.clientY - pos.y, x0: e.clientX, y0: e.clientY, moved: false }
    box?.setPointerCapture(e.pointerId)
    e.preventDefault()
  }

  function onMove(e: PointerEvent) {
    if (!drag) return
    if (!drag.moved && Math.hypot(e.clientX - drag.x0, e.clientY - drag.y0) < 3) return
    drag.moved = true
    pos = clamp(e.clientX - drag.dx, e.clientY - drag.dy)
  }

  function onUp() {
    if (drag?.moved) savePos()
    drag = null
  }

  function onKey(e: KeyboardEvent) {
    if (e.key === 'Enter' || e.key === ' ') {
      e.preventDefault()
      onRestore()
    }
  }
</script>

<div bind:this={box} class="mini panel" role="button" tabindex="0" aria-label={label} title={t('mini.hint')}
  style:left="{pos.x}px" style:top="{pos.y}px"
  onpointerdown={onDown} onpointermove={onMove} onpointerup={onUp} onpointercancel={onUp}
  ondblclick={(e) => !(e.target as HTMLElement).closest('button') && onRestore()} onkeydown={onKey}>
  {@render children()}
  {#if onClose}
    <button class="close" aria-label={t('common.close')} title={t('common.close')} onclick={onClose}>✕</button>
  {/if}
</div>

<style>
  .mini {
    position: fixed;
    z-index: var(--z-flyout);
    display: flex;
    align-items: center;
    gap: 8px;
    max-width: 280px;
    padding: 6px 8px 6px 6px;
    background: var(--gradient-surface);
    border-radius: 999px;
    box-shadow: var(--shadow);
    cursor: grab;
    user-select: none;
    touch-action: none;
  }
  .mini:active {
    cursor: grabbing;
  }
  .mini:focus-visible {
    outline: 2px solid var(--accent);
  }
  .close {
    border: none;
    background: none;
    color: var(--text-muted);
    cursor: pointer;
    font-size: 0.8rem;
  }
</style>
