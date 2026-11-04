<script lang="ts">
  import { t } from '../i18n/index.svelte'
  import type { Layer } from '../net/protocol'
  import { store, type Tool } from '../state/game.svelte'

  let {
    zoom,
    onZoom,
    onFit,
    onAddToken,
    onUploadImage,
  }: {
    zoom: number
    onZoom: (factor: number) => void
    onFit: () => void
    onAddToken: () => void
    onUploadImage: () => void
  } = $props()

  const TOOLS = $derived<{ id: Tool; icon: string; label: string }[]>([
    { id: 'select', icon: '➤', label: t('tools.select') },
    { id: 'ruler', icon: '📏', label: t('tools.ruler') },
  ])
  const DRAW = $derived<{ id: Tool; icon: string; label: string }[]>([
    { id: 'draw-free', icon: '✎', label: t('tools.free') },
    { id: 'draw-line', icon: '╱', label: t('tools.line') },
    { id: 'draw-rect', icon: '▭', label: t('tools.rect') },
    { id: 'draw-ellipse', icon: '◯', label: t('tools.ellipse') },
    { id: 'draw-polygon', icon: '⬠', label: t('tools.polygon') },
    { id: 'text', icon: 'T', label: t('tools.text') },
    { id: 'eraser', icon: '⌫', label: t('tools.eraser') },
  ])
  const LAYERS = $derived<{ id: Layer; icon: string; label: string }[]>([
    { id: 'map', icon: '🗺', label: t('tools.layerMap') },
    { id: 'objects', icon: '♟', label: t('tools.layerObjects') },
    { id: 'gm', icon: '👁', label: t('tools.layerGm') },
  ])

  const AREAS = $derived<{ id: Tool; icon: string; label: string }[]>([
    { id: 'template-circle', icon: '◎', label: t('tools.areaCircle') },
    { id: 'template-cone', icon: '◥', label: t('tools.areaCone') },
    { id: 'template-line', icon: '━', label: t('tools.areaLine') },
    { id: 'template-square', icon: '▣', label: t('tools.areaSquare') },
  ])

  const FOG = $derived<{ id: Tool; icon: string; label: string }[]>([
    { id: 'fog-reveal', icon: '▭', label: t('tools.fogReveal') },
    { id: 'fog-hide', icon: '▬', label: t('tools.fogHide') },
    { id: 'fog-reveal-poly', icon: '⬠', label: t('tools.fogRevealPoly') },
    { id: 'fog-hide-poly', icon: '⬟', label: t('tools.fogHidePoly') },
  ])

  let open = $state<'draw' | 'area' | 'fog' | null>(null)
  const areaActive = $derived(AREAS.find((a) => a.id === store.tool))
  const fogActive = $derived(FOG.some((f) => f.id === store.tool))
  const fogOn = $derived(!!store.page?.fog?.enabled)

  const drawActive = $derived(DRAW.find((d) => d.id === store.tool))
</script>

<svelte:window onclick={() => (open = null)} />

