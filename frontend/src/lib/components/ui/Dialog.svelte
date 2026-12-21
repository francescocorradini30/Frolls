<script lang="ts">
  import { t } from '../../i18n/index.svelte'
  // The one modal dialog: backdrop, focus on open, Tab kept inside, Escape for the top one,
  // focus given back on close. Stacked dialogs layer on --z-dialog.
  import type { Snippet } from 'svelte'
  import { onMount } from 'svelte'
  import { ui } from '../../state/ui.svelte'

  let {
    title,
    size = 'md',
    width,
    onClose,
    onkey,
    onBlankDblClick,
    closeOnBackdrop = true,
    hideTitle = false,
    children,
    actions,
    header,
    floating = false,
    storeKey,
  }: {
    title: string
    size?: 'sm' | 'md' | 'lg' | 'xl'
    /** A width in px instead of the size presets. */
    width?: number
    onClose: () => void
    /** The dialog's own keys, before Escape and Tab are handled. */
    onkey?: (e: KeyboardEvent) => void
    /** A double click on an empty spot of the window (not on a control or on text). */
    onBlankDblClick?: () => void
    closeOnBackdrop?: boolean
    hideTitle?: boolean
    children: Snippet
    actions?: Snippet
    header?: Snippet
    /** A window that stays over the map without blocking it: dragged by its title bar,
     * resized from its corner; with `storeKey`, place and size are remembered. */
    floating?: boolean
    storeKey?: string
  } = $props()

  type Place = { x: number; y: number; w: number; h: number }
  // svelte-ignore state_referenced_locally
  let place = $state<Place | null>(floating ? readPlace() : null)
  function readPlace(): Place | null {
    if (!storeKey) return null
    try {
      const p = JSON.parse(localStorage.getItem(storeKey) ?? 'null') as Place | null
      return p && [p.x, p.y, p.w, p.h].every(Number.isFinite) ? fit(p) : null
    } catch {
      return null
    }
  }
  /** Kept inside the window: at least the title bar stays reachable. */
  function fit(p: Place): Place {
    const w = Math.max(360, Math.min(p.w, window.innerWidth))
    const h = Math.max(240, Math.min(p.h, window.innerHeight))
    return { w, h, x: Math.max(0, Math.min(p.x, window.innerWidth - 120)), y: Math.max(0, Math.min(p.y, window.innerHeight - 48)) }
  }
  let saveTimer: ReturnType<typeof setTimeout> | undefined
  function savePlace() {
    if (!storeKey || !place) return
    clearTimeout(saveTimer)
    const p = place
    saveTimer = setTimeout(() => {
      try {
        localStorage.setItem(storeKey, JSON.stringify(p))
      } catch {
        /* private window: not remembered */
      }
    }, 200)
  }

  let drag: { dx: number; dy: number } | null = null
  function onHeaderDown(e: PointerEvent) {
    if (!floating || !place || e.button !== 0) return
    if ((e.target as HTMLElement).closest('input, textarea, select, button, a, label')) return
    drag = { dx: e.clientX - place.x, dy: e.clientY - place.y }
    ;(e.currentTarget as HTMLElement).setPointerCapture(e.pointerId)
    e.preventDefault()
  }
  function onHeaderMove(e: PointerEvent) {
    if (!drag || !place) return
    place = fit({ ...place, x: e.clientX - drag.dx, y: e.clientY - drag.dy })
  }
  function onHeaderUp() {
    if (!drag) return
    drag = null
    savePlace()
  }

  const id = ui.openDialog()
  let box: HTMLDivElement | undefined = $state()
  const opener = document.activeElement as HTMLElement | null

  onMount(() => {
    let watcher: ResizeObserver | undefined
    if (floating && box) {
      if (!place) {
        const r = box.getBoundingClientRect()
        place = fit({ x: r.left, y: r.top, w: r.width, h: Math.min(r.height, window.innerHeight * 0.9) })
      }
      // The corner handle resizes the box: keep the size in step (and remembered).
      watcher = new ResizeObserver(() => {
        if (!box || !place || drag) return
        const w = Math.round(box.offsetWidth)
        const h = Math.round(box.offsetHeight)
        if (Math.abs(w - place.w) > 1 || Math.abs(h - place.h) > 1) {
          place = { ...place, w, h }
          savePlace()
        }
      })
      watcher.observe(box)
    }
    const first = box?.querySelector<HTMLElement>('[autofocus], input, textarea, select') ?? focusables()[0] ?? box
    first?.focus()
    return () => {
      watcher?.disconnect()
      ui.closeDialog(id)
      if (opener && document.contains(opener)) opener.focus()
    }
  })

  function focusables(): HTMLElement[] {
    if (!box) return []
    return [...box.querySelectorAll<HTMLElement>('button, [href], input, select, textarea, [tabindex]:not([tabindex="-1"])')].filter(
      (el) => !el.hasAttribute('disabled') && el.offsetParent !== null,
    )
  }

  /** True when the pointer is on nothing the user could mean: no control, no text under it. */
  function isBlank(e: MouseEvent): boolean {
    const el = e.target as HTMLElement
    if (el.closest('input, textarea, select, button, a, label, img, [contenteditable], [role=button], [tabindex]:not([tabindex="-1"])')) return false
    const range = document.createRange()
    for (const node of el.childNodes) {
      if (node.nodeType !== Node.TEXT_NODE || !node.textContent?.trim()) continue
      range.selectNodeContents(node)
      for (const r of range.getClientRects()) {
        if (e.clientX >= r.left && e.clientX <= r.right && e.clientY >= r.top && e.clientY <= r.bottom) return false
      }
    }
    return true
  }

  // The second press of a double click on a blank spot would select nearby text.
  function onMouseDown(e: MouseEvent) {
    if (onBlankDblClick && e.detail > 1 && isBlank(e)) e.preventDefault()
  }

  function onDblClick(e: MouseEvent) {
    if (onBlankDblClick && isBlank(e)) onBlankDblClick()
  }

  function onKey(e: KeyboardEvent) {
    onkey?.(e)
    if (e.defaultPrevented) return
    if (e.key === 'Escape') {
      if (!ui.isTop(id)) return
      e.stopPropagation()
      e.preventDefault()
      onClose()
      return
    }
    if (e.key === 'Tab') {
      const els = focusables()
      if (!els.length) return
      const i = els.indexOf(document.activeElement as HTMLElement)
      if (e.shiftKey && i <= 0) {
        e.preventDefault()
        els.at(-1)?.focus()
      } else if (!e.shiftKey && i === els.length - 1) {
        e.preventDefault()
        els[0].focus()
      }
    }
  }
