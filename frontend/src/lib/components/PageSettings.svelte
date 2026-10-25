<script lang="ts">
  import { t } from '../i18n/index.svelte'
  import type { Page } from '../net/protocol'
  import { store } from '../state/game.svelte'

  const page = $derived(store.page)
  // Slider position while dragging; saved (and broadcast) only on release.
  let opacityDrag = $state<number | null>(null)
  // Units offered for the page scale, from the game measurement system.
  const units = $derived(store.measurement === 'metric' ? ['m', 'km'] : ['ft', 'mi'])

  function patch(values: Partial<Page>) {
    if (page) store.send({ type: 'page.update', id: page.id, patch: values })
  }

  function num(e: Event & { currentTarget: HTMLInputElement }, min: number, max: number): number | null {
    const v = Number(e.currentTarget.value)
    return Number.isFinite(v) && v >= min && v <= max ? v : null
  }
</script>

{#if page}
  <form class="settings" onsubmit={(e) => e.preventDefault()}>
    <label class="field">
      <span>{t('common.name')}</span>
      <input value={page.name} maxlength="120" onchange={(e) => e.currentTarget.value.trim() && patch({ name: e.currentTarget.value.trim() })} />
    </label>

    <div class="grid2">
      <label class="field">
        <span>{t('page.width')}</span>
        <input type="number" min="1" max="500" value={page.width} onchange={(e) => { const v = num(e, 1, 500); if (v) patch({ width: Math.round(v) }) }} />
      </label>
      <label class="field">
        <span>{t('page.height')}</span>
        <input type="number" min="1" max="500" value={page.height} onchange={(e) => { const v = num(e, 1, 500); if (v) patch({ height: Math.round(v) }) }} />
      </label>
    </div>

    <label class="field">
      <span>{t('page.background')}</span>
      <input type="color" value={page.background_color} onchange={(e) => patch({ background_color: e.currentTarget.value })} />
    </label>

    <h4>{t('page.grid')}</h4>
    <label class="field">
      <span>{t('page.type')}</span>
      <select value={page.grid_type} onchange={(e) => patch({ grid_type: e.currentTarget.value as Page['grid_type'] })}>
        <option value="square">{t('page.square')}</option>
        <option value="hex_h">{t('page.hexRows')}</option>
        <option value="hex_v">{t('page.hexCols')}</option>
        <option value="none">{t('common.none')}</option>
      </select>
    </label>
    <div class="grid2">
      <label class="field">
        <span>{t('page.cell')}</span>
        <input type="number" min="10" max="500" value={page.grid_size} onchange={(e) => { const v = num(e, 10, 500); if (v) patch({ grid_size: Math.round(v) }) }} />
      </label>
      <label class="field">
        <span>{t('settings.color')}</span>
        <input type="color" value={page.grid_color.slice(0, 7)} onchange={(e) => patch({ grid_color: e.currentTarget.value })} />
      </label>
    </div>
    <label class="field">
      <span>{t('page.opacity', { pct: Math.round((opacityDrag ?? page.grid_opacity) * 100) })}</span>
      <input
        type="range"
        min="0"
        max="1"
        step="0.05"
        value={page.grid_opacity}
        oninput={(e) => (opacityDrag = Number(e.currentTarget.value))}
        onchange={(e) => {
          opacityDrag = null
          patch({ grid_opacity: Number(e.currentTarget.value) })
        }}
      />
    </label>
    <label class="check">
      <input type="checkbox" checked={page.snap} onchange={(e) => patch({ snap: e.currentTarget.checked })} />
      {t('page.snap')}
    </label>

    <h4>{t('page.measurement')}</h4>
    <div class="grid2">
      <label class="field">
        <span>{t('page.oneCell')}</span>
        <input type="number" min="0.1" step="any" value={page.scale_number} onchange={(e) => { const v = num(e, 0.1, 10000); if (v) patch({ scale_number: v }) }} />
      </label>
      <label class="field">
        <span>{t('page.unit')}</span>
        <select value={page.scale_unit} onchange={(e) => patch({ scale_unit: e.currentTarget.value })}>
          {#each units.includes(page.scale_unit) ? units : [...units, page.scale_unit] as u (u)}
            <option value={u}>{u}</option>
          {/each}
        </select>
      </label>
    </div>
    <label class="field">
      <span>{t('page.diagonals')}</span>
      <select value={page.diagonal_rule} onchange={(e) => patch({ diagonal_rule: e.currentTarget.value as Page['diagonal_rule'] })}>
        <option value="5e">{t('page.diag5e')}</option>
        <option value="pf">{t('page.diagPf')}</option>
        <option value="euclid">{t('page.diagEuclid')}</option>
        <option value="manhattan">{t('page.diagManhattan')}</option>
      </select>
    </label>
  </form>
{/if}

<style>
  input[type='color'] {
    height: 34px;
    padding: 2px;
  }
</style>
