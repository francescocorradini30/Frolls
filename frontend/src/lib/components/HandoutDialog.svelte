<script lang="ts">
  // A handout: the GM edits it and picks who sees it; a player reads it.
  import type { Handout } from '../net/protocol'
  import { store } from '../state/game.svelte'
  import { pickFile, uploadImage } from '../util/upload'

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

<div class="backdrop" role="presentation" onclick={(e) => e.target === e.currentTarget && close()}>
  <div class="dialog panel" role="dialog" aria-label="Handout" tabindex="-1" onkeydown={(e) => e.key === 'Escape' && close()}>
    <header>
      {#if store.isGm}
        <input class="title" bind:value={name} onblur={save} maxlength="120" aria-label="Handout name" />
      {:else}
        <strong class="title">📜 {handout.name}</strong>
      {/if}
      <button class="icon" aria-label="Close" onclick={close}>✕</button>
    </header>

    {#if store.isGm}
      <div class="share" aria-label="Shared with">
        <span class="muted">Shared with</span>
        <button class:active={shared.includes('all')} onclick={() => share('all')}>All players</button>
        {#each players as p (p.id)}
          <button class:active={shared.includes(p.id) || shared.includes('all')} disabled={shared.includes('all')}
            style:--dot={p.color} onclick={() => share(p.id)}>{p.name}</button>
        {/each}
      </div>
    {/if}

    {#if handout.image}
      <button class="picture" class:zoom onclick={() => (zoom = !zoom)} title={zoom ? 'Fit' : 'Zoom'}>
        <img src={handout.image} alt={handout.name} />
      </button>
    {/if}
    {#if store.isGm}
      <div class="row">
        <button class="btn small" onclick={upload}>{handout.image ? 'Change picture' : 'Add picture'}</button>
        {#if handout.image}<button class="btn small" onclick={() => store.updateHandout(handout.id, { image: null })}>Remove picture</button>{/if}
      </div>
      <label>Text the players see
        <textarea rows="6" bind:value={text} onblur={save} maxlength="20000"></textarea>
      </label>
      <label>GM notes (only you)
        <textarea rows="3" bind:value={notes} onblur={save} maxlength="20000"></textarea>
      </label>
      <div class="row end">
        <button class="btn small primary" onclick={() => (save(), store.showToPlayers({ handoutId: handout.id }, shared.length && !shared.includes('all') ? shared : null))}
          title="Open it on the players' screens now (the ones it is shared with, or everyone)">📣 Show to players</button>
        <button class="btn small" onclick={() => store.updateHandout(handout.id, { archived: !handout.archived })}
          >{handout.archived ? 'Restore' : 'Archive'}</button
        >
        <button class="btn small danger" onclick={() => confirm(`Delete "${handout.name}"?`) && (store.deleteHandout(handout.id), onClose())}>Delete</button>
      </div>
    {:else if handout.text.trim()}
      <p class="text">{handout.text}</p>
    {/if}
  </div>
</div>

<style>
  .backdrop {
    position: fixed;
    inset: 0;
    background: var(--backdrop);
    display: grid;
    place-items: center;
    z-index: 55;
  }
  .dialog {
    width: min(640px, 92vw);
    max-height: 90vh;
    overflow-y: auto;
    padding: 16px;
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
    gap: 8px;
  }
  .title {
    flex: 1;
    font-size: 1.05rem;
    font-weight: 600;
  }
  .icon {
    background: none;
    border: none;
    color: var(--text-muted);
    font-size: 1rem;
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
