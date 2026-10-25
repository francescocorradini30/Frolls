<script lang="ts">
  import { t } from '../i18n/index.svelte'
  // ? : every shortcut, from the same list as the Ctrl+K palette.
  import { commands, type CommandGroup } from '../commands'
  import { ui } from '../state/ui.svelte'
  import Dialog from './ui/Dialog.svelte'

  const GROUPS: CommandGroup[] = ['Map', 'Tools', 'Combat', 'GM', 'Panels', 'Help']
  const GROUP_LABEL = $derived<Record<string, string>>({
    Map: t('cmd.group.map'), Tools: t('cmd.group.tools'), Combat: t('cmd.group.combat'),
    GM: t('cmd.group.gm'), Panels: t('cmd.group.panels'), Help: t('cmd.group.help'),
  })
  const list = $derived(commands().filter((c) => c.keys && (!c.when || c.when())))
</script>

<Dialog title={t('shortcuts.title')} size="lg" onClose={() => (ui.shortcutsOpen = false)}>
  <div class="cols">
    {#each GROUPS as g (g)}
      {@const items = list.filter((c) => c.group === g)}
      {#if items.length}
        <section>
          <h4>{GROUP_LABEL[g] ?? g}</h4>
          {#each items as c (c.id)}
            <div class="row"><span>{c.label}</span><kbd>{c.keys}</kbd></div>
          {/each}
        </section>
      {/if}
    {/each}
  </div>
  <p class="muted">{t('shortcuts.palette')}</p>
</Dialog>

<style>
  .cols {
    columns: 2;
    column-gap: 24px;
  }
  section {
    break-inside: avoid;
    margin-bottom: 12px;
  }
  h4 {
    margin: 0 0 4px;
    font-size: 0.75rem;
    text-transform: uppercase;
    letter-spacing: 0.06em;
    color: var(--accent-2);
  }
  .row {
    display: flex;
    justify-content: space-between;
    gap: 10px;
    padding: 3px 0;
    font-size: 0.85rem;
    border-bottom: 1px solid var(--surface-3);
  }
  kbd {
    font-family: ui-monospace, monospace;
    font-size: 0.75rem;
    padding: 0 6px;
    border-radius: 4px;
    border: 1px solid var(--border);
    background: var(--surface-2);
    white-space: nowrap;
    height: fit-content;
  }
  .muted {
    margin: 0;
    color: var(--text-muted);
    font-size: 0.8rem;
  }
</style>
