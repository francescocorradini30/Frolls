<script lang="ts">
  // GM: the rules editor. SRD spells, features, effects and items edited for this game (the
  // game's version replaces the SRD one), copied, or made from scratch, with every field the
  // rules read. The form comes from the server's schemas; the server checks as you type.
  import { onMount } from 'svelte'
  import { t } from '../i18n/index.svelte'
  import type { DefEntry, DefKind, DefRow, JsonSchema, PreviewLine } from '../net/protocol'
  import { store } from '../state/game.svelte'
  import { ui } from '../state/ui.svelte'
  import { objectDefault } from '../util/schema'
  import SchemaField from './SchemaField.svelte'
  import Dialog from './ui/Dialog.svelte'

  type Path = (string | number)[]

  let { kind: startKind, entryKey, onClose }: { kind: DefKind; entryKey: string | null; onClose: () => void } = $props()

  const KINDS: { kind: DefKind; label: () => string }[] = [
    { kind: 'spell', label: () => t('ed.spells') },
    { kind: 'feature', label: () => t('ed.features') },
    { kind: 'effect', label: () => t('ed.effects') },
    { kind: 'item', label: () => t('ed.items') },
    { kind: 'condition', label: () => t('ed.conditions') },
    { kind: 'subclass', label: () => t('ed.subclasses') },
    { kind: 'species', label: () => t('ed.species') },
    { kind: 'background', label: () => t('ed.backgrounds') },
    { kind: 'feat', label: () => t('ed.feats') },
  ]

  /** New-only kinds (no SRD list): subclasses and origins. */
  const ORIGINS: DefKind[] = ['subclass', 'species', 'background', 'feat']

  // svelte-ignore state_referenced_locally
  let kind = $state<DefKind>(startKind)
  let query = $state('')
  let rows = $state<DefRow[]>([])
  let total = $state(0)
  let schemas = $state<Record<DefKind, JsonSchema> | null>(null)
  let current = $state<DefEntry | null>(null)
  let data = $state<Record<string, unknown>>({})
  let dirty = $state(false)
  let errors = $state<Record<string, string>>({})
  let errorCount = $state(0)
  let checked = $state(false)
  let jsonMode = $state(false)
  let jsonText = $state('')
  let jsonBad = $state(false)
  let updateSheets = $state(true)
  let visible = $state(false)
  let busy = $state(false)
  // What the definition does, in sentences; stale while the data has errors.
  let preview = $state<PreviewLine[]>([])
  let previewStale = $state(false)
  let searchEl: HTMLInputElement | undefined = $state()

  const schema = $derived(schemas && current ? schemas[current.kind] : null)

  onMount(() => {
    void store.request({ type: 'defs.schemas' }, 'defs.schemas').then((m) => (schemas = m.schemas))
    if (entryKey) void open(startKind, entryKey)
  })

  let listTimer: ReturnType<typeof setTimeout> | undefined
  $effect(() => {
    const args = [kind, query] as const
    clearTimeout(listTimer)
    listTimer = setTimeout(() => void list(args[0], args[1]), 150)
  })

  async function list(k: DefKind, q: string) {
    const m = await store.request({ type: 'defs.list', kind: k, query: q, limit: 200 }, 'defs.list')
    if (k === kind && q === query) {
      rows = m.items
      total = m.total
    }
  }

  async function leave(): Promise<boolean> {
    return !dirty || (await ui.confirm(t('ed.unsaved')))
  }

  async function open(k: DefKind, key: string) {
    if (!(await leave())) return
    try {
      const m = await store.request({ type: 'defs.get', kind: k, key }, 'defs.entry')
      show({ kind: m.kind, key: m.key, name: m.name, data: m.data, srd: m.srd, edited: m.edited, homebrew: m.homebrew, visible: m.visible, preview: m.preview })
    } catch (e) {
      store.toast((e as Error).message, 'error')
    }
  }

  function show(entry: DefEntry) {
    current = entry
    data = JSON.parse(JSON.stringify(entry.data))
    visible = entry.visible
    preview = entry.preview
    previewStale = false
    dirty = false
    errors = {}
    errorCount = 0
    checked = false
    jsonMode = false
  }

  async function makeNew() {
    if (!schemas || !(await leave())) return
    const fresh = objectDefault(schemas[kind], schemas[kind])
    fresh.name = t('ed.newName')
    show({ kind, key: '', name: t('ed.newName'), data: fresh, srd: null, edited: false, homebrew: true, visible: false, preview: [] })
    dirty = true
    scheduleCheck()
  }

  function read(path: Path): unknown {
    let v: unknown = data
    for (const p of path) v = v == null ? undefined : (v as Record<string | number, unknown>)[p]
    return v
  }

  function write(path: Path, value: unknown) {
    if (!path.length) {
      data = value as Record<string, unknown>
    } else {
      let parent: Record<string | number, unknown> = data
      for (const p of path.slice(0, -1)) {
        if (parent[p] == null || typeof parent[p] !== 'object') parent[p] = {}
        parent = parent[p] as Record<string | number, unknown>
      }
      parent[path[path.length - 1]] = value
    }
    dirty = true
    scheduleCheck()
  }

  let checkTimer: ReturnType<typeof setTimeout> | undefined
  function scheduleCheck() {
    clearTimeout(checkTimer)
    checkTimer = setTimeout(() => void check(), 350)
  }

  async function check() {
    if (!current) return
    const m = await store.request({ type: 'defs.check', kind: current.kind, key: current.key, data: $state.snapshot(data) as Record<string, unknown> }, 'defs.checked')
    const out: Record<string, string> = {}
    for (const e of m.errors) out[e.loc.join('.')] ??= e.msg
    errors = out
    errorCount = m.errors.length
    checked = true
    if (m.errors.length) previewStale = true
    else {
      preview = m.preview
      previewStale = false
    }
  }

  function toJson() {
    jsonText = JSON.stringify($state.snapshot(data), null, 2)
    jsonBad = false
    jsonMode = true
  }

  function fromJson(raw: string) {
    jsonText = raw
    try {
      data = JSON.parse(raw)
      jsonBad = false
      dirty = true
      scheduleCheck()
    } catch {
      jsonBad = true
    }
  }

  async function save(copy: boolean) {
    if (!current || busy) return
    busy = true
    try {
      const base = String(data.name || current.name || t('ed.newName'))
      const name = (copy ? t('ed.copyName', { name: base }) : base).slice(0, 80)
      const payload = { ...($state.snapshot(data) as Record<string, unknown>) }
      if (copy && 'name' in payload) payload.name = name
      const m = await store.request(
        { type: 'homebrew.save', kind: current.kind, key: copy ? null : current.key || null, name, data: payload,
          visible: copy ? false : visible, update_sheets: updateSheets },
        'homebrew.saved',
      )
      store.toast(t('ed.saved'), 'success')
      dirty = false
      await open(current.kind, m.key)
      void list(kind, query)
    } catch (e) {
      store.toast((e as Error).message, 'error')
    } finally {
      busy = false
    }
  }

  async function remove() {
    if (!current) return
    const srd = current.edited
    const text = srd ? t('ed.resetConfirm', { name: current.name }) : t('ed.deleteConfirm', { name: current.name })
    if (!(await ui.confirm(text, { ok: srd ? t('ed.reset') : t('ed.delete'), danger: true }))) return
    const { kind: k, key } = current
    await store.request({ type: 'homebrew.remove', key }, 'homebrew.removed')
    dirty = false
    if (srd) await open(k, key)
    else current = null
    void list(kind, query)
    // The button that had the focus is gone: keep the keys (Escape) in the editor.
    searchEl?.focus()
  }

  async function pickKind(k: DefKind) {
    if (k === kind) return
    if (!(await leave())) return
    dirty = false
    kind = k
    current = null
    query = ''
  }

  /** Spells list their level; the rest where they come from. */
  function sub(s: string): string {
    if (kind !== 'spell') return s
    return s === '0' ? t('s5.cantrip') : t('play.level', { n: Number(s) })
  }

  async function close() {
    if (await leave()) onClose()
  }