</script>

<div class="backdrop" class:floating role="presentation" style:z-index="calc(var(--z-dialog) + {ui.depth(id) * 10})"
  onclick={(e) => !floating && closeOnBackdrop && e.target === e.currentTarget && onClose()}>
  <div bind:this={box} class="dialog panel {size}" class:floating role="dialog" aria-modal={floating ? 'false' : 'true'} aria-label={title} tabindex="-1" onkeydown={onKey}
    onmousedown={onMouseDown} ondblclick={onDblClick}
    style:width={place ? `${place.w}px` : width ? `${width}px` : undefined}
    style:height={place ? `${place.h}px` : undefined}
    style:left={place ? `${place.x}px` : undefined}
    style:top={place ? `${place.y}px` : undefined}>
    {#if !hideTitle || header}
      <!-- svelte-ignore a11y_no_static_element_interactions -->
      <header class:grab={floating} onpointerdown={onHeaderDown} onpointermove={onHeaderMove} onpointerup={onHeaderUp} onpointercancel={onHeaderUp}>
        {#if header}{@render header()}{:else}<h3>{title}</h3>{/if}
        <button class="close" aria-label={t('common.close')} onclick={onClose}>✕</button>
      </header>
    {/if}
    <div class="body">{@render children()}</div>
    {#if actions}<footer>{@render actions()}</footer>{/if}
  </div>
</div>

<style>
  .backdrop {
    position: fixed;
    inset: 0;
    background: var(--backdrop);
    display: grid;
    place-items: center;
  }
  .dialog {
    max-width: 94vw;
    max-height: 90vh;
    display: flex;
    flex-direction: column;
    background: var(--gradient-surface);
    border-radius: var(--radius);
    box-shadow: var(--shadow);
    outline: none;
  }
  .backdrop.floating {
    background: none;
    pointer-events: none;
  }
  .dialog.floating {
    pointer-events: auto;
    position: fixed;
    max-width: none;
    max-height: none;
    min-width: 360px;
    min-height: 240px;
    resize: both;
    overflow: hidden;
  }
  .dialog.floating .body {
    flex: 1;
    min-height: 0;
  }
  header.grab {
    cursor: grab;
    padding-bottom: 6px;
    touch-action: none;
  }
  header.grab:active {
    cursor: grabbing;
  }
  .sm {
    width: 380px;
  }
  .md {
    width: 460px;
  }
  .lg {
    width: 680px;
  }
  .xl {
    width: 980px;
  }
  header {
    display: flex;
    align-items: center;
    gap: 8px;
    padding: 14px 16px 0;
  }
  header :global(> :first-child) {
    flex: 1;
    min-width: 0;
  }
  h3 {
    margin: 0;
    font-size: 1rem;
  }
  .close {
    background: none;
    border: none;
    color: var(--text-muted);
    font-size: 1rem;
    cursor: pointer;
  }
  .body {
    padding: 12px 16px;
    overflow-y: auto;
    display: flex;
    flex-direction: column;
    gap: 10px;
  }
  footer {
    display: flex;
    justify-content: flex-end;
    gap: 6px;
    padding: 0 16px 14px;
  }
</style>
