<script lang="ts">
  import { abilityName, abilityShort, masteryName, skillName, SKILLS, t } from '../i18n/index.svelte'
  import type { AbilityKey, BuildChoice } from '../net/protocol'
  import { store } from '../state/game.svelte'
  import { minimd } from '../util/minimd'
  import OriginForm from './OriginForm.svelte'

  /** The build's choices (wizard step 4 and Level up): chips, ability increases or a feat,
   *  and the details of the option picked last. */
  let {
    choices,
    picks,
    subclassOf,
    errors = [],
    onpick,
    onsuggest,
  }: {
    choices: BuildChoice[]
    picks: Record<string, string[]>
    /** The subclass chosen for a "<class>:subclass" choice ('' = none). */
    subclassOf: (choiceId: string) => string
    errors?: { choice_id: string; message: string }[]
    onpick: (choice: BuildChoice, keys: string[]) => void
    onsuggest?: (choice: BuildChoice) => void
  } = $props()

  const ABILITIES: AbilityKey[] = ['str', 'dex', 'con', 'int', 'wis', 'cha']
  /** Option shown in the details box of each choice. */
  let focus = $state<Record<string, string>>({})

  const pickedOf = (c: BuildChoice) =>
    c.id.endsWith(':subclass') ? [subclassOf(c.id)].filter(Boolean) : (picks[c.id] ?? [])

  /** An ASI choice: two ability increases (the same twice = +2) or one feat. */
  const isFeat = (v: string[]) => v.length === 1 && !ABILITIES.includes(v[0] as AbilityKey)
  const asiDone = (v: string[]) => (isFeat(v) ? true : v.length === 2 && v.every((x) => ABILITIES.includes(x as AbilityKey)))

  /** Weapon Mastery: the options are kinds of weapons, the hint their mastery property. */
  const isMastery = (c: BuildChoice) => c.id.endsWith(':mastery')
  const masteryKey = (hint: string) => `srd-2024_mastery-${hint.toLowerCase()}`
  const hintOf = (c: BuildChoice, hint: string | undefined) =>
    !hint ? hint : isMastery(c) ? masteryName(hint) : ABILITIES.includes(hint.toLowerCase() as AbilityKey) ? abilityShort(hint.toLowerCase()) : hint
  /** An option in the reader's language: abilities and skills (the rest is SRD content). */
  const nameOf = (o: { key: string; name: string }) =>
    ABILITIES.includes(o.key as AbilityKey) ? abilityName(o.key) : SKILLS.includes(o.key) ? skillName(o.key) : o.name

  function show(c: BuildChoice, key: string) {
    focus = { ...focus, [c.id]: key }
    const hint = c.options.find((o) => o.key === key)?.hint
    store.loadTexts(isMastery(c) && hint ? [key, masteryKey(hint)] : [key])
  }

  function toggle(c: BuildChoice, key: string) {
    show(c, key)
    if (c.id.endsWith(':subclass')) return onpick(c, subclassOf(c.id) === key ? [] : [key])
    const now = picks[c.id] ?? []
    const next = now.includes(key) ? now.filter((k) => k !== key) : now.length >= c.count ? (c.count === 1 ? [key] : now) : [...now, key]
    onpick(c, next)
  }

  function setIncrease(c: BuildChoice, i: number, value: string) {
    const v = picks[c.id] ?? []
    const n = isFeat(v) ? ['', ''] : [v[0] ?? '', v[1] ?? '']
    n[i] = value
    onpick(c, n.some(Boolean) ? n : [])
  }

  function setFeat(c: BuildChoice, key: string) {
    show(c, key)
    onpick(c, [key])
  }

  /** Players may write their own subclasses and feats (option player_homebrew). */
  const canWrite = $derived(store.isGm || store.option<boolean>('player_homebrew') !== false)
  let writing = $state<{ kind: 'subclass' | 'feat'; choice: BuildChoice } | null>(null)
  /** "srd-2024_wizard:subclass" -> "wizard". */
  const classOf = (c: BuildChoice) => c.id.split(':')[0].replace(/^srd-2024_/, '')

  function written(key: string) {
    if (!writing) return
    if (writing.kind === 'subclass') onpick(writing.choice, [key])
    else setFeat(writing.choice, key)
  }

  const catalogSubclass = (key: string) =>
    store.catalog?.classes.flatMap((cl) => cl.subclasses).find((s) => s.key === key)
</script>

