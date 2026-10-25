<script lang="ts">
  import { t } from '../i18n/index.svelte'
  import { untrack } from 'svelte'
  import type { Ability, Character, CharacterAttribute, CharacterPatch, Sheet } from '../net/protocol'
  import { store } from '../state/game.svelte'
  import { initials } from '../util/ids'
  import { pickFile, uploadImage } from '../util/upload'
  import Sheet5e from './Sheet5e.svelte'
  import SheetPlay from './SheetPlay.svelte'
  import StatBlock from './StatBlock.svelte'
  import Dialog from './ui/Dialog.svelte'
  import MiniWindow from './ui/MiniWindow.svelte'

  let { character, onClose }: { character: Character; onClose: () => void } = $props()

  // The form edits a snapshot taken when the window opens.
  const start = untrack(() => character)
  let name = $state(start.name)
  let avatar = $state<string | null>(start.avatar)
  let bio = $state(start.bio)
  let gmNotes = $state(start.gm_notes ?? '')
  let attributes = $state<CharacterAttribute[]>(start.attributes.map((a) => ({ ...a })))
  let abilities = $state<Ability[]>((start.abilities ?? []).map((a) => ({ ...a })))
  let playerId = $state<string | null>(start.player_id)
  let folderId = $state<string | null>(start.folder_id)
  let archived = $state(start.archived)
  let editingBio = $state(!start.bio)
  let uploading = $state(false)
  let confirmDelete = $state(false)
  let tab = $state<'sheet' | 'bio'>(start.sheet ? 'sheet' : 'bio')
  /** Double click on a blank spot: shrink to a movable chip; the form keeps its edits. */
  let minimized = $state(false)

  let levelUp = $state(false)
  let levelClass = $state(start.sheet?.build?.classes?.[0]?.key ?? '')
  let levelHp = $state<'average' | 'roll'>('average')
  $effect(() => {
    if (levelUp) void store.loadCatalog()
  })

  // Play (click to roll and act) or Edit (every field), remembered per character.
  const modeKey = `frolls.sheetMode.${start.id}`
  let editing = $state(readMode())
  function readMode(): boolean {
    try {
      return localStorage.getItem(modeKey) === 'edit'
    } catch {
      return false
    }
  }
  function toggleEdit() {
    editing = !editing
    try {
      localStorage.setItem(modeKey, editing ? 'edit' : 'play')
    } catch {
      /* private window: the mode is just not remembered */
    }
  }

  /** Add a 5e sheet with the server's defaults (it fills every field). */
  function createSheet(kind: 'pc' | 'npc') {
    store.updateCharacter(character.id, { sheet: { kind } as Sheet })
    tab = 'sheet'
    // A new sheet is empty: start in Edit mode to fill it in.
    if (!editing) toggleEdit()
  }

  const editable = $derived(store.canEditCharacter(character))
  /** Why Level up is not allowed now ('' = allowed): level 20, or the game's advancement rule. */
  const levelBlock = $derived.by(() => {
    const sh = character.sheet
    if (!sh) return t('cs.noSheet')
    if (sh.level >= 20) return t('cs.level20')
    if (store.isGm) return ''
    const rule = store.option<string>('advancement')
    const next = character.derived?.xp_next
    if (rule === 'xp' && next != null && sh.xp < next) return t('cs.needsXp', { next, xp: sh.xp })
    if (rule === 'milestone' && !(sh.levels_granted ?? 0)) return t('cs.noLevelGranted')
    return ''
  })
  const players = $derived(store.players.filter((p) => !p.is_gm))

  /** Folders as indented paths, for the folder picker. */
  const folderOptions = $derived.by(() => {
    const out: { id: string; label: string }[] = []
    const walk = (parent: string | null, depth: number) => {
      for (const f of store.folders.filter((x) => x.parent_id === parent).sort((a, b) => a.name.localeCompare(b.name))) {
        out.push({ id: f.id, label: `${'  '.repeat(depth)}${f.name}` })
        walk(f.id, depth + 1)
      }
    }
    walk(null, 0)
    return out
  })

  /** Bio split into text and [Name] links to other journal entries. */
  const bioParts = $derived.by(() => {
    const parts: { text: string; link?: string }[] = []
    let last = 0
    for (const m of bio.matchAll(/\[([^[\]\n]{1,120})\]/g)) {
      const target = store.characters.find((c) => c.name.toLowerCase() === m[1].trim().toLowerCase())
      if (!target) continue
      parts.push({ text: bio.slice(last, m.index) }, { text: m[1], link: target.id })
      last = m.index + m[0].length
    }
    parts.push({ text: bio.slice(last) })
    return parts
  })

  async function chooseAvatar() {
    const file = await pickFile()
    if (!file) return
    uploading = true
    try {
      avatar = await uploadImage(file)
    } catch (e) {
      store.toast((e as Error).message)
    } finally {
      uploading = false
    }
  }

  function save() {
    const patch: CharacterPatch = {
      name: name.trim() || 'Unnamed',
      avatar,
      bio,
      attributes: attributes.filter((a) => a.name.trim() || a.current || a.max),
      abilities: abilities
        .filter((a) => a.name.trim() || a.action.trim())
        .map((a) => ({ ...a, name: a.name.trim() || 'Ability' })),
    }
    if (store.isGm) Object.assign(patch, { gm_notes: gmNotes, player_id: playerId, folder_id: folderId, archived })
    store.updateCharacter(character.id, patch)
    onClose()
  }

  function remove() {
    if (!confirmDelete) {
      confirmDelete = true
      return
    }
    store.deleteCharacter(character.id)
    onClose()
  }

  // E toggles Play / Edit, without reaching the map's Eraser shortcut.
  function onKey(e: KeyboardEvent) {
    const field = (e.target as HTMLElement).closest('input, textarea, select')
    if (!field && (e.key === 'e' || e.key === 'E') && tab === 'sheet' && editable && !e.ctrlKey && !e.metaKey) {
      e.preventDefault()
      toggleEdit()
    }
  }
