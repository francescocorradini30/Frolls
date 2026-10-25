<script lang="ts">
  // A pill over the map while a click-on-the-map mode is active: what to do and its keys.
  import { store } from '../state/game.svelte'

  interface Mode {
    text: string
    keys: { label: string; run?: () => void }[]
    cancel: () => void
  }

  const mode = $derived.by<Mode | null>(() => {
    const t = store.targeting
    if (t) {
      const what = t.area && !t.point ? 'Click where the area goes' : t.multi || t.area ? 'Pick the targets' : 'Pick a target'
      return {
        text: `🎯 ${t.label}: ${what}`,
        keys: [
          { label: t.mode === 'advantage' ? 'A advantage ✓' : 'A advantage', run: () => store.setTargetMode(t.mode === 'advantage' ? 'normal' : 'advantage') },
          { label: t.mode === 'disadvantage' ? 'D disadvantage ✓' : 'D disadvantage', run: () => store.setTargetMode(t.mode === 'disadvantage' ? 'normal' : 'disadvantage') },
          { label: 'C cover' },
          { label: 'Enter confirm', run: () => store.confirmTargeting() },
        ],
        cancel: () => store.cancelTargeting(),
      }
    }
    if (store.targetPick) return { text: '🎯 Click the target token', keys: [], cancel: () => store.cancelTarget() }
    if (store.placingEncounter)
      return {
        text: `📍 Click the map where the monsters go${store.placingEncounter.layer === 'gm' ? ' (hidden)' : ''}`,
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
    <button class="chip cancel" onclick={mode.cancel}>Esc cancel</button>
  </div>
{/if}

<style>
  .banner {
    position: fixed;
    top: calc(var(--topbar-h) + 64px);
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
