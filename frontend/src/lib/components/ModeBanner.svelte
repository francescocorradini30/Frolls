<script lang="ts">
  import { t } from '../i18n/index.svelte'
  // A pill over the map while a click-on-the-map mode is active: what to do and its keys.
  import { store } from '../state/game.svelte'

  interface Mode {
    text: string
    keys: { label: string; run?: () => void }[]
    cancel: () => void
  }

  const mode = $derived.by<Mode | null>(() => {
    const tg = store.targeting
    if (tg) {
      const what = tg.area && !tg.point ? t('mode.placeArea') : tg.multi || tg.area ? t('mode.pickTargets') : t('mode.pickTarget')
      return {
        text: `🎯 ${t('mode.action', { action: tg.label, what })}`,
        keys: [
          { label: `${t('mode.advantage')}${tg.mode === 'advantage' ? ' ✓' : ''}`, run: () => store.setTargetMode(tg.mode === 'advantage' ? 'normal' : 'advantage') },
          { label: `${t('mode.disadvantage')}${tg.mode === 'disadvantage' ? ' ✓' : ''}`, run: () => store.setTargetMode(tg.mode === 'disadvantage' ? 'normal' : 'disadvantage') },
          { label: t('mode.cover') },
          ...(tg.multi && tg.max
            ? [{ label: t('map.pickedOf', { n: tg.targets.length, max: tg.max }) }]
            : tg.multi && tg.targets.length
              ? [{ label: t('map.picked', { n: tg.targets.length }) }]
              : []),
          { label: t('mode.confirm'), run: () => store.confirmTargeting() },
        ],
        cancel: () => store.cancelTargeting(),
      }
    }
    if (store.targetPick) return { text: `🎯 ${t('mode.clickTarget')}`, keys: [], cancel: () => store.cancelTarget() }
    if (store.placingEncounter)
      return {
        text: `📍 ${store.placingEncounter.layer === 'gm' ? t('mode.placeMonstersHidden') : t('mode.placeMonsters')}`,
        keys: [],
        cancel: () => (store.placingEncounter = null),
      }
    return null
  })
</script>

{#if mode}
  <div class="banner" role="status" data-testid="mode-banner">
    <span class="text">{mode.text}</span>
    {#each mode.keys as k (k.label)}
      {#if k.run}<button class="chip" onclick={k.run}>{k.label}</button>{:else}<span class="chip static">{k.label}</span>{/if}
    {/each}
    <button class="chip cancel" onclick={mode.cancel}>{t('mode.cancel')}</button>
  </div>
{/if}

<style>
  .banner {
    position: fixed;
    top: calc(var(--topbar-h) + 84px);
    left: calc(var(--toolbar-w) + (100vw - var(--toolbar-w) - var(--sidebar-w)) / 2);
    transform: translateX(-50%);
    z-index: var(--z-overlay);
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 6px;
    padding: 6px 8px 6px 14px;
    border-radius: 999px;
    background: var(--surface-2);
    border: 1px solid var(--accent);
    box-shadow: var(--shadow);
    font-size: 0.85rem;
    max-width: calc(100vw - var(--toolbar-w) - var(--sidebar-w) - 32px);
  }
  .text {
    font-weight: 600;
    margin-right: 4px;
  }
  .chip {
    padding: 2px 8px;
    border-radius: 999px;
    border: 1px solid var(--border);
    background: var(--surface-3);
    color: var(--text-muted);
    font-size: 0.75rem;
  }
  button.chip {
    cursor: pointer;
  }
  button.chip:hover {
    color: var(--text);
  }
  .cancel {
    border-color: var(--danger);
  }
</style>