</script>

{#if minimized}
<MiniWindow label={t('mini.open', { name })} storeKey="frolls.sheetChip" onRestore={() => (minimized = false)} {onClose}>
  {#if avatar}
    <img class="avatar small" src={avatar} alt="" />
  {:else}
    <span class="avatar small initials">{initials(name)}</span>
  {/if}
  <strong class="chip-name">{name}</strong>
  {#if character.sheet?.hp}
    {@const hp = character.sheet.hp}
    <span class="chip-hp" title={t('mini.hp')}>{hp.current}/{hp.max}{#if hp.temp} +{hp.temp}{/if}</span>
  {/if}
</MiniWindow>
{:else}
<Dialog title={t('cs.title')} width={tab === 'sheet' && character.sheet ? 980 : 560} {onClose} onkey={onKey}
  onBlankDblClick={() => (minimized = true)}>
  {#snippet header()}
    <div class="identity">
      {#if avatar}
        <img class="avatar" src={avatar} alt="" />
      {:else}
        <span class="avatar initials">{initials(name)}</span>
      {/if}
      {#if editable}
        <input class="title" bind:value={name} maxlength="120" aria-label={t('common.name')} />
      {:else}
        <strong class="title">{name}</strong>
      {/if}
    </div>
    {#if tab === 'sheet' && character.sheet?.kind === 'pc' && editable && (store.isGm || store.option('player_creation'))}
      {#if character.derived?.pending}
        <button class="badge warn" title={t('cs.pendingTitle')} onclick={() => (store.wizardFor = character.id)}>⚠ {t('cs.pending', { n: character.derived.pending })}</button>
      {/if}
      {#if character.sheet.build?.classes?.length}
        <button class="btn small" class:ready={levelBlock === '' && store.option('advancement') !== 'free'}
          onclick={() => (levelUp = !levelUp)} disabled={!!levelBlock} title={levelBlock || t('cs.levelUp')}>{t('cs.levelUp')}</button>
        <button class="btn small" onclick={() => (store.wizardFor = character.id)} title={t('cs.rebuildTitle')}>{t('cs.rebuild')}</button>
      {:else}
        <button class="btn small" onclick={() => (store.wizardFor = character.id)} title={t('cs.buildTitle')}>{t('cs.build')}</button>
      {/if}
    {/if}
    {#if tab === 'sheet' && character.sheet?.kind === 'npc' && store.isGm}
      <button class="btn small" title={t('cs.homebrewTitle')}
        onclick={() => store.saveHomebrew('monster', name.trim() || character.name, $state.snapshot(character.sheet) as unknown as Record<string, unknown>)}>{t('cs.homebrew')}</button>
    {/if}
    {#if tab === 'sheet' && character.sheet && editable}
      <button class="icon-btn" class:on={editing} aria-pressed={editing} title={editing ? t('cs.playMode') : t('cs.editMode')}
        aria-label={t('cs.editAria')} onclick={toggleEdit}>✎</button>
    {/if}
    {#if tab === 'sheet' && character.sheet?.kind === 'pc' && editable && !editing}
      <span class="rests">
        <button class="btn small" title={t('cs.hitDieTitle')} onclick={() => store.sheetRest(character.id, 'hit_die')}>{t('cs.hitDie')}</button>
        <button class="btn small" onclick={() => store.sheetRest(character.id, 'short')}>{t('gm.shortRest')}</button>
        <button class="btn small" onclick={() => store.sheetRest(character.id, 'long')}>{t('gm.longRest')}</button>
      </span>
    {/if}
  {/snippet}

  {#if character.sheet}
    <nav class="tabs">
      <button class:active={tab === 'sheet'} onclick={() => (tab = 'sheet')}>{t('cs.sheet')}</button>
      <button class:active={tab === 'bio'} onclick={() => (tab = 'bio')}>{t('cs.bio')}</button>
    </nav>
  {/if}

  {#if levelUp && character.sheet?.build?.classes?.length}
    {@const hpRule = store.option<string>('hp_on_level')}
    <div class="levelup">
      <label>{t('cs.class')}
        <select bind:value={levelClass} aria-label={t('cs.classAria')}>
          {#each character.sheet.build.classes as c (c.key)}<option value={c.key}>{c.key.replace('srd-2024_', '')} {c.level} → {c.level + 1}</option>{/each}
          {#each (store.catalog?.classes ?? []).filter((c) => !character.sheet?.build.classes.some((x) => x.key === c.key)) as c (c.key)}
            <option value={c.key}>{c.name} 1 (new class)</option>
          {/each}
        </select></label>
      {#if store.isGm || hpRule === 'choice'}
        <label><input type="radio" bind:group={levelHp} value="average" /> {t('cs.avgHp')}</label>
        <label><input type="radio" bind:group={levelHp} value="roll" /> {t('cs.rollHp')}</label>
      {:else}<span class="muted">{t('cs.hpRule', { rule: hpRule === 'roll' ? t('cs.rollHp') : t('cs.avgHp') })}</span>{/if}
      <button class="btn small primary" onclick={() => {
        const hp = store.isGm || hpRule === 'choice' ? levelHp : (hpRule as 'average' | 'roll')
        store.levelUp(character.id, levelClass || character.sheet!.build.classes[0].key, hp, {})
        levelUp = false
      }}>{t('cs.levelUp')}</button>
      <span class="muted">{t('cs.afterLevel')}</span>
    </div>
  {/if}
  {#if tab === 'sheet' && character.sheet}
    <div class="body">
      {#if editing && editable}<Sheet5e {character} />{:else if character.sheet.kind === 'npc'}<StatBlock {character} tokenId={store.openTokenId} />{:else}<SheetPlay {character} />{/if}
    </div>
  {:else}
  {#if !character.sheet && editable}
    <div class="create">
      <span class="muted">5e sheet:</span>
      <button class="btn small" onclick={() => createSheet('pc')}>{t('cs.createPc')}</button>
      <button class="btn small" onclick={() => createSheet('npc')}>{t('cs.createNpc')}</button>
    </div>
  {/if}
  {#if editable}
    <div class="row">
      <button class="btn small" onclick={chooseAvatar} disabled={uploading}>
        {uploading ? t('common.uploading') : avatar ? t('cs.changeAvatar') : t('cs.uploadAvatar')}
      </button>
      {#if avatar}<button class="btn small" onclick={() => (avatar = null)}>{t('cs.removeAvatar')}</button>{/if}
    </div>
  {/if}

  {#if store.isGm}
    <div class="grid">
      <label class="field">
        <span>{t('cs.playedBy')}</span>
        <select bind:value={playerId} aria-label={t('cs.playedBy')}>
          <option value={null}>{t('cs.nobody')}</option>
          {#each players as p (p.id)}<option value={p.id}>{p.name}</option>{/each}
        </select>
      </label>
      <label class="field">
        <span>{t('art.folder')}</span>
        <select bind:value={folderId} aria-label={t('art.folder')}>
          <option value={null}>— {t('cs.topLevel')} —</option>
          {#each folderOptions as f (f.id)}<option value={f.id}>{f.label}</option>{/each}
        </select>
      </label>
    </div>
  {/if}

  <section>
    <div class="section-head">
      <span>{t('cs.bioLabel')}</span>
      {#if editable}
        <button class="link" onclick={() => (editingBio = !editingBio)}>{editingBio ? t('cs.preview') : t('common.edit')}</button>
      {/if}
    </div>
    {#if editingBio && editable}
      <textarea rows="6" bind:value={bio} maxlength="20000" aria-label={t('cs.bioLabel')}
        placeholder={t('cs.bioPlaceholder')}></textarea>
    {:else if bio.trim()}
      <p class="bio">
        {#each bioParts as part, i (i)}
          {#if part.link}
            <button class="link" onclick={() => (store.openCharacterId = part.link!)}>{part.text}</button>
          {:else}{part.text}{/if}
        {/each}
      </p>
    {:else}
      <p class="muted">{t('cs.noBio')}</p>
    {/if}
  </section>

  <section>
    <div class="section-head"><span>{t('cs.attributes')}</span></div>
    {#if attributes.length}
      <div class="attrs">
        <span class="muted">{t('common.name')}</span><span class="muted">{t('cs.current')}</span><span class="muted">{t('cs.max')}</span><span></span>
        {#each attributes as a, i (i)}
          <input bind:value={a.name} maxlength="60" disabled={!editable} aria-label={t('cs.attrName')} placeholder="hp" />
          <input bind:value={a.current} maxlength="40" disabled={!editable} aria-label={t('cs.currentValue')} />
          <input bind:value={a.max} maxlength="40" disabled={!editable} aria-label={t('cs.maxValue')} />
          {#if editable}
            <button class="mini" title={t('common.remove')} onclick={() => attributes.splice(i, 1)}>✕</button>
          {:else}<span></span>{/if}
        {/each}
      </div>
    {:else}
      <p class="muted">{t('cs.noAttributes')}</p>
    {/if}
    {#if editable}
      <button class="btn small" onclick={() => attributes.push({ name: '', current: '', max: '' })}>{t('cs.addAttribute')}</button>
    {/if}
  </section>

  <section>
    <div class="section-head">
      <span>{t('cs.abilities')}</span>
      <span class="muted">%&#123;{name}|Name&#125; · {t('cs.abilitiesHint')}</span>
    </div>
    {#each abilities as a, i (i)}
      <div class="ability">
        <div class="ability-head">
          <input bind:value={a.name} maxlength="60" disabled={!editable} aria-label={t('cs.abilityName')} placeholder={t('card.attack')} />
          <label class="check" title={t('cs.tokenActionTitle')}>
            <input type="checkbox" bind:checked={a.token_action} disabled={!editable} /> {t('cs.tokenAction')}
          </label>
          <button class="mini" title={t('cs.runChat')} aria-label={t('cs.runOne', { name: a.name })}
            onclick={() => store.sendChat(`%{${character.name}|${a.name}}`)}>▶</button>
          {#if editable}<button class="mini" title={t('common.remove')} onclick={() => abilities.splice(i, 1)}>✕</button>{/if}
        </div>
        <textarea rows="2" bind:value={a.action} maxlength="4000" disabled={!editable} aria-label={t('cs.abilityAction')}
          placeholder="/r 1d20+@&#123;str&#125;"></textarea>
      </div>
    {:else}
      <p class="muted">{t('cs.noAbilities')}</p>
    {/each}
    {#if editable}
      <button class="btn small" onclick={() => abilities.push({ name: '', action: '', token_action: true })}>{t('cs.addAbility')}</button>
    {/if}
  </section>

  {#if store.isGm}
    <label class="field">
      <span>{t('pin.gmNotes')}</span>
      <textarea rows="3" bind:value={gmNotes} maxlength="20000"></textarea>
    </label>
    <label class="check"><input type="checkbox" bind:checked={archived} /> {t('cs.archived')}</label>
  {/if}
  {/if}

  {#snippet actions()}
    {#if store.isGm}
      <button class="btn danger" onclick={remove}>{confirmDelete ? t('cs.confirmDelete') : t('common.delete')}</button>
    {/if}
    <span class="spacer"></span>
    {#if editable}
      <button class="btn" onclick={onClose}>{t('common.cancel')}</button>
      <button class="btn primary" onclick={save}>{t('common.save')}</button>
    {:else}
      <button class="btn" onclick={onClose}>{t('common.close')}</button>
    {/if}
  {/snippet}
</Dialog>
{/if}

<style>
  .avatar.small {
    width: 28px;
    height: 28px;
    font-size: 0.7rem;
  }
  .chip-name {
    min-width: 0;
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
  }
  .chip-hp {
    font-size: 0.75rem;
    color: var(--success);
    font-variant-numeric: tabular-nums;
  }
  .btn.ready {
    border-color: var(--success);
    box-shadow: 0 0 10px var(--success);
  }
  .rests {
    display: flex;
    gap: 4px;
  }
  .badge.warn {
    border: 1px solid var(--danger);
    background: none;
    color: var(--danger);
    border-radius: 999px;
    padding: 2px 8px;
    cursor: pointer;
  }
  .levelup {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 10px;
    padding: 8px 14px;
    border-bottom: 1px solid var(--border);
    background: var(--surface-2);
  }
  .icon-btn.on {
    color: var(--accent);
  }
  .tabs {
    display: flex;
    gap: 2px;
    padding: 6px 10px 0;
    border-bottom: 1px solid var(--border);
  }
  .tabs button {
    border: none;
    background: none;
    padding: 8px 12px;
    cursor: pointer;
    border-bottom: 2px solid transparent;
    color: var(--text-muted);
  }
  .tabs button.active {
    color: var(--text);
    border-bottom-color: var(--accent);
  }
  .create {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 6px;
    padding: 8px;
    border: 1px dashed var(--border);
    border-radius: 8px;
  }
  .spacer {
    flex: 1;
  }
  .identity {
    display: flex;
    align-items: center;
    gap: 10px;
    flex: 1;
    min-width: 0;
  }
  .avatar {
    width: 44px;
    height: 44px;
    border-radius: 50%;
    object-fit: cover;
    border: 2px solid var(--border);
    flex-shrink: 0;
  }
  .initials {
    display: grid;
    place-items: center;
    font-weight: 700;
    background: var(--surface-3);
    color: var(--text-muted);
  }
  .title {
    flex: 1;
    min-width: 0;
    font-size: 1.1rem;
    font-weight: 700;
  }
  .row {
    display: flex;
    gap: 6px;
  }
  .grid {
    display: grid;
    grid-template-columns: 1fr 1fr;
    gap: 10px;
  }
  section {
    display: flex;
    flex-direction: column;
    gap: 6px;
  }
  .section-head {
    display: flex;
    justify-content: space-between;
    font-size: 0.8rem;
    color: var(--text-muted);
  }
  .bio {
    margin: 0;
    white-space: pre-wrap;
    overflow-wrap: anywhere;
  }
  .link {
    border: none;
    background: none;
    padding: 0;
    color: var(--accent-3);
    cursor: pointer;
    font: inherit;
  }
  .link:hover {
    text-decoration: underline;
  }
  .attrs {
    display: grid;
    grid-template-columns: minmax(0, 2fr) minmax(0, 1fr) minmax(0, 1fr) 22px;
    gap: 4px 6px;
    align-items: center;
    font-size: 0.75rem;
  }
  .attrs input {
    min-width: 0;
  }
  .mini {
    border: none;
    background: none;
    color: var(--text-muted);
    cursor: pointer;
  }
  .ability {
    display: flex;
    flex-direction: column;
    gap: 4px;
    padding: 6px;
    border: 1px solid var(--border);
    border-radius: 8px;
  }
  .ability-head {
    display: flex;
    align-items: center;
    gap: 6px;
  }
  .ability-head input:not([type='checkbox']) {
    flex: 1;
    min-width: 0;
  }
  .ability textarea {
    font-family: ui-monospace, monospace;
    font-size: 0.8rem;
  }
  .check {
    display: flex;
    align-items: center;
    gap: 6px;
    font-size: 0.85rem;
  }
  textarea {
    width: 100%;
    resize: vertical;
  }
  @media (max-width: 520px) {
    .grid {
      grid-template-columns: 1fr;
    }
  }
</style>
