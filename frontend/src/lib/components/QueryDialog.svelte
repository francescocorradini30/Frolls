<script lang="ts">
  import { t } from '../i18n/index.svelte'
  import { untrack } from 'svelte'
  import type { PendingChat } from '../state/game.svelte'
  import { store } from '../state/game.svelte'
  import Dialog from './ui/Dialog.svelte'

  let { pending }: { pending: PendingChat } = $props()

  // Every question of the message in one window, prefilled with its default.
  let answers = $state<string[]>(untrack(() => pending.queries.map((q) => q.default)))

  function submit(e: SubmitEvent) {
    e.preventDefault()
    store.answerQueries($state.snapshot(answers))
  }
</script>

<Dialog title={t('query.title')} size="sm" onClose={() => store.answerQueries(null)}>
  <form onsubmit={submit}>
    {#each pending.queries as q, i (q.prompt)}
      <label class="field">
        <span>{q.prompt}</span>
        {#if q.options.length > 1}
          <select bind:value={answers[i]} aria-label={q.prompt}>
            {#each q.options as [label, value] (label)}<option {value}>{label}</option>{/each}
          </select>
        {:else}
          <!-- svelte-ignore a11y_autofocus -->
          <input bind:value={answers[i]} maxlength="500" aria-label={q.prompt} autofocus={i === 0} />
        {/if}
      </label>
    {/each}
    <div class="buttons">
      <button type="button" class="btn" onclick={() => store.answerQueries(null)}>{t('common.cancel')}</button>
      <button type="submit" class="btn primary">{t('query.roll')}</button>
    </div>
  </form>
</Dialog>

<style>
  form {
    display: flex;
    flex-direction: column;
    gap: 10px;
  }
  .buttons {
    display: flex;
    gap: 8px;
    justify-content: flex-end;
  }
</style>
