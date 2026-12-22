<script lang="ts">
  import { t } from '../i18n/index.svelte'
  import type { Character, Handout, JournalFolder, Sheet } from '../net/protocol'
  import { store } from '../state/game.svelte'
  import { initials } from '../util/ids'

  /** Drag payloads: a character goes to a folder or onto the map, a folder into a folder. */
  const CHARACTER_TYPE = 'application/x-frolls-character'
  const FOLDER_TYPE = 'application/x-frolls-folder'
  const HANDOUT_TYPE = 'application/x-frolls-handout'
  const SEEN_KEY = 'frolls.seenHandouts'

  /** Handouts this browser has opened (unread dot for players). */
  let seen = $state<Set<string>>(loadSeen())
  function loadSeen(): Set<string> {
    try {
      return new Set(JSON.parse(localStorage.getItem(SEEN_KEY) ?? '[]'))
    } catch {
      return new Set()
    }
  }
  function openHandout(h: Handout) {
    store.openHandoutId = h.id
    if (seen.has(h.id)) return
    seen = new Set([...seen, h.id])
    try {
      localStorage.setItem(SEEN_KEY, JSON.stringify([...seen]))
    } catch {
      /* not remembered */
    }
  }

  let query = $state('')
  let collapsed = $state<Set<string>>(new Set())
  let showArchived = $state(false)
  // Inline name input: a new folder (parent id or 'root') or renaming a folder.
  let naming = $state<{ mode: 'new'; parent: string | null } | { mode: 'rename'; id: string } | null>(null)
  let nameValue = $state('')
  let dropTarget = $state<string | null>(null)

  const byName = (a: { name: string }, b: { name: string }) => a.name.localeCompare(b.name)
  const active = $derived(store.characters.filter((c) => !c.archived).sort(byName))
  const archived = $derived(store.characters.filter((c) => c.archived).sort(byName))
  const results = $derived.by(() => {
    const q = query.trim().toLowerCase()
    return q ? store.characters.filter((c) => c.name.toLowerCase().includes(q)).sort(byName) : null
  })
  const handoutResults = $derived.by(() => {
    const q = query.trim().toLowerCase()
    return q ? store.handouts.filter((h) => h.name.toLowerCase().includes(q)).sort(byName) : []
  })
  const activeHandouts = $derived(store.handouts.filter((h) => !h.archived).sort(byName))
  const archivedHandouts = $derived(store.handouts.filter((h) => h.archived).sort(byName))

  function handoutsIn(folder: string | null): Handout[] {
    const known = new Set(store.folders.map((f) => f.id))
    return activeHandouts.filter((h) => (h.folder_id && known.has(h.folder_id) ? h.folder_id : null) === folder)
  }

  function childFolders(parent: string | null): JournalFolder[] {
    return store.folders.filter((f) => f.parent_id === parent).sort(byName)
  }

  function charactersIn(folder: string | null): Character[] {
    const known = new Set(store.folders.map((f) => f.id))
    // A character whose folder is gone shows at the top level.
    return active.filter((c) => (c.folder_id && known.has(c.folder_id) ? c.folder_id : null) === folder)
  }

  function toggle(id: string) {
    const next = new Set(collapsed)
    if (next.has(id)) next.delete(id)
    else next.add(id)
    collapsed = next
  }

  function newCharacter() {
    store.openCharacterId = store.createCharacter()
  }

  /** A 5e sheet typed by hand (no wizard): a character's or a monster's, opened in Edit mode. */
  function newSheet(kind: 'pc' | 'npc') {
    const id = store.createCharacter({ name: t(kind === 'pc' ? 'wiz.new' : 'journal.newMonster'), sheet: { kind } as Sheet })
    try {
      localStorage.setItem(`frolls.sheetMode.${id}`, 'edit')
    } catch {
      /* private window: it opens in Play mode */
    }
    store.openCharacterId = id
  }

  function startNaming(state: NonNullable<typeof naming>, initial = '') {
    naming = state
    nameValue = initial
  }

  function commitName() {
    const name = nameValue.trim()
    if (name && naming?.mode === 'new') store.createFolder(name, naming.parent)
    if (name && naming?.mode === 'rename') store.updateFolder(naming.id, { name })
    naming = null
  }

  function dragCharacter(e: DragEvent, c: Character) {
    e.dataTransfer?.setData(CHARACTER_TYPE, c.id)
    e.dataTransfer!.effectAllowed = 'copyMove'
  }

  function dragFolder(e: DragEvent, f: JournalFolder) {
    e.dataTransfer?.setData(FOLDER_TYPE, f.id)
    e.dataTransfer!.effectAllowed = 'move'
  }

  function over(e: DragEvent, target: string) {
    const types = e.dataTransfer?.types ?? []
    if (!store.isGm || !(types.includes(CHARACTER_TYPE) || types.includes(FOLDER_TYPE) || types.includes(HANDOUT_TYPE))) return
    e.preventDefault()
    e.stopPropagation()
    dropTarget = target
  }

  /** Drop on a folder (or 'root'): move the character or folder there. */
  function drop(e: DragEvent, target: string) {
    e.preventDefault()
    e.stopPropagation()
    dropTarget = null
    const folder = target === 'root' ? null : target
    const characterId = e.dataTransfer?.getData(CHARACTER_TYPE)
    const folderId = e.dataTransfer?.getData(FOLDER_TYPE)
    const handoutId = e.dataTransfer?.getData(HANDOUT_TYPE)
    if (handoutId) store.updateHandout(handoutId, { folder_id: folder })
    else if (characterId) store.updateCharacter(characterId, { folder_id: folder })
    else if (folderId && folderId !== folder) store.updateFolder(folderId, { parent_id: folder })
  }
