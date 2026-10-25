<script lang="ts">
  import { untrack } from 'svelte'
  import type { MapObject } from '../net/protocol'
  import { store } from '../state/game.svelte'
  import { TOKEN_COLORS } from '../theme'
  import ColorSwatches from './ColorSwatches.svelte'
  import Dialog from './ui/Dialog.svelte'

  let { obj, onClose }: { obj: MapObject; onClose: () => void } = $props()

  const ICONS = ['📍', '⭐', '🏰', '🏠', '⚔️', '💀', '💰', '🗝️', '🚪', '⛺', '🌲', '⚠️', '❓', '📜']

  const start = untrack(() => obj)
  let title = $state<string>(start.props.title ?? '')
  let icon = $state<string>(start.props.icon ?? '📍')
  let color = $state<string>(start.props.color ?? TOKEN_COLORS[0])
  let notes = $state<string>(start.props.notes ?? '')
  let gmNotes = $state<string>(start.props.gm_notes ?? '')
  let showTitle = $state<boolean>(start.props.show_title !== false)
  let visible = $state<boolean>(start.layer !== 'gm')

  function save() {
    store.updateObjects([
      {
        id: obj.id,
        layer: visible ? 'objects' : 'gm',
        props: {
          title: title.trim() || null,
          icon,
          color,
          notes: notes.trim() || null,
          gm_notes: gmNotes.trim() || null,
          show_title: showTitle ? null : false,
        },
      },
    ])
    onClose()
  }

  function remove() {
    store.deleteObjects([obj.id])
    onClose()
  }
</script>

<Dialog title="Map pin" {onClose}>
  {#snippet header()}
    <strong>{icon} Map pin</strong>
  {/snippet}
  <label class="field"><span>Title</span><input bind:value={title} maxlength="120" placeholder="The Prancing Pony" /></label>
  <div class="field">
    <span>Icon</span>
    <div class="icons">
      {#each ICONS as i (i)}
        <button class="icon" class:on={icon === i} aria-label={`Icon ${i}`} onclick={() => (icon = i)}>{i}</button>
      {/each}
    </div>
  </div>
  <div class="field"><span>Colour</span><ColorSwatches value={color} onchange={(c) => (color = c)} /></div>
  <label class="field"><span>Notes (players see them)</span><textarea rows="4" bind:value={notes}></textarea></label>
  <label class="field"><span>GM notes (hidden from players)</span><textarea rows="3" bind:value={gmNotes}></textarea></label>
  <label class="check"><input type="checkbox" bind:checked={visible} /> Players can see this pin</label>
  <label class="check"><input type="checkbox" bind:checked={showTitle} /> Show the title on the map</label>
  {#snippet actions()}
    <button class="btn danger" onclick={remove}>Delete</button>
    <span class="spacer"></span>
    <button class="btn" onclick={onClose}>Cancel</button>
    <button class="btn primary" onclick={save}>Save</button>
  {/snippet}
</Dialog>

<style>
  .spacer {
    flex: 1;
  }
  .field {
    display: flex;
    flex-direction: column;
    gap: 4px;
    font-size: 0.85rem;
  }
  .field > span {
    color: var(--text-muted);
  }
  .icons {
    display: flex;
    flex-wrap: wrap;
    gap: 4px;
  }
  .icon {
    width: 34px;
    height: 34px;
    border-radius: 8px;
    border: 1px solid var(--border);
    background: var(--surface-2);
    cursor: pointer;
    font-size: 1.05rem;
  }
  .icon.on {
    border-color: var(--accent);
    background: color-mix(in srgb, var(--accent) 22%, transparent);
  }
  .check {
    display: flex;
    align-items: center;
    gap: 8px;
    font-size: 0.85rem;
  }
</style>
