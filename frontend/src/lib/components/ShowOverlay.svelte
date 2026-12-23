<script lang="ts">
  import { t } from '../i18n/index.svelte'
  // What the GM shows: a lightbox for players (✕ closes it for me only), a pill for the GM.
  import { store } from '../state/game.svelte'
  import JournalText from './JournalText.svelte'

  let dismissed = $state<string | null>(null)
  let zoom = $state(false)
  const show = $derived(store.showing)
  const audience = $derived.by(() => {
    if (!show) return ''
    if (!show.to) return t('show.allPlayers')
    return show.to.map((id) => store.playerName(id)).join(', ')
  })
</script>

{#if store.paused}
  {#if store.isGm}
    <div class="pill paused" role="status">
      <span>⏸ {t('show.paused')}</span>
      <button class="btn small primary" onclick={() => store.send({ type: 'game.pause', paused: false })}>{t('show.resume')}</button>
    </div>
  {:else}
    <div class="pause-cover" role="status" aria-label={t('show.paused')}><span>⏸ {t('show.paused')}</span></div>
  {/if}
{/if}

{#if show && store.isGm}
  <div class="pill" role="status">
    <span>📣 {t('show.showing', { what: show.title || t('show.aPicture'), to: audience })}</span>
    <button class="btn small" onclick={() => store.send({ type: 'show.clear' })}>{t('show.closeAll')}</button>
  </div>
{:else if show && dismissed !== show.id}
  <div class="backdrop" role="presentation" onclick={(e) => e.target === e.currentTarget && (dismissed = show.id)}>
    <div class="box panel" role="dialog" aria-label={t('show.byGm')} tabindex="-1"
      onkeydown={(e) => e.key === 'Escape' && (dismissed = show.id)}>
      <header>
        <strong>{show.title}</strong>
        <button class="icon" aria-label={t('common.close')} onclick={() => (dismissed = show.id)}>✕</button>
      </header>
      {#if show.image}
        <button class="picture" class:zoom onclick={() => (zoom = !zoom)} title={zoom ? t('show.fit') : t('show.zoom')}>
          <img src={show.image} alt={show.title} />
        </button>
      {/if}
      {#if show.text?.trim()}<p class="text"><JournalText text={show.text} onOpen={() => (dismissed = show.id)} /></p>{/if}
    </div>
  </div>
{/if}

<style>
  .pill {
    position: fixed;
    top: calc(var(--topbar-h) + 8px);
    left: 50%;
    transform: translateX(-50%);
    z-index: 40;
    display: flex;
    align-items: center;
    gap: 10px;
    padding: 6px 8px 6px 14px;
    border-radius: 999px;
    background: var(--surface-2);
    border: 1px solid var(--highlight);
    box-shadow: var(--shadow);
    font-size: 0.85rem;
  }
  .pill.paused {
    top: calc(var(--topbar-h) + 52px);
    border-color: var(--accent-3);
  }
  .pause-cover {
    position: fixed;
    top: var(--topbar-h);
    bottom: 0;
    left: var(--toolbar-w);
    right: var(--sidebar-w);
    z-index: 35;
    display: grid;
    place-items: center;
    background: var(--backdrop);
  }
  .pause-cover span {
    padding: 12px 28px;
    border-radius: 999px;
    background: var(--surface-2);
    border: 1px solid var(--accent-3);
    font-size: 1.3rem;
    font-weight: 700;
    box-shadow: var(--shadow);
  }
  .backdrop {
    position: fixed;
    inset: 0;
    background: var(--backdrop);
    display: grid;
    place-items: center;
    z-index: 45;
  }
  .box {
    max-width: min(900px, 92vw);
    max-height: 90vh;
    overflow: auto;
    padding: 14px;
    display: flex;
    flex-direction: column;
    gap: 10px;
    background: var(--gradient-surface);
    border-radius: var(--radius);
    box-shadow: var(--shadow);
  }
  header {
    display: flex;
    align-items: center;
    gap: 10px;
  }
  header strong {
    flex: 1;
  }
  .icon {
    background: none;
    border: none;
    color: var(--text-muted);
    font-size: 1rem;
  }
  .picture {
    padding: 0;
    border: none;
    background: none;
    overflow: auto;
    max-height: 75vh;
    cursor: zoom-in;
  }
  .picture img {
    display: block;
    max-width: 100%;
    max-height: 75vh;
    margin: 0 auto;
  }
  .picture.zoom {
    cursor: zoom-out;
  }
  .picture.zoom img {
    max-width: none;
    max-height: none;
  }
  .text {
    white-space: pre-wrap;
    margin: 0;
    line-height: 1.5;
  }
</style>