</script>

<Dialog title={t('ed.title')} width={1180} onClose={() => void close()} closeOnBackdrop={false}>
  <div class="editor">
    <aside class="side">
      <div class="seg" role="tablist">
        {#each KINDS as k (k.kind)}
          <button role="tab" class:on={kind === k.kind} aria-selected={kind === k.kind} onclick={() => void pickKind(k.kind)}>{k.label()}</button>
        {/each}
      </div>
      <div class="search">
        <input bind:this={searchEl} type="search" placeholder={t('ed.search')} aria-label={t('ed.search')} bind:value={query} />
        {#if kind !== 'condition'}<button class="btn small" onclick={() => void makeNew()} disabled={!schemas}>{t('ed.new')}</button>{/if}
      </div>
      {#if ORIGINS.includes(kind)}<p class="muted hint">{t('ed.originsHint')}</p>{/if}
      <ul class="rows">
        {#each rows as r (r.key)}
          <li>
            <button class="row" class:on={current?.key === r.key} onclick={() => void open(kind, r.key)}>
              <span class="name">{#if r.homebrew}<span title={t('ed.homebrewTitle')}>🏠 </span>{/if}{r.name}</span>
              {#if r.edited}<span class="badge" title={t('ed.editedTitle')}>{t('ed.edited')}</span>{/if}
              {#if r.sub}<small class="muted">{sub(r.sub)}</small>{/if}
            </button>
          </li>
        {/each}
        {#if total > rows.length}<li class="muted more">{t('ed.more', { n: total - rows.length })}</li>{/if}
      </ul>
    </aside>

    <section class="main">
      {#if !current || !schema}
        <p class="muted pick">{t('ed.pick')}</p>
      {:else}
        <header class="head">
          <h3>{String(data.name || current.name)}</h3>
          <p class="muted note">
            {current.homebrew ? t('ed.homebrewNote') : current.edited ? t('ed.editedNote') : t('ed.srdNote')}
            {#if current.key}<code>{current.key}</code>{/if}
          </p>
          <div class="status">
            {#if checked}
              {#if errorCount}<span class="bad">⚠ {t('ed.errors', { n: errorCount })}</span>{:else}<span class="good">✓ {t('ed.ok')}</span>{/if}
            {/if}
            <button class="btn small" onclick={() => (jsonMode ? (jsonMode = false) : toJson())}>{jsonMode ? t('ed.form') : t('ed.json')}</button>
          </div>
        </header>
        {#if errorCount}
          <ul class="errs">{#each Object.entries(errors) as [k, msg] (k)}<li><code>{k || '—'}</code> {msg}</li>{/each}</ul>
        {/if}
        <div class="work">
          <div class="body">
            {#if jsonMode}
              <textarea class="json" aria-label={t('ed.json')} value={jsonText} oninput={(e) => fromJson(e.currentTarget.value)}></textarea>
              {#if jsonBad}<p class="bad">{t('ed.badJson')}</p>{/if}
            {:else}
              <SchemaField node={schema} root={schema} path={[]} label="" {read} {write} {errors} />
            {/if}
          </div>
          <aside class="preview" class:stale={previewStale} aria-label={t('ed.preview')}>
            <h4>{t('ed.preview')}</h4>
            {#if previewStale}<p class="muted small">{t('ed.previewStale')}</p>{/if}
            <ul>
              {#each preview as line, i (i)}<li style:padding-left={`${line.d * 14}px`} class:sub={line.d > 0}>{line.t}</li>{/each}
            </ul>
          </aside>
        </div>
        <footer class="foot">
          {#if current.homebrew && current.kind !== 'feature'}
            <label class="check"><input type="checkbox" bind:checked={visible} onchange={() => (dirty = true)} /> {t('ed.visible')}</label>
          {/if}
          {#if current.kind === 'spell' || current.kind === 'feature' || ORIGINS.includes(current.kind)}
            <label class="check"><input type="checkbox" bind:checked={updateSheets} /> {t('ed.updateSheets')}</label>
          {/if}
          <span class="grow"></span>
          {#if current.edited}
            <button class="btn small danger" onclick={() => void remove()}>{t('ed.reset')}</button>
          {:else if current.homebrew && current.key}
            <button class="btn small danger" onclick={() => void remove()}>{t('ed.delete')}</button>
          {/if}
          {#if current.key && current.kind !== 'condition'}<button class="btn small" disabled={busy || errorCount > 0} onclick={() => void save(true)}>{t('ed.saveCopy')}</button>{/if}
          <button class="btn small primary" disabled={busy || errorCount > 0 || jsonBad} onclick={() => void save(false)}>{t('ed.save')}</button>
        </footer>
      {/if}
    </section>
  </div>
</Dialog>

<style>
  .editor {
    display: grid;
    grid-template-columns: 260px 1fr;
    gap: 12px;
    height: min(72vh, 760px);
  }
  .side {
    display: flex;
    flex-direction: column;
    gap: 6px;
    min-height: 0;
  }
  .seg {
    display: grid;
    grid-template-columns: repeat(3, 1fr);
    border: 1px solid var(--border);
    border-radius: 8px;
    overflow: hidden;
  }
  .seg button {
    border: none;
    background: none;
    color: var(--text-muted);
    padding: 5px;
    cursor: pointer;
  }
  .seg button.on {
    background: var(--gradient-accent);
    color: var(--accent-contrast);
    font-weight: 700;
  }
  .hint {
    margin: 0;
    font-size: 0.78rem;
    line-height: 1.35;
  }
  .search {
    display: flex;
    gap: 6px;
  }
  .search input {
    flex: 1;
    min-width: 0;
  }
  .rows {
    flex: 1;
    overflow-y: auto;
    list-style: none;
    margin: 0;
    padding: 0;
  }
  .row {
    display: flex;
    flex-wrap: wrap;
    align-items: baseline;
    gap: 4px 6px;
    width: 100%;
    padding: 4px 6px;
    border: none;
    border-radius: 6px;
    background: none;
    color: var(--text);
    text-align: left;
    cursor: pointer;
    font-size: 0.82rem;
  }
  .row:hover {
    background: var(--surface-2);
  }
  .row.on {
    background: var(--surface-2);
    outline: 1px solid var(--accent-3);
  }
  .row .name {
    flex: 1;
    font-weight: 600;
  }
  .row small {
    width: 100%;
    font-size: 0.7rem;
  }
  .more {
    padding: 6px;
    font-size: 0.75rem;
  }
  .main {
    display: flex;
    flex-direction: column;
    min-height: 0;
    min-width: 0;
  }
  .pick {
    margin: auto;
  }
  .head h3 {
    margin: 0;
  }
  .note {
    margin: 2px 0 6px;
    font-size: 0.75rem;
  }
  .note code {
    margin-left: 4px;
    font-size: 0.7rem;
  }
  .status {
    display: flex;
    align-items: center;
    gap: 8px;
    margin-bottom: 6px;
    font-size: 0.8rem;
  }
  .good {
    color: var(--success);
  }
  .bad {
    color: var(--danger);
    font-size: 0.8rem;
  }
  .work {
    flex: 1;
    display: grid;
    grid-template-columns: 1fr 290px;
    gap: 10px;
    min-height: 0;
  }
  .body {
    overflow-y: auto;
    padding-right: 6px;
    min-width: 0;
  }
  .preview {
    overflow-y: auto;
    padding: 8px 10px;
    border: 1px solid var(--border);
    border-radius: 8px;
    background: var(--surface-2);
    font-size: 0.78rem;
  }
  .preview h4 {
    margin: 0 0 6px;
    font-size: 0.8rem;
  }
  .preview ul {
    margin: 0;
    padding: 0;
    list-style: none;
    display: flex;
    flex-direction: column;
    gap: 4px;
  }
  .preview li.sub {
    color: var(--text-muted);
  }
  .preview.stale ul {
    opacity: 0.5;
  }
  .small {
    margin: 0 0 4px;
    font-size: 0.72rem;
  }
  .json {
    width: 100%;
    height: 90%;
    font-family: monospace;
    font-size: 0.75rem;
  }
  .errs {
    margin: 4px 0;
    padding-left: 16px;
    font-size: 0.75rem;
    color: var(--danger);
  }
  .foot {
    display: flex;
    align-items: center;
    flex-wrap: wrap;
    gap: 8px;
    padding-top: 8px;
    border-top: 1px solid var(--border);
  }
  .check {
    display: flex;
    align-items: center;
    gap: 5px;
    font-size: 0.8rem;
  }
  .grow {
    flex: 1;
  }
</style>
