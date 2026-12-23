<script lang="ts">
  import { t } from '../i18n/index.svelte'
  // A handout: the GM edits it and picks who sees it; a player reads it.
  import type { Handout } from '../net/protocol'
  import { store } from '../state/game.svelte'
  import { ui } from '../state/ui.svelte'
  import { pickFile, uploadImage } from '../util/upload'
  import JournalText from './JournalText.svelte'
  import Dialog from './ui/Dialog.svelte'

  let { handout, onClose }: { handout: Handout; onClose: () => void } = $props()

  // svelte-ignore state_referenced_locally
  const start = handout
  let name = $state(start.name)
  let text = $state(start.text)
  let notes = $state(start.gm_notes ?? '')
  let zoom = $state(false)
  const shared = $derived(handout.shared_with ?? [])
  const players = $derived(store.players.filter((p) => !p.is_gm))

  function save() {
    if (!store.isGm) return
    const patch: Record<string, string> = {}
    if (name.trim() && name !== handout.name) patch.name = name.trim()
    if (text !== handout.text) patch.text = text
    if (notes !== (handout.gm_notes ?? '')) patch.gm_notes = notes
    if (Object.keys(patch).length) store.updateHandout(handout.id, patch)
  }

  function share(id: string) {
    const next = shared.includes(id) ? shared.filter((x) => x !== id) : id === 'all' ? ['all'] : [...shared, id]
    store.updateHandout(handout.id, { shared_with: next })
  }

  async function upload() {
    const file = await pickFile()
    if (file) store.updateHandout(handout.id, { image: await uploadImage(file) })
  }

  function close() {
    save()
    onClose()
  }
</script>

<Dialog title={t('handout.title')} size="lg" onClose={close}>
  {#snippet header()}
    {#if store.isGm}
      <input class="title" bind:value={name} onblur={save} maxlength="120" aria-label={t('handout.name')} />
    {:else}
      <strong class="title">📜 {handout.name}</strong>
    {/if}
  {/snippet}

    {#if store.isGm}
      <div class="share" aria-label={t('handout.sharedWith')}>
        <span class="muted">{t('handout.sharedWith')}</span>
        <button class:active={shared.includes('all')} onclick={() => share('all')}>{t('handout.allPlayers')}</button>
        {#each players as p (p.id)}
          <button class:active={shared.includes(p.id) || shared.includes('all')} disabled={shared.includes('all')}
            style:--dot={p.color} onclick={() => share(p.id)}>{p.name}</button>
        {/each}
      </div>
    {/if}

    {#if handout.image}
      <button class="picture" class:zoom onclick={() => (zoom = !zoom)} title={zoom ? t('show.fit') : t('show.zoom')}>
        <img src={handout.image} alt={handout.name} />
      </button>
    {/if}
    {#if store.isGm}
      <div class="row">
        <button class="btn small" onclick={upload}>{handout.image ? t('coll.changePicture') : t('coll.addPicture')}</button>
        {#if handout.image}<button class="btn small" onclick={() => store.updateHandout(handout.id, { image: null })}>{t('handout.removePicture')}</button>{/if}
      </div>
      <label>{t('handout.text')}
        <textarea rows="6" bind:value={text} onblur={save} maxlength="20000"></textarea>
      </label>
      {#if /\[[^[\]\n]+\]/.test(text)}<p class="text"><JournalText {text} /></p>{/if}
      <label>{t('handout.gmNotes')}
        <textarea rows="3" bind:value={notes} onblur={save} maxlength="20000"></textarea>
      </label>
      <div class="row end">
        <button class="btn small primary" onclick={() => (save(), store.showToPlayers({ handoutId: handout.id }, shared.length && !shared.includes('all') ? shared : null))}
          title={t('handout.showTitle')}>📣 {t('handout.show')}</button>
        <button class="btn small" onclick={() => store.updateHandout(handout.id, { archived: !handout.archived })}
          >{handout.archived ? t('common.restore') : t('common.archive')}</button
        >
        <button class="btn small danger" onclick={async () => (await ui.confirm(t('handout.deleteConfirm', { name: handout.name }), { ok: t('common.delete'), danger: true })) && (store.deleteHandout(handout.id), onClose())}>{t('common.delete')}</button>
      </div>
    {:else if handout.text.trim()}
      <p class="text"><JournalText text={handout.text} /></p>
    {/if}
</Dialog>

<style>
  .title {
    font-size: 1.05rem;
    font-weight: 600;
  }
  .muted {
    color: var(--text-muted);
    font-size: 0.8rem;
  }
  .share {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 4px;
  }
  .share button {
    padding: 2px 10px;
    border-radius: 999px;
    border: 1px solid var(--border);
    background: var(--surface-2);
    color: var(--text-muted);
    font-size: 0.8rem;
  }
  .share button.active {
    border-color: var(--dot, var(--accent));
    color: var(--text);
    background: var(--surface-3);
  }
  .picture {
    padding: 0;
    border: none;
    background: var(--surface);
    border-radius: 8px;
    overflow: auto;
    max-height: 60vh;
    cursor: zoom-in;
  }
  .picture img {
    display: block;
    max-width: 100%;
    max-height: 60vh;
    margin: 0 auto;
  }
  .picture.zoom {
    cursor: zoom-out;
  }
  .picture.zoom img {
    max-width: none;
    max-height: none;
  }
  .row {
    display: flex;
    gap: 6px;
  }
  .row.end {
    justify-content: flex-end;
  }
  label {
    display: flex;
    flex-direction: column;
    gap: 4px;
    font-size: 0.8rem;
    color: var(--text-muted);
  }
  .text {
    white-space: pre-wrap;
    margin: 0;
    line-height: 1.5;
  }
</style>
