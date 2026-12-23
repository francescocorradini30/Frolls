<script lang="ts">
  import { untrack } from 'svelte'
  import { abilityShort, t } from '../i18n/index.svelte'
  import type { BuildChoice, BuildInput, BuildPreview, Character } from '../net/protocol'
  import { store } from '../state/game.svelte'
  import BuildChoices from './BuildChoices.svelte'

  /** Level up: the class, the hit points, the choices the new level asks for, then the result
   *  (hit die rolled or average, HP gained). */
  let { character, blocked = '', onClose }: { character: Character; blocked?: string; onClose: () => void } = $props()

  type Leveled = { level: number; die: number; roll: number | null; hp_die: number; con: number; gained: number; hp_max: number }

  const build = $derived(character.sheet!.build)
  let classKey = $state(untrack(() => character.sheet?.build?.classes?.[0]?.key ?? ''))
  let hpMode = $state<'average' | 'roll'>('average')
  let picks = $state<Record<string, string[]>>({})
  let preview = $state<BuildPreview | null>(null)
  let busy = $state(false)
  let result = $state<Leveled | null>(null)

  const hpRule = $derived(store.option<string>('hp_on_level'))
  const canChoose = $derived(store.isGm || hpRule === 'choice')
  const short = (key: string) => key.replace(/^srd-2024_/, '')
  const current = $derived(build.classes.find((c) => c.key === classKey))
  const newLevel = $derived((current?.level ?? 0) + 1)

  /** The build with one more level in the class and the picks made here. */
  const leveled = $derived.by<BuildInput>(() => {
    const classes = build.classes.map((c) => ({ ...c }))
    if (current) classes.find((c) => c.key === classKey)!.level += 1
    else classes.push({ key: classKey, subclass: '', level: 1 })
    for (const c of classes) {
      const sub = picks[`${short(c.key)}:subclass`]
      if (sub) c.subclass = sub[0] ?? ''
    }
    return {
      classes, background: build.background, species: build.species, lineage: build.lineage,
      base_scores: build.base_scores, method: build.method, bg_increase: { ...build.bg_increase },
      ability_bonus: { ...(build.ability_bonus ?? {}) }, ability_override: { ...(build.ability_override ?? {}) },
      choices: { ...build.choices, ...picks }, equipment: {}, size: null,
    }
  })

  $effect(() => {
    void store.loadCatalog()
  })

  // Preview of the leveled build, debounced; only the latest answer counts.
  let asked = 0
  $effect(() => {
    const draft = $state.snapshot(leveled) as BuildInput
    const n = ++asked
    const timer = setTimeout(async () => {
      try {
        const res = await store.request({ type: 'char.build_preview', character_id: character.id, build: draft, quick_class: null, quick_level: 1 }, 'char.build_preview.result')
        if (n === asked) preview = res
      } catch {
        /* the error toast says why */
      }
    }, 150)
    return () => clearTimeout(timer)
  })

  /** The choices of the new level, and the ones still open (more cantrips, a missing pick). */
  const shown = $derived.by<BuildChoice[]>(() => {
    if (!preview) return []
    const open = new Set(preview.pending.map((c) => c.id))
    const cls = short(classKey)
    return preview.choices.filter(
      (c) => c.id !== 'species:lineage' && (open.has(c.id) || c.id in picks ||
        ((c.id.startsWith(`${cls}:`) || c.id.startsWith(`asi:${cls}:`)) && c.level === newLevel)),
    )
  })

  function pick(c: BuildChoice, keys: string[]) {
    picks = { ...picks, [c.id]: keys }
  }
  const subclassOf = (id: string) => picks[id]?.[0] ?? leveled.classes.find((c) => short(c.key) === id.split(':')[0])?.subclass ?? ''

  async function confirm() {
    busy = true
    try {
      const hp = canChoose ? hpMode : (hpRule as 'average' | 'roll')
      result = await store.levelUp(character.id, classKey, hp, $state.snapshot(picks))
      picks = {}
    } catch {
      /* the error toast says why */
    } finally {
      busy = false
    }
  }

  const signed = (n: number) => (n >= 0 ? `+${n}` : `${n}`)
</script>

<div class="levelup" data-testid="level-up">
  {#if result}
    {@const base = { die: result.die, con: signed(result.con), ability: abilityShort('con'), gained: result.gained, max: result.hp_max }}
    {@const more = result.gained - (result.roll ?? result.hp_die) - result.con}
    <p class="result" data-testid="level-result">
      <b>{t('lvl.reached', { level: result.level })}</b>
      {#if result.roll !== null}
        🎲 {more > 0 ? t('lvl.rolledMore', { ...base, roll: result.roll, more }) : t('lvl.rolled', { ...base, roll: result.roll })}
      {:else}
        {more > 0 ? t('lvl.averageMore', { ...base, value: result.hp_die, more }) : t('lvl.average', { ...base, value: result.hp_die })}
      {/if}
    </p>
    <div class="row">
      {#if !blocked}<button class="btn small" onclick={() => (result = null)}>{t('lvl.again')}</button>{/if}
      <button class="btn small primary" onclick={onClose}>{t('common.close')}</button>
    </div>
  {:else}
    <div class="row">
      <label>{t('cs.class')}
        <select bind:value={classKey} aria-label={t('cs.classAria')} onchange={() => (picks = {})}>
          {#each build.classes as c (c.key)}<option value={c.key}>{store.catalog?.classes.find((x) => x.key === c.key)?.name ?? short(c.key)} {c.level} → {c.level + 1}</option>{/each}
          {#each (store.catalog?.classes ?? []).filter((c) => !build.classes.some((x) => x.key === c.key)) as c (c.key)}
            <option value={c.key}>{t('lvl.newClass', { name: c.name })}</option>
          {/each}
        </select></label>
      {#if canChoose}
        <label><input type="radio" bind:group={hpMode} value="average" /> {t('cs.avgHp')}</label>
        <label><input type="radio" bind:group={hpMode} value="roll" /> {t('cs.rollHp')}</label>
      {:else}<span class="muted">{t('cs.hpRule', { rule: hpRule === 'roll' ? t('cs.rollHp') : t('cs.avgHp') })}</span>{/if}
      {#if preview}<span class="muted">{(canChoose ? hpMode : hpRule) === 'roll'
        ? t('lvl.hpPreview', { max: preview.sheet.hp.max }) : t('lvl.hpNext', { max: preview.sheet.hp.max })}</span>{/if}
    </div>
    {#if shown.length}
      <div class="choices">
        <BuildChoices choices={shown} picks={{ ...build.choices, ...picks }} {subclassOf} errors={preview?.errors ?? []} onpick={pick} />
      </div>
    {/if}
    <div class="row">
      <button class="btn small primary" onclick={confirm} disabled={busy || !preview || !!preview.errors.length}
        title={preview?.errors[0]?.message ?? ''}>{t('cs.levelUp')}</button>
      <button class="btn small" onclick={onClose}>{t('common.cancel')}</button>
      {#if preview?.pending.length}<span class="muted">{t('lvl.later')}</span>{/if}
    </div>
  {/if}
</div>

<style>
  .levelup {
    display: flex;
    flex-direction: column;
    gap: 8px;
    padding: 8px 14px;
    border-bottom: 1px solid var(--border);
    background: var(--surface-2);
    max-height: 55vh;
    flex-shrink: 0;
    overflow-y: auto;
  }
  .row {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 10px;
  }
  .choices {
    display: flex;
    flex-direction: column;
    gap: 6px;
  }
  .result {
    margin: 0;
  }
</style>