<aside class="toolbar" aria-label={t('tools.aria')}>
  {#each TOOLS as tool (tool.id)}
    <button
      class="tool"
      class:active={store.tool === tool.id}
      title={tool.label}
      onclick={() => (store.tool = tool.id)}>{tool.icon}</button
    >
  {/each}

  <div class="group">
    <button
      class="tool"
      class:active={!!drawActive}
      title={t('tools.drawing')}
      onclick={(e) => {
        e.stopPropagation()
        open = open === 'draw' ? null : 'draw'
      }}>{drawActive?.icon ?? '✎'}</button
    >
    {#if open === 'draw'}
      <div class="flyout panel">
        {#each DRAW as d (d.id)}
          <button class="tool" class:active={store.tool === d.id} title={d.label} onclick={() => (store.tool = d.id)}
            >{d.icon}</button
          >
        {/each}
        <div class="style" role="presentation" onclick={(e) => e.stopPropagation()}>
          <label title={t('tools.strokeColor')}><input type="color" bind:value={store.drawStyle.stroke} /></label>
          <label title={t('tools.strokeWidth')}>
            <input type="range" min="1" max="24" bind:value={store.drawStyle.strokeWidth} />
          </label>
          <label class="fill" title={t('tools.fill')}>
            <input
              type="checkbox"
              checked={store.drawStyle.fill !== null}
              onchange={(e) => (store.drawStyle.fill = e.currentTarget.checked ? store.drawStyle.stroke : null)}
            />
            {t('tools.fillLabel')}
          </label>
          <label title={t('tools.textSize')}>
            <input type="number" min="8" max="200" bind:value={store.drawStyle.fontSize} />
          </label>
        </div>
      </div>
    {/if}
  </div>

  <div class="group">
    <button
      class="tool"
      class:active={!!areaActive}
      title={t('tools.area')}
      aria-label={t('tools.area')}
      onclick={(e) => {
        e.stopPropagation()
        open = open === 'area' ? null : 'area'
      }}>{areaActive?.icon ?? '◎'}</button
    >
    {#if open === 'area'}
      <div class="flyout panel">
        {#each AREAS as a (a.id)}
          <button class="tool" class:active={store.tool === a.id} title={a.label} aria-label={a.label} onclick={() => (store.tool = a.id)}
            >{a.icon}</button
          >
        {/each}
      </div>
    {/if}
  </div>

  <hr />
  <button
    class="tool"
    disabled={!store.undoLabel}
    title={store.undoLabel ? t('tools.undoStep', { step: store.undoLabel }) : t('tools.nothingUndo')}
    aria-label={t('tools.undo')}
    onclick={() => store.undo()}>↶</button
  >
  <button
    class="tool"
    disabled={!store.redoLabel}
    title={store.redoLabel ? t('tools.redoStep', { step: store.redoLabel }) : t('tools.nothingRedo')}
    aria-label={t('tools.redo')}
    onclick={() => store.redo()}>↷</button
  >

  {#if store.isGm}
    <hr />
    {#each LAYERS as l (l.id)}
      <button class="tool layer" class:active={store.layer === l.id} title={l.label} onclick={() => (store.layer = l.id)}
        >{l.icon}</button
      >
    {/each}
    <div class="group">
      <button
        class="tool"
        class:active={fogActive}
        class:fog-on={fogOn}
        title={t('tools.fog')}
        aria-label={t('tools.fog')}
        onclick={(e) => {
          e.stopPropagation()
          open = open === 'fog' ? null : 'fog'
        }}>🌫</button
      >
      {#if open === 'fog'}
        <div class="flyout panel" role="presentation" onclick={(e) => e.stopPropagation()}>
          {#each FOG as f (f.id)}
            <button class="tool" class:active={store.tool === f.id} title={f.label} aria-label={f.label}
              onclick={() => (store.tool = f.id)}>{f.icon}</button>
          {/each}
          <div class="style">
            <label class="fill"><input type="checkbox" checked={fogOn} onchange={(e) => store.setFog(e.currentTarget.checked)} /> {t('tools.fogOn')}</label>
            <button class="btn small" onclick={() => store.resetFog('reveal')}>{t('tools.revealAll')}</button>
            <button class="btn small" onclick={() => store.resetFog('hide')}>{t('tools.hideAll')}</button>
          </div>
        </div>
      {/if}
    </div>
    <hr />
    <button
      class="tool"
      class:active={store.tool === 'pin'}
      title={t('tools.pin')}
      aria-label={t('tools.pinAria')}
      onclick={() => (store.tool = 'pin')}>📍</button
    >
    <button class="tool" title={t('tools.newToken')} onclick={onAddToken}>⊕</button>
    <button class="tool" title={t('tools.upload')} onclick={onUploadImage}>🖼</button>
  {/if}

  <div class="spacer"></div>
  <button class="tool" title={t('tools.zoomIn')} onclick={() => onZoom(1.25)}>＋</button>
  <button class="zoom" title={t('tools.fit')} onclick={onFit}>{Math.round(zoom * 100)}%</button>
  <button class="tool" title={t('tools.zoomOut')} onclick={() => onZoom(0.8)}>－</button>
</aside>

<style>
  .toolbar {
    display: flex;
    flex-direction: column;
    align-items: center;
    gap: 4px;
    width: var(--toolbar-w);
    padding: 8px 0;
    background: var(--surface);
    border-right: 1px solid var(--border);
    overflow-y: auto;
    overflow-x: visible;
  }
  .tool {
    width: 38px;
    height: 38px;
    flex-shrink: 0;
    border-radius: 8px;
    border: 1px solid transparent;
    background: transparent;
    cursor: pointer;
    font-size: 17px;
    color: var(--text);
  }
  .tool:hover:not(:disabled) {
    background: var(--surface-3);
  }
  .tool:disabled {
    opacity: 0.35;
    cursor: default;
  }
  .tool.active {
    background: color-mix(in srgb, var(--accent) 22%, transparent);
    border-color: var(--accent);
  }
  .fog-on {
    box-shadow: inset 0 0 0 1px var(--accent-2);
  }
  .layer.active {
    background: color-mix(in srgb, var(--gm) 22%, transparent);
    border-color: var(--gm);
  }
  .group {
    position: relative;
  }
  .flyout {
    position: fixed;
    margin-left: 46px;
    margin-top: -40px;
    z-index: 60;
    display: flex;
    flex-wrap: wrap;
    gap: 4px;
    padding: 6px;
    width: 220px;
  }
  .style {
    display: flex;
    flex-wrap: wrap;
    gap: 6px;
    align-items: center;
    width: 100%;
    padding-top: 6px;
    border-top: 1px solid var(--border);
  }
  .style input[type='color'] {
    width: 30px;
    height: 26px;
    padding: 0;
    border: none;
  }
  .style input[type='range'] {
    width: 90px;
  }
  .style input[type='number'] {
    width: 60px;
  }
  .fill {
    display: flex;
    align-items: center;
    gap: 4px;
    font-size: 0.8rem;
  }
  hr {
    width: 60%;
    border: none;
    border-top: 1px solid var(--border);
    margin: 4px 0;
  }
  .spacer {
    flex: 1;
  }
  .zoom {
    border: none;
    background: none;
    color: var(--text-muted);
    font-size: 0.75rem;
    cursor: pointer;
    padding: 2px;
  }
</style>
