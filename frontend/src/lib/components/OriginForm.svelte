<script lang="ts">
  import { abilityName, skillName, sizeName, t } from '../i18n/index.svelte'
  import type { AbilityKey } from '../net/protocol'
  import { store } from '../state/game.svelte'
  import { ui } from '../state/ui.svelte'
  import Dialog from './ui/Dialog.svelte'

  /** A species, background, subclass or feat written directly from the wizard or the level
   * up (a homebrew entry of the game, rules engine `rules5e/origins.py`): the parts that need
   * no rules language. What it does in play (passives, uses) is added in the rules editor. */
  let { kind, className = 'fighter', onSaved, onClose }: {
    kind: 'species' | 'background' | 'subclass' | 'feat'
    /** Subclass: the class it belongs to ("wizard"). */
    className?: string
    onSaved: (key: string) => void
    onClose: () => void
  } = $props()

  const ABILITIES: AbilityKey[] = ['str', 'dex', 'con', 'int', 'wis', 'cha']
  // Mirror of SKILLS in backend/app/rules5e/data.py.
  const SKILLS = ['acrobatics', 'animal_handling', 'arcana', 'athletics', 'deception', 'history', 'insight',
    'intimidation', 'investigation', 'medicine', 'nature', 'perception', 'performance', 'persuasion', 'religion',
    'sleight_of_hand', 'stealth', 'survival']
  const metric = $derived(store.measurement === 'metric')

  let name = $state('')
  let text = $state('')
  // Species
  let sizes = $state<('small' | 'medium')[]>(['medium'])
  let speed = $state(30)
  // Background
  let abilities = $state<AbilityKey[]>([])
  let skills = $state<string[]>([])
  let tool = $state('')
  let feat = $state('')
  // Feat
  let category = $state('general')
  // Species traits and subclass features: name, text (and the class level).
  let parts = $state<{ level: number; name: string; text: string }[]>([{ level: 3, name: '', text: '' }])
  let saving = $state(false)

  const originFeats = $derived((store.catalog?.feats ?? []).filter((f) => f.category === 'origin'))
  const className_ = $derived(store.catalog?.classes.find((c) => c.key.endsWith(className))?.name ?? className)
  const title = $derived(
    kind === 'species' ? t('origin.newSpecies') : kind === 'background' ? t('origin.newBackground')
      : kind === 'subclass' ? t('origin.newSubclass', { cls: className_ }) : t('origin.newFeat'),
  )
  const speedShown = $derived(metric ? Math.round((speed / 5) * 1.5 * 10) / 10 : speed)

  /** What is missing, or '' when it can be saved. */
  const missing = $derived(
    !name.trim() ? t('origin.needName')
      : kind === 'species' && !sizes.length ? t('origin.needSize')
      : kind === 'background' && abilities.length !== 3 ? t('origin.needAbilities')
      : kind === 'background' && skills.length !== 2 ? t('origin.needSkills')
      : kind === 'background' && !feat ? t('origin.needFeat')
      : '',
  )

  function toggle<T>(list: T[], value: T, max: number): T[] {
    if (list.includes(value)) return list.filter((x) => x !== value)
    return list.length >= max ? list : [...list, value]
  }

  function setSpeed(value: string) {
    const n = Number(value)
    if (!Number.isFinite(n)) return
    speed = Math.max(0, Math.min(120, metric ? Math.round(n / 1.5) * 5 : Math.round(n / 5) * 5))
  }

  const named = () => parts.filter((p) => p.name.trim())

  function data(): Record<string, unknown> {
    if (kind === 'species') {
      return { sizes, speed, text, traits: named().map((p) => ({ name: p.name.trim(), text: p.text })) }
    }
    if (kind === 'background') return { abilities, skills, tool, feat, text }
    if (kind === 'subclass') {
      return { class_name: className, text, features: named().map((p) => ({ level: p.level, feature: { name: p.name.trim(), text: p.text } })) }
    }
    return { category, text }
  }

  async function save() {
    if (missing || saving) return
    saving = true
    try {
      const m = await store.request(
        { type: 'homebrew.save', kind, key: null, name: name.trim(), data: data(), visible: true },
        'homebrew.saved',
      )
      store.toast(t('origin.saved', { name: name.trim() }), 'success')
      onSaved(m.key)
      onClose()
    } catch {
      saving = false
    }
  }

  async function close() {
    if (name.trim() && !(await ui.confirm(t('origin.discard')))) return
    onClose()
  }
</script>