{#each choices as c (c.id)}
  {@const picked = pickedOf(c)}
  {@const shown = focus[c.id] ?? (c.kind === 'asi_or_feat' ? (isFeat(picked) ? picked[0] : '') : picked[picked.length - 1] ?? '')}
  {@const option = c.options.find((o) => o.key === shown)}
  <div class="choice" data-choice={c.id}>
    <div class="choice-head">
      <b>{c.label}</b><small class="muted">{t('wiz.levelN', { n: c.level })}</small>
      {#if c.kind === 'asi_or_feat'}
        <small class:warn={!asiDone(picked)}>{asiDone(picked) ? '✓' : '•'}</small>
      {:else}
        <small class:warn={picked.length < c.count}>{picked.length}/{c.count}</small>
      {/if}
      {#if onsuggest && (c.id.endsWith(':cantrips') || c.id.endsWith(':spells') || c.id.endsWith(':skills'))}
        <button class="link" onclick={() => onsuggest(c)}>{t('wiz.suggested')}</button>
      {/if}
    </div>
    {#if c.kind === 'asi_or_feat'}
      {@const feat = isFeat(picked)}
      <div class="row">
        <label><input type="radio" name={c.id} checked={!feat} onchange={() => onpick(c, [])} /> {t('wiz.asiIncrease')}</label>
        <label><input type="radio" name={c.id} checked={feat} onchange={() => setFeat(c, c.options[0]?.key ?? '')} /> {t('wiz.feat')}</label>
      </div>
      {#if !feat}
        <div class="row">
          {#each [0, 1] as i (i)}
            <select value={picked[i] ?? ''} aria-label={t('wiz.increaseN', { n: i + 1 })} onchange={(e) => setIncrease(c, i, e.currentTarget.value)}>
              <option value="">—</option>{#each ABILITIES as a (a)}<option value={a}>+1 {abilityName(a)}</option>{/each}
            </select>
          {/each}
          <small class="muted">{t('wiz.asiHint')}</small>
        </div>
      {:else}
        <select value={picked[0]} aria-label={t('wiz.feat')} onchange={(e) => setFeat(c, e.currentTarget.value)}>
          {#each c.options as o (o.key)}<option value={o.key}>{o.name}{o.hint ? ` (${o.hint})` : ''}</option>{/each}
        </select>
        {#if canWrite}<button class="link" onclick={() => (writing = { kind: 'feat', choice: c })}>{t('origin.writeFeat')}</button>{/if}
      {/if}
    {:else}
      <div class="chips">
        {#each c.options as o (o.key)}
          <button class="chip" class:on={picked.includes(o.key)} class:shown={shown === o.key} title={hintOf(c, o.hint)}
            onclick={() => toggle(c, o.key)} onmouseenter={() => show(c, o.key)}>{nameOf(o)}{#if isMastery(c) && o.hint}<small class="muted"> · {masteryName(o.hint)}</small>{/if}</button>
        {/each}
        {#if canWrite && c.id.endsWith(':subclass')}
          <button class="chip write" data-testid="write-subclass" onclick={() => (writing = { kind: 'subclass', choice: c })}>{t('origin.writeSubclass')}</button>
        {/if}
      </div>
    {/if}
    {#if option && !ABILITIES.includes(option.key as AbilityKey) && (c.kind !== 'asi_or_feat' || isFeat(picked))}
      {@const sub = c.id.endsWith(':subclass') ? catalogSubclass(option.key) : undefined}
      <div class="details" data-testid="choice-details">
        <b>{#if option.key.startsWith('hb-')}<span title={t('wiz.homebrew')}>🏠 </span>{/if}{nameOf(option)}</b>{#if option.hint}<small class="muted"> · {hintOf(c, option.hint)}</small>{/if}
        {#if isMastery(c) && option.hint && store.ruleTexts[masteryKey(option.hint)]}<div class="md">{@html minimd(store.ruleTexts[masteryKey(option.hint)])}</div>{/if}
        {#if sub?.features?.length}
          <ul>{#each sub.features as f (f.key)}<li><small class="muted">{t('wiz.levelN', { n: f.level })}</small> {f.name}</li>{/each}</ul>
        {/if}
        {#if store.ruleTexts[option.key]}<div class="md">{@html minimd(store.ruleTexts[option.key])}</div>{/if}
      </div>
    {/if}
    {#each errors.filter((x) => x.choice_id === c.id) as err (err.message)}<p class="warn">{err.message}</p>{/each}
  </div>
{:else}
  <p class="muted">{t('wiz.nothing')}</p>
{/each}

{#if writing}
  <OriginForm kind={writing.kind} className={classOf(writing.choice)} onSaved={written} onClose={() => (writing = null)} />
{/if}

<style>
  .chip.write {
    border-style: dashed;
  }
  .warn {
    color: var(--danger);
  }
  .choice {
    padding: 8px;
    border: 1px solid var(--border);
    border-radius: 10px;
  }
  .choice-head {
    display: flex;
    align-items: center;
    gap: 8px;
    margin-bottom: 6px;
  }
  .row {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 8px;
    margin-bottom: 4px;
  }
  .chips {
    display: flex;
    flex-wrap: wrap;
    gap: 4px;
  }
  .chip {
    border: 1px solid var(--border);
    background: none;
    color: var(--text-muted);
    border-radius: 999px;
    padding: 2px 10px;
    font-size: 0.8rem;
    cursor: pointer;
  }
  .chip.shown {
    color: var(--text);
  }
  .chip.on {
    border-color: var(--accent);
    background: var(--surface-3);
    color: var(--text);
  }
  .link {
    border: none;
    background: none;
    color: var(--accent-3);
    cursor: pointer;
    padding: 0;
  }
  .details {
    margin-top: 6px;
    padding: 6px 8px;
    border-radius: 8px;
    background: var(--surface-2);
    font-size: 0.82rem;
    max-height: 180px;
    overflow-y: auto;
  }
  .details ul {
    margin: 4px 0 0;
    padding-left: 16px;
  }
  .md :global(p) {
    margin: 4px 0;
  }
</style>
