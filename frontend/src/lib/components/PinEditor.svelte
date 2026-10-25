<script lang="ts">
  import { t } from '../i18n/index.svelte'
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

<Dialog title={t('tools.pinAria')} {onClose}>
  {#snippet header()}
    <strong>{icon} {t('tools.pinAria')}</strong>
  {/snippet}
  <label class="field"><span>{t('pin.title')}</span><input bind:value={title} maxlength="120" placeholder={t('pin.titlePlaceholder')} /></label>
  <div class="field">
    <span>{t('pin.icon')}</span>
    <div class="icons">
      {#each ICONS as i (i)}
        <button class="icon" class:on={icon === i} aria-label={t('pin.iconN', { icon: i })} onclick={() => (icon = i)}>{i}</button>
      {/each}
    </div>
  </div>
  <div class="field"><span>{t('settings.color')}</span><ColorSwatches value={color} onchange={(c) => (color = c)} /></div>
  <label class="field"><span>{t('pin.notes')}</span><textarea rows="4" bind:value={notes}></textarea></label>
  <label class="field"><span>{t('pin.gmNotes')}</span><textarea rows="3" bind:value={gmNotes}></textarea></label>
  <label class="check"><input type="checkbox" bind:checked={visible} /> {t('pin.visible')}</label>
  <label class="check"><input type="checkbox" bind:checked={showTitle} /> {t('pin.showTitle')}</label>
  {#snippet actions()}
    <button class="btn danger" onclick={remove}>{t('common.delete')}</button>
    <span class="spacer"></span>
    <button class="btn" onclick={onClose}>{t('common.cancel')}</button>
    <button class="btn primary" onclick={save}>{t('common.save')}</button>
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