<Dialog {title} size="md" onClose={() => void close()}>
  <div class="form" data-testid="origin-form">
    <p class="muted">{t('origin.hint')}</p>
    <label>{t('feat.name')} <input maxlength="80" bind:value={name} /></label>

    {#if kind === 'species'}
      <div class="row">
        <span>{t('origin.sizes')}</span>
        {#each ['small', 'medium'] as const as z (z)}
          <label class="check"><input type="checkbox" checked={sizes.includes(z)} onchange={() => (sizes = toggle(sizes, z, 2))} /> {sizeName(z)}</label>
        {/each}
        <label class="inline">{t('origin.speed')} <input type="number" min="0" step={metric ? 1.5 : 5} value={speedShown}
          onchange={(e) => setSpeed(e.currentTarget.value)} /> {metric ? 'm' : 'ft'}</label>
      </div>
    {:else if kind === 'background'}
      <div class="row">
        <span>{t('origin.abilities')}</span>
        {#each ABILITIES as a (a)}
          <button class="chip" class:on={abilities.includes(a)} onclick={() => (abilities = toggle(abilities, a, 3))}>{abilityName(a)}</button>
        {/each}
      </div>
      <div class="row">
        <span>{t('origin.skills')}</span>
        {#each SKILLS as s (s)}
          <button class="chip" class:on={skills.includes(s)} onclick={() => (skills = toggle(skills, s, 2))}>{skillName(s)}</button>
        {/each}
      </div>
      <label>{t('origin.feat')} <select bind:value={feat}>
        <option value="">—</option>
        {#each originFeats as f (f.key)}<option value={f.key}>{f.homebrew ? '🏠 ' : ''}{f.name}</option>{/each}
      </select></label>
      <label>{t('origin.tool')} <input maxlength="80" bind:value={tool} /></label>
      <p class="muted small">{t('origin.gold')}</p>
    {:else if kind === 'feat'}
      <label>{t('feat.category')} <select bind:value={category}>
        {#each ['general', 'origin', 'fighting_style', 'epic_boon'] as c (c)}<option value={c}>{t(`featCat.${c}` as 'featCat.general')}</option>{/each}
      </select></label>
    {/if}

    <label>{t('feat.text')} <textarea rows="3" maxlength="4000" bind:value={text}></textarea></label>

    {#if kind === 'species' || kind === 'subclass'}
      <h5>{kind === 'species' ? t('origin.traits') : t('origin.features')}</h5>
      {#each parts as p, i (i)}
        <div class="part">
          {#if kind === 'subclass'}
            <label class="lv">{t('origin.level')} <input type="number" min="1" max="20" bind:value={p.level} /></label>
          {/if}
          <label class="grow">{t('feat.name')} <input maxlength="120" bind:value={p.name} /></label>
          <button class="icon" aria-label={t('common.remove')} onclick={() => (parts = parts.filter((_, j) => j !== i))}>✕</button>
          <label class="full">{t('feat.text')} <textarea rows="2" maxlength="4000" bind:value={p.text}></textarea></label>
        </div>
      {/each}
      <button class="btn small" onclick={() => (parts = [...parts, { level: parts[parts.length - 1]?.level ?? 3, name: '', text: '' }])}>
        {kind === 'species' ? t('origin.addTrait') : t('origin.addFeature')}</button>
    {/if}
    {#if store.isGm}<p class="muted small">{t('origin.gmRules')}</p>{/if}
  </div>
  {#snippet actions()}
    {#if missing}<small class="muted">{missing}</small>{/if}
    <button class="btn" onclick={() => void close()}>{t('common.cancel')}</button>
    <button class="btn primary" disabled={!!missing || saving} onclick={() => void save()}>{t('origin.save')}</button>
  {/snippet}
</Dialog>

<style>
  .form {
    display: flex;
    flex-direction: column;
    gap: 8px;
    font-size: 0.85rem;
  }
  label {
    display: flex;
    flex-direction: column;
    gap: 2px;
  }
  label.check,
  label.inline {
    flex-direction: row;
    align-items: center;
    gap: 6px;
  }
  label.inline input {
    width: 70px;
  }
  .row {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 6px;
  }
  .row > span {
    min-width: 90px;
    color: var(--text-muted);
  }
  .chip {
    padding: 2px 8px;
    border: 1px solid var(--border);
    border-radius: 999px;
    background: var(--surface-2);
    color: var(--text);
    font: inherit;
    font-size: 0.75rem;
    cursor: pointer;
  }
  .chip.on {
    border-color: var(--accent);
    background: var(--surface-3);
  }
  .part {
    display: flex;
    flex-wrap: wrap;
    align-items: flex-end;
    gap: 6px;
    padding: 6px;
    border: 1px solid var(--border);
    border-radius: 8px;
  }
  .part .lv input {
    width: 56px;
  }
  .part .grow {
    flex: 1;
  }
  .part .full {
    flex-basis: 100%;
  }
  .icon {
    border: none;
    background: none;
    color: var(--text-muted);
    cursor: pointer;
  }
  textarea {
    resize: vertical;
    font: inherit;
  }
  h5 {
    margin: 4px 0 0;
  }
  .small {
    font-size: 0.75rem;
  }
</style>
