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
  } = $props()

  const id = ui.openDialog()
  let box: HTMLDivElement | undefined = $state()
  const opener = document.activeElement as HTMLElement | null

  onMount(() => {
    const first = box?.querySelector<HTMLElement>('[autofocus], input, textarea, select') ?? focusables()[0] ?? box
    first?.focus()
    return () => {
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

<div class="backdrop" role="presentation" style:z-index="calc(var(--z-dialog) + {ui.depth(id) * 10})"
  onclick={(e) => closeOnBackdrop && e.target === e.currentTarget && onClose()}>
  <div bind:this={box} class="dialog panel {size}" role="dialog" aria-modal="true" aria-label={title} tabindex="-1" onkeydown={onKey}
    onmousedown={onMouseDown} ondblclick={onDblClick}
    style:width={width ? `${width}px` : undefined}>
    {#if !hideTitle || header}
      <header>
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
