<script lang="ts">
  // One field of the rules editor's form, drawn from its JSON schema; objects and lists draw
  // their fields with this same component. Values are read and written by path through the
  // editor, which owns the data.
  import { t } from '../i18n/index.svelte'
  import type { JsonSchema } from '../net/protocol'
  import { defaultOf, isInline, labelOf, objectDefault, shapeOf, unwrap } from '../util/schema'
  import SchemaField from './SchemaField.svelte'

  type Path = (string | number)[]

  let {
    node,
    root,
    path,
    label,
    read,
    write,
    errors,
    depth = 0,
  }: {
    node: JsonSchema
    root: JsonSchema
    path: Path
    label: string
    read: (path: Path) => unknown
    write: (path: Path, value: unknown) => void
    errors: Record<string, string>
    depth?: number
  } = $props()

  const u = $derived(unwrap(node, root))
  const shape = $derived(shapeOf(u.node, root))
  const value = $derived(read(path))
  const key = $derived(path.join('.'))
  const error = $derived(errors[key])
  const id = $derived(`f-${key || 'root'}`)
  const help = $derived(u.node.description ?? '')

  const show = (v: unknown, labels: string[], i: number) => (v === null ? t('ed.none') : (labels[i] ?? String(v)))

  function number(raw: string, integer: boolean): number | null {
    if (raw.trim() === '') return u.nullable ? null : 0
    const n = Number(raw)
    return Number.isFinite(n) ? (integer ? Math.round(n) : n) : 0
  }

  function addTo(list: unknown[], items: JsonSchema) {
    write(path, [...list, defaultOf(items, root)])
  }

  function removeAt(list: unknown[], i: number) {
    write(path, list.filter((_, j) => j !== i))
  }

  function toggle(list: unknown[], v: unknown, on: boolean) {
    write(path, on ? [...list, v] : list.filter((x) => x !== v))
  }

  function words(raw: string, numeric: boolean): unknown[] {
    const parts = raw.split(',').map((s) => s.trim()).filter(Boolean)
    return numeric ? parts.map(Number).filter(Number.isFinite) : parts
  }

  function renameKey(map: Record<string, unknown>, from: string, to: string) {
    if (!to || to === from || to in map) return
    write(path, Object.fromEntries(Object.entries(map).map(([k, v]) => [k === from ? to : k, v])))
  }

  function addKey(map: Record<string, unknown>, keys: (string | number)[] | null, valueSchema: JsonSchema) {
    const free = keys ? keys.map(String).find((k) => !(k in map)) : ['new', ...Array.from({ length: 50 }, (_, i) => `new${i + 2}`)].find((k) => !(k in map))
    if (free === undefined) return
    write(path, { ...map, [free]: defaultOf(valueSchema, root) })
  }

  function removeKey(map: Record<string, unknown>, k: string) {
    write(path, Object.fromEntries(Object.entries(map).filter(([x]) => x !== k)))
  }

  let jsonError = $state(false)
  function setJson(raw: string) {
    try {
      write(path, raw.trim() ? JSON.parse(raw) : null)
      jsonError = false
    } catch {
      jsonError = true
    }
  }
</script>