</script>

{#snippet characterRow(c: Character)}
  <li>
    <button
      class="row character"
      draggable={store.isGm}
      ondragstart={(e) => dragCharacter(e, c)}
      onclick={() => (store.openCharacterId = c.id)}
      title={store.isGm ? t('journal.openDrag') : t('journal.open')}
    >
      {#if c.avatar}
        <img class="avatar" src={c.avatar} alt="" />
      {:else}
        <span class="avatar initials">{initials(c.name)}</span>
      {/if}
      <span class="name">{c.name}</span>
      {#if store.isGm && c.player_id}
        <span class="player" style:--dot={store.players.find((p) => p.id === c.player_id)?.color}
          >{store.playerName(c.player_id)}</span
        >
      {/if}
    </button>
  </li>
{/snippet}

{#snippet handoutRow(h: Handout)}
  <li>
    <button
      class="row character"
      draggable={store.isGm}
      ondragstart={(e) => { e.dataTransfer?.setData(HANDOUT_TYPE, h.id); e.dataTransfer!.effectAllowed = 'move' }}
      onclick={() => openHandout(h)}
      title={t('journal.open')}
      data-handout={h.id}
    >
      <span class="avatar initials">📜</span>
      <span class="name">{h.name}</span>
      {#if store.isGm}
        {#if (h.shared_with ?? []).length}<span class="muted shared" title={t('journal.shared')}>👁 {(h.shared_with ?? []).includes('all') ? t('journal.sharedAll') : (h.shared_with ?? []).length}</span>{/if}
      {:else if !seen.has(h.id)}
        <span class="unread" title={t('journal.new')}></span>
      {/if}
    </button>
  </li>
{/snippet}

{#snippet nameInput()}
  <!-- svelte-ignore a11y_autofocus -->
  <input
    class="name-input"
    bind:value={nameValue}
    placeholder={t('journal.folderName')}
    maxlength="120"
    autofocus
    onkeydown={(e) => {
      if (e.key === 'Enter') commitName()
      if (e.key === 'Escape') naming = null
    }}
    onblur={commitName}
  />
{/snippet}

{#snippet folderTree(parent: string | null)}
  {#each childFolders(parent) as f (f.id)}
    <li class="folder" class:target={dropTarget === f.id}>
      <div
        class="row folder-row"
        role="treeitem"
        aria-selected="false"
        aria-expanded={!collapsed.has(f.id)}
        tabindex="-1"
        draggable="true"
        ondragstart={(e) => dragFolder(e, f)}
        ondragover={(e) => over(e, f.id)}
        ondragleave={() => dropTarget === f.id && (dropTarget = null)}
        ondrop={(e) => drop(e, f.id)}
      >
        <button class="toggle" onclick={() => toggle(f.id)} aria-label={collapsed.has(f.id) ? t('journal.expand') : t('journal.collapse')}
          >{collapsed.has(f.id) ? '▸' : '▾'}</button
        >
        {#if naming?.mode === 'rename' && naming.id === f.id}
          {@render nameInput()}
        {:else}
          <span class="name folder-name">📁 {f.name}</span>
          <span class="actions">
            <button class="mini" title={t('journal.newSubfolder')} onclick={() => startNaming({ mode: 'new', parent: f.id })}
              >＋</button
            >
            <button class="mini" title={t('common.rename')} onclick={() => startNaming({ mode: 'rename', id: f.id }, f.name)}
              >✎</button
            >
            <button class="mini" title={t('journal.deleteFolder')} onclick={() => store.deleteFolder(f.id)}
              >✕</button
            >
          </span>
        {/if}
      </div>
      {#if !collapsed.has(f.id)}
        <ul class="children">
          {#if naming?.mode === 'new' && naming.parent === f.id}<li>{@render nameInput()}</li>{/if}
          {@render folderTree(f.id)}
          {#each charactersIn(f.id) as c (c.id)}{@render characterRow(c)}{/each}
          {#each handoutsIn(f.id) as h (h.id)}{@render handoutRow(h)}{/each}
        </ul>
      {/if}
    </li>
  {/each}
{/snippet}

<div class="journal">
  <div class="top">
    <input class="search" type="search" placeholder={t('journal.search')} bind:value={query} aria-label={t('journal.search')} />
    {#if store.isGm}
      <div class="buttons">
        <button class="btn small primary" onclick={() => (store.wizardFor = '')} title={t('journal.buildTitle')}>{t('check.newCharacter')}</button>
        <button class="btn small" onclick={() => newSheet('pc')} title={t('journal.sheetTitle')} data-testid="new-sheet">{t('journal.sheet')}</button>
        <button class="btn small" onclick={() => newSheet('npc')} title={t('journal.monsterTitle')} data-testid="new-monster">{t('journal.monster')}</button>
        <button class="btn small" onclick={newCharacter} title={t('journal.blankTitle')}>{t('journal.blank')}</button>
        <button class="btn small" onclick={() => (store.openHandoutId = store.createHandout())} title={t('journal.handoutTitle')}>{t('journal.handout')}</button>
        <button class="btn small" onclick={() => startNaming({ mode: 'new', parent: null })}>{t('journal.folder')}</button>
      </div>
    {:else if store.option('player_creation')}
      <div class="buttons">
        <button class="btn small primary" onclick={() => (store.wizardFor = '')}>{t('journal.createMine')}</button>
        <button class="btn small" onclick={() => newSheet('pc')} title={t('journal.sheetTitle')} data-testid="new-sheet">{t('journal.sheet')}</button>
      </div>
    {/if}
  </div>

  {#if results}
    <ul class="tree">
      {#each results as c (c.id)}{@render characterRow(c)}{/each}
      {#each handoutResults as h (h.id)}{@render handoutRow(h)}{/each}
      {#if !results.length && !handoutResults.length}<li class="muted empty">{t('journal.noMatch')}</li>{/if}
    </ul>
  {:else if store.isGm}
    <ul
      class="tree root"
      class:target={dropTarget === 'root'}
      role="tree"
      ondragover={(e) => over(e, 'root')}
      ondragleave={(e) => e.currentTarget === e.target && (dropTarget = null)}
      ondrop={(e) => drop(e, 'root')}
    >
      {#if naming?.mode === 'new' && naming.parent === null}<li>{@render nameInput()}</li>{/if}
      {@render folderTree(null)}
      {#each charactersIn(null) as c (c.id)}{@render characterRow(c)}{/each}
      {#each handoutsIn(null) as h (h.id)}{@render handoutRow(h)}{/each}
      {#if !store.characters.length && !store.folders.length}
        <li class="muted empty">{t('journal.emptyGm')}</li>
      {/if}
    </ul>
    {#if archived.length}
      <button class="archived-toggle" onclick={() => (showArchived = !showArchived)}>
        {showArchived ? '▾' : '▸'} {t('journal.archived', { n: archived.length })}
      </button>
      {#if showArchived}
        <ul class="tree archived">{#each archived as c (c.id)}{@render characterRow(c)}{/each}</ul>
      {/if}
    {/if}
    {#if archivedHandouts.length}
      <ul class="tree archived">{#each archivedHandouts as h (h.id)}{@render handoutRow(h)}{/each}</ul>
    {/if}
  {:else}
    <ul class="tree">
      {#each store.characters as c (c.id)}{@render characterRow(c)}{:else}
        <li class="muted empty">{store.option('player_creation') ? t('journal.emptyPlayerCreate') : t('journal.emptyPlayer')}</li>
      {/each}
    </ul>
    {#if !store.characters.some((c) => c.player_id === store.me?.id) && store.claimable.length}
      <h4 class="section">{t('journal.claimable')}</h4>
      <ul class="tree" data-testid="claimable">
        {#each store.claimable as c (c.id)}
          <li class="claim">
            {#if c.avatar}<img class="avatar" src={c.avatar} alt="" />{:else}<span class="avatar initials">{initials(c.name)}</span>{/if}
            <span class="name">{c.name}</span>
            <button class="btn small primary" onclick={() => store.send({ type: 'char.claim', id: c.id })}>{t('journal.play', { name: c.name })}</button>
          </li>
        {/each}
      </ul>
    {/if}
    {#if activeHandouts.length}
      <h4 class="section">{t('journal.sharedWithYou')}</h4>
      <ul class="tree" data-testid="shared-handouts">{#each activeHandouts as h (h.id)}{@render handoutRow(h)}{/each}</ul>
    {/if}
  {/if}
</div>

<style>
  .claim {
    display: flex;
    align-items: center;
    gap: 8px;
    padding: 4px 6px;
  }
  .claim .name {
    flex: 1;
  }
  .section {
    margin: 8px 4px 0;
    font-size: 0.75rem;
    color: var(--text-muted);
    text-transform: uppercase;
    letter-spacing: 0.05em;
  }
  .shared {
    margin-left: auto;
    font-size: 0.75rem;
  }
  .unread {
    margin-left: auto;
    width: 8px;
    height: 8px;
    border-radius: 50%;
    background: var(--highlight);
  }
  .journal {
    display: flex;
    flex-direction: column;
    gap: 8px;
    padding: 8px;
  }
  .top {
    display: flex;
    flex-direction: column;
    gap: 6px;
  }
  .search {
    width: 100%;
  }
  .buttons {
    display: flex;
    gap: 6px;
  }
  .tree,
  .children {
    list-style: none;
    margin: 0;
    padding: 0;
  }
  .children {
    padding-left: 14px;
    border-left: 1px solid var(--border);
    margin-left: 9px;
  }
  .root {
    min-height: 60px;
    border-radius: 8px;
    padding-bottom: 12px;
  }
  .target {
    background: color-mix(in srgb, var(--accent) 12%, transparent);
    border-radius: 6px;
  }
  .row {
    display: flex;
    align-items: center;
    gap: 8px;
    width: 100%;
    padding: 5px 6px;
    border-radius: 6px;
    border: none;
    background: none;
    color: var(--text);
    text-align: left;
    cursor: pointer;
  }
  .row:hover {
    background: var(--surface-2);
  }
  .avatar {
    width: 26px;
    height: 26px;
    border-radius: 50%;
    object-fit: cover;
    flex-shrink: 0;
    border: 1px solid var(--border);
  }
  .initials {
    display: grid;
    place-items: center;
    font-size: 0.65rem;
    font-weight: 700;
    background: var(--surface-3);
    color: var(--text-muted);
  }
  .name {
    flex: 1;
    min-width: 0;
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
  }
  .folder-name {
    font-weight: 600;
  }
  .player {
    font-size: 0.7rem;
    color: var(--text-muted);
    display: inline-flex;
    align-items: center;
    gap: 4px;
  }
  .player::before {
    content: '';
    width: 7px;
    height: 7px;
    border-radius: 50%;
    background: var(--dot, var(--border));
  }
  .toggle,
  .mini {
    border: none;
    background: none;
    color: var(--text-muted);
    cursor: pointer;
    padding: 0 3px;
  }
  .actions {
    display: none;
    gap: 2px;
  }
  .folder-row:hover .actions,
  .folder-row:focus-within .actions {
    display: flex;
  }
  .mini:hover {
    color: var(--text);
  }
  .name-input {
    flex: 1;
    min-width: 0;
    padding: 2px 6px;
  }
  .empty {
    padding: 10px 6px;
    font-size: 0.8rem;
  }
  .archived-toggle {
    border: none;
    background: none;
    color: var(--text-muted);
    text-align: left;
    cursor: pointer;
    padding: 4px 6px;
    font-size: 0.8rem;
  }
  .archived {
    opacity: 0.7;
  }
</style>
