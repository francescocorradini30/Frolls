<script lang="ts">
  import { t } from '../i18n/index.svelte'
  import { untrack } from 'svelte'
  import { store } from '../state/game.svelte'
  import { EFFECT_PRESETS } from '../util/effects'
  import Dialog from './ui/Dialog.svelte'

  let { targets, onClose }: { targets: string[]; onClose: () => void } = $props()

  const tokens = $derived.by(() => {
    void store.objectsVersion
    return [...store.objects.values()].filter((o) => o.kind === 'token')
  })
  const sources = $derived(tokens.filter((o) => store.isGm || store.controls(o)))
  const targetNames = $derived(
    targets.map((id) => store.objects.get(id)?.props.name ?? t('prompt.token')).join(', '),
  )

  // Who creates the effect: whose turn it is, or a token I control.
  const firstSource = untrack(() => {
    const current = store.game?.turn_order[0]?.object_id
    if (current && store.objects.has(current) && (store.isGm || store.controls(store.objects.get(current)!))) return current
    return sources[0]?.id ?? ''
  })

  // The SRD presets (with the game's versions) and the game's own effects.
  const choices = $derived.by(() => {
    const game = new Map(store.homebrew.filter((h) => h.kind === 'effect').map((h) => [h.key, h]))
    const srd = EFFECT_PRESETS.map((p) => {
      const h = game.get(p.key)
      return h ? { key: p.key, label: h.name, concentration: !!h.concentration, save: !!h.save, note: p.note } : p
    })
    const own = [...game.values()].filter((h) => !h.override)
      .map((h) => ({ key: h.key, label: `🏠 ${h.name}`, concentration: !!h.concentration, save: !!h.save, note: '' }))
    return [...srd, ...own]
  })

  let preset = $state(EFFECT_PRESETS[0].key)
  let sourceId = $state<string>(firstSource)
  let concentrate = $state(true)
  let dc = $state<number>(13)

  const chosen = $derived(choices.find((p) => p.key === preset) ?? choices[0])

  // The spell DC of the source's sheet, when there is one.
  $effect(() => {
    const src = store.objects.get(sourceId)
    const spellDc = store.character(src?.props.represents)?.derived?.spell_dc
    if (spellDc) dc = spellDc
  })

  function apply() {
    store.applyEffect(targets, preset, sourceId || null, chosen.save ? dc : null, concentrate)
    onClose()
  }
</script>

<Dialog title={t('effect.add')} size="sm" {onClose}>
  {#snippet header()}
    <h3>{t('effect.add')} <span class="muted">{t('effect.on', { names: targetNames })}</span></h3>
  {/snippet}
  <label class="field">
    <span>{t('effect.effect')}</span>
    <select bind:value={preset} aria-label={t('effect.effect')}>
      {#each choices as p (p.key)}<option value={p.key}>{p.label}</option>{/each}
    </select>
  </label>
  <p class="note muted">{chosen.note}</p>
  <label class="field">
    <span>{t('effect.createdBy')}</span>
    <select bind:value={sourceId} aria-label={t('effect.createdByAria')}>
      <option value="">— {t('effect.nobody')} —</option>
      {#each sources as o (o.id)}<option value={o.id}>{o.props.name || t('prompt.token')}</option>{/each}
    </select>
  </label>
  {#if chosen.concentration}
    <label class="check"><input type="checkbox" bind:checked={concentrate} /> {t('effect.concentration')}</label>
  {/if}
  {#if chosen.save}
    <label class="field">
      <span>{t('effect.saveDc')}</span>
      <input type="number" min="1" max="40" bind:value={dc} aria-label={t('effect.saveDcAria')} />
    </label>
  {/if}
  {#snippet actions()}
    <button class="btn" onclick={onClose}>{t('common.cancel')}</button>
    <button class="btn primary" onclick={apply}>{t('card.apply')}</button>
  {/snippet}
</Dialog>

<style>
  h3 {
    margin: 0;
    font-size: 1rem;
  }
  h3 .muted {
    font-weight: 400;
    font-size: 0.8rem;
  }
  .note {
    margin: -4px 0 0;
    font-size: 0.8rem;
  }
  .check {
    display: flex;
    align-items: center;
    gap: 6px;
    font-size: 0.85rem;
  }
</style>
