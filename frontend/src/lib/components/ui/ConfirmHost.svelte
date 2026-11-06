<script lang="ts">
  import { t } from '../../i18n/index.svelte'
  // Shows ui.confirm() and ui.ask() prompts in the app's style.
  import { ui } from '../../state/ui.svelte'
  import Dialog from './Dialog.svelte'

  let value = $state('')
  $effect(() => {
    value = ui.prompt?.value ?? ''
  })
</script>

{#if ui.prompt}
  {@const p = ui.prompt}
  <Dialog title={p.kind === 'confirm' ? t('confirm.title') : p.text} size="sm" onClose={() => ui.answer(p.kind === 'confirm' ? false : null)}>
    {#if p.kind === 'confirm'}
      <p class="text">{p.text}</p>
    {:else if p.kind === 'choose'}
      <div class="choices">
        {#each p.options ?? [] as o (o.value)}
          <button class="btn" data-testid="choice-{o.value}" onclick={() => ui.answer(o.value)}>{o.label}</button>
        {/each}
      </div>
    {:else}
      <!-- svelte-ignore a11y_autofocus -->
      <input bind:value autofocus aria-label={p.text} onkeydown={(e) => e.key === 'Enter' && ui.answer(value)} />
    {/if}
    {#snippet actions()}
      <button class="btn" onclick={() => ui.answer(p.kind === 'confirm' ? false : null)}>{t('common.cancel')}</button>
      {#if p.kind !== 'choose'}
        <button class="btn primary" class:danger={p.danger} data-testid="confirm-ok"
          onclick={() => ui.answer(p.kind === 'confirm' ? true : value)}>{p.ok}</button>
      {/if}
    {/snippet}
  </Dialog>
{/if}

<style>
  .choices {
    display: grid;
    grid-template-columns: repeat(auto-fill, minmax(110px, 1fr));
    gap: 6px;
  }
  .text {
    margin: 0;
    line-height: 1.5;
  }
</style>
