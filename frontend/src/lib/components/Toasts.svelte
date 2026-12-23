<script lang="ts">
  import { t } from '../i18n/index.svelte'
  import { store } from '../state/game.svelte'

  const ICON = { info: 'ℹ', success: '✓', error: '⚠' }
</script>

<div class="toasts" aria-live="polite">
  {#each store.toasts as toast (toast.id)}
    <button class="toast panel {toast.kind}" onclick={() => store.dismissToast(toast.id)} title={t('common.dismiss')}>
      <span class="icon">{ICON[toast.kind]}</span>
      <span>{toast.text}</span>
      {#if toast.count > 1}<span class="count">×{toast.count}</span>{/if}
    </button>
  {/each}
</div>

<style>
  .toasts {
    position: fixed;
    top: calc(var(--topbar-h) + 10px);
    right: calc(var(--sidebar-w) + 12px);
    z-index: var(--z-toast);
    display: flex;
    flex-direction: column;
    align-items: flex-end;
    gap: 6px;
    pointer-events: none;
  }
  .toast {
    pointer-events: auto;
    display: flex;
    align-items: center;
    gap: 8px;
    padding: 8px 14px;
    max-width: min(420px, calc(100vw - 32px));
    color: var(--text);
    font: inherit;
    text-align: left;
    cursor: pointer;
    border-left: 3px solid var(--accent-3);
  }
  .toast.success {
    border-left-color: var(--success);
  }
  .toast.error {
    border-left-color: var(--danger);
  }
  .icon {
    color: var(--accent-3);
  }
  .success .icon {
    color: var(--success);
  }
  .error .icon {
    color: var(--danger);
  }
  .count {
    color: var(--text-muted);
    font-size: 0.8rem;
  }
</style>