{#snippet tip()}
  {#if help}<span class="tip" title={help} aria-hidden="true">ⓘ</span>{/if}
{/snippet}

{#if u.nullable && (value === null || value === undefined) && !(shape.kind === 'enum' || shape.kind === 'number' || shape.kind === 'text')}
  <div class="field inline">
    <span class="label">{label}{@render tip()}</span>
    <button class="btn small" onclick={() => write(path, shape.kind === 'object' ? objectDefault(shape.schema, root) : defaultOf({ ...u.node, default: undefined }, root))}>
      {t('ed.add', { name: label })}</button>
  </div>
{:else if shape.kind === 'enum'}
  <label class="field inline" for={id}>
    <span class="label">{label}{@render tip()}</span>
    <select {id} aria-label={label} value={String(shape.values.indexOf(value as never))}
      onchange={(e) => {
        const i = Number(e.currentTarget.value)
        write(path, i < 0 ? null : shape.values[i])
      }}>
      {#if u.nullable && !shape.values.includes(null)}<option value="-1">{t('ed.none')}</option>{/if}
      {#each shape.values as v, i (i)}<option value={String(i)}>{show(v, shape.labels, i)}</option>{/each}
    </select>
  </label>
{:else if shape.kind === 'bool'}
  <label class="field inline check" for={id}>
    <input {id} aria-label={label} type="checkbox" checked={Boolean(value)} onchange={(e) => write(path, e.currentTarget.checked)} />
    <span class="label">{label}{@render tip()}</span>
  </label>
{:else if shape.kind === 'number'}
  <label class="field inline" for={id}>
    <span class="label">{label}{@render tip()}</span>
    <input {id} aria-label={label} type="number" class="num" min={shape.min} max={shape.max} step={shape.integer ? 1 : 'any'} value={value ?? ''}
      onchange={(e) => write(path, number(e.currentTarget.value, shape.integer))} />
  </label>
{:else if shape.kind === 'text'}
  <label class="field" class:inline={!shape.long} for={id}>
    <span class="label">{label}{@render tip()}</span>
    {#if shape.long}
      <textarea {id} aria-label={label} rows="3" maxlength={shape.max} value={(value as string) ?? ''}
        onchange={(e) => write(path, e.currentTarget.value === '' && u.nullable ? null : e.currentTarget.value)}></textarea>
    {:else}
      <input {id} aria-label={label} maxlength={shape.max} value={(value as string) ?? ''}
        onchange={(e) => write(path, e.currentTarget.value === '' && u.nullable ? null : e.currentTarget.value)} />
    {/if}
  </label>
{:else if shape.kind === 'list'}
  {@const list = (Array.isArray(value) ? value : []) as unknown[]}
  {@const items = shapeOf(unwrap(shape.items, root).node, root)}
  {#if items.kind === 'enum'}
    <div class="field">
      <span class="label">{label}{@render tip()}</span>
      <div class="chips">
        {#each items.values as v, i (i)}
          <label class="chip" class:on={list.includes(v)}>
            <input type="checkbox" checked={list.includes(v)} onchange={(e) => toggle(list, v, e.currentTarget.checked)} />{show(v, items.labels, i)}
          </label>
        {/each}
      </div>
    </div>
  {:else if items.kind === 'text' || items.kind === 'number'}
    <label class="field inline" for={id}>
      <span class="label">{label}{@render tip()}</span>
      <input {id} aria-label={label} value={list.join(', ')} placeholder="a, b, c" onchange={(e) => write(path, words(e.currentTarget.value, items.kind === 'number'))} />
    </label>
  {:else}
    <fieldset class="block" class:nested={depth > 0}>
      <legend>{label} <small class="muted">({list.length})</small>{@render tip()}</legend>
      {#each list as _, i (i)}
        <div class="item">
          <div class="item-head">
            <small class="muted">#{i + 1}</small>
            <button class="mini" title={t('ed.remove')} aria-label={`${t('ed.remove')} ${label} ${i + 1}`} onclick={() => removeAt(list, i)}>✕</button>
          </div>
          <SchemaField node={shape.items} {root} path={[...path, i]} label={`${label} ${i + 1}`} {read} {write} {errors} depth={depth + 1} />
        </div>
      {/each}
      <button class="btn small" onclick={() => addTo(list, shape.items)}>{t('ed.addItem')}</button>
    </fieldset>
  {/if}
  {#if error}<p class="error">{error}</p>{/if}
{:else if shape.kind === 'map'}
  {@const map = (value && typeof value === 'object' ? value : {}) as Record<string, unknown>}
  {@const inline = isInline(shape.value, root)}
  <fieldset class="block" class:nested={depth > 0}>
    <legend>{label}{@render tip()}</legend>
    {#each Object.keys(map) as k (k)}
      <div class="map-row" class:stack={!inline}>
        {#if shape.keys}
          <select aria-label={t('ed.key')} value={k} onchange={(e) => renameKey(map, k, e.currentTarget.value)}>
            {#each shape.keys as opt, i (opt)}<option value={String(opt)} disabled={String(opt) !== k && String(opt) in map}>{shape.keyLabels[i] ?? opt}</option>{/each}
          </select>
        {:else}
          <input class="key" aria-label={t('ed.key')} value={k} onchange={(e) => renameKey(map, k, e.currentTarget.value.trim())} />
        {/if}
        <div class="map-value">
          <SchemaField node={shape.value} {root} path={[...path, k]} label={inline ? t('ed.value') : k} {read} {write} {errors} depth={depth + 1} />
        </div>
        <button class="mini" title={t('ed.remove')} aria-label={`${t('ed.remove')} ${k}`} onclick={() => removeKey(map, k)}>✕</button>
      </div>
    {/each}
    <button class="btn small" onclick={() => addKey(map, shape.keys, shape.value)}>{t('ed.addItem')}</button>
  </fieldset>
{:else if shape.kind === 'object'}
  {@const props = Object.entries(shape.schema.properties ?? {})}
  {#if depth === 0}
    <div class="object">
      {#each props as [name, field] (name)}
        <SchemaField node={field} {root} path={[...path, name]} label={labelOf(name, field)} {read} {write} {errors} depth={depth + 1} />
      {/each}
    </div>
  {:else}
    <fieldset class="block" class:nested={depth > 1}>
      <legend>{label}{@render tip()}
        {#if u.nullable}<button class="mini" title={t('ed.unset')} aria-label={`${t('ed.unset')} ${label}`} onclick={() => write(path, null)}>✕</button>{/if}
      </legend>
      <div class="object">
        {#each props as [name, field] (name)}
          <SchemaField node={field} {root} path={[...path, name]} label={labelOf(name, field)} {read} {write} {errors} depth={depth + 1} />
        {/each}
      </div>
    </fieldset>
  {/if}
{:else}
  <label class="field" for={id}>
    <span class="label">{label}{@render tip()}</span>
    <textarea {id} aria-label={label} rows="3" class="json" value={value === undefined ? '' : JSON.stringify(value, null, 1)} onchange={(e) => setJson(e.currentTarget.value)}></textarea>
    {#if jsonError}<p class="error">{t('ed.badJson')}</p>{/if}
  </label>
{/if}
{#if error && shape.kind !== 'list'}<p class="error">{error}</p>{/if}

<style>
  .field {
    display: flex;
    flex-direction: column;
    gap: 3px;
    font-size: 0.82rem;
  }
  .field.inline {
    flex-direction: row;
    align-items: center;
    gap: 8px;
  }
  .field.inline .label {
    min-width: 120px;
  }
  .field input:not([type='checkbox']),
  .field select,
  .field textarea {
    flex: 1;
    min-width: 0;
  }
  .num {
    max-width: 90px;
  }
  .check {
    gap: 6px;
  }
  .check .label {
    min-width: 0;
  }
  .label {
    color: var(--text-muted);
  }
  .object {
    display: flex;
    flex-direction: column;
    gap: 6px;
  }
  .block {
    display: flex;
    flex-direction: column;
    gap: 6px;
    margin: 0;
    padding: 6px 8px 8px;
    border: 1px solid var(--border);
    border-radius: 8px;
    min-width: 0;
  }
  .block.nested {
    background: var(--surface-2);
  }
  legend {
    padding: 0 4px;
    font-size: 0.8rem;
    font-weight: 700;
    color: var(--text);
  }
  .item {
    display: flex;
    flex-direction: column;
    gap: 4px;
    padding-bottom: 6px;
    border-bottom: 1px dashed var(--border);
  }
  .item-head {
    display: flex;
    justify-content: space-between;
    align-items: center;
  }
  .chips {
    display: flex;
    flex-wrap: wrap;
    gap: 4px;
  }
  .chip {
    display: inline-flex;
    align-items: center;
    padding: 1px 7px;
    border: 1px solid var(--border);
    border-radius: 999px;
    font-size: 0.75rem;
    cursor: pointer;
  }
  .chip input {
    display: none;
  }
  .chip.on {
    background: var(--gradient-accent);
    color: var(--accent-contrast);
    border-color: transparent;
  }
  .map-row {
    display: flex;
    align-items: center;
    gap: 6px;
  }
  .map-row.stack {
    align-items: flex-start;
  }
  .map-row .key,
  .map-row select {
    width: 90px;
    flex: none;
  }
  .map-value {
    flex: 1;
    min-width: 0;
  }
  .map-value :global(.field.inline .label) {
    display: none;
  }
  .tip {
    margin-left: 4px;
    color: var(--accent-3);
    font-size: 0.72rem;
    cursor: help;
  }
  .mini {
    border: none;
    background: none;
    color: var(--text-muted);
    cursor: pointer;
  }
  .json {
    font-family: monospace;
    font-size: 0.75rem;
  }
  .error {
    margin: 0;
    color: var(--danger);
    font-size: 0.75rem;
  }
</style>
