<script lang="ts">
  import { t } from '../i18n/index.svelte'
  import { store } from '../state/game.svelte'
  import { ui, type SettingsSub, type Tab, type ToolsSub } from '../state/ui.svelte'
  import Chat from './Chat.svelte'
  import HistoryPanel from './HistoryPanel.svelte'
  import JournalPanel from './JournalPanel.svelte'
  import MacrosPanel from './MacrosPanel.svelte'
  import CompendiumPanel from './CompendiumPanel.svelte'
  import CollectionsPanel from './CollectionsPanel.svelte'
  import ArtLibraryPanel from './ArtLibraryPanel.svelte'
  import PageSettings from './PageSettings.svelte'
  import PlayersPanel from './PlayersPanel.svelte'
  import Settings from './Settings.svelte'
  import GameOptions from './GameOptions.svelte'
  import GmPanel from './GmPanel.svelte'

  let { onLeave }: { onLeave: () => void } = $props()

  /** Six tabs at most, one row; Alt+1…6 pick them (see App). */
  const tabs = $derived<{ id: Tab; icon: string; label: string; title: string }[]>([
    { id: 'chat', icon: '💬', label: t('tab.chat'), title: t('tab.chat') },
    { id: 'journal', icon: '📖', label: t('tab.journal'), title: t('tab.journalTitle') },
    { id: 'compendium', icon: '📚', label: t('tab.compendium'), title: t('tab.compendiumTitle') },
    { id: 'tools', icon: '🧰', label: t('tab.tools'), title: t('tab.toolsTitle') },
    ...(store.isGm ? [{ id: 'table' as Tab, icon: '🛡', label: t('tab.table'), title: t('tab.tableTitle') }] : []),
    { id: 'settings', icon: '⚙', label: t('tab.settings'), title: t('tab.settingsTitle') },
  ])
  const toolSubs = $derived<{ id: ToolsSub; label: string; aria: string }[]>([
    { id: 'macros', label: `⚡ ${t('tab.macros')}`, aria: t('tab.macros') },
    { id: 'collections', label: `🎴 ${t('tab.collections')}`, aria: t('tab.collections') },
    { id: 'library', label: `🖼 ${t('tab.art')}`, aria: t('art.title') },
  ])
  const settingSubs = $derived<{ id: SettingsSub; label: string; aria: string }[]>([
    { id: 'me', label: t('tab.me'), aria: t('cmd.tab-settings') },
    { id: 'rules', label: `🎛 ${t('check.gameRules')}`, aria: t('check.gameRules') },
    { id: 'players', label: `👥 ${store.players.filter((p) => p.online).length}`, aria: t('cmd.tab-players') },
    ...(store.isGm
      ? [
          { id: 'page' as SettingsSub, label: `🗺 ${t('tab.page')}`, aria: t('tab.page') },
          { id: 'history' as SettingsSub, label: `🕘 ${t('cmd.tab-history')}`, aria: t('cmd.tab-history') },
        ]
      : []),
  ])
  // GM checklist: opening page settings or the game rules ticks those steps.
  $effect(() => {
    if (!store.isGm || ui.tab !== 'settings') return
    const flags = store.settings.onboarding ?? {}
    if (ui.settingsSub === 'page' && !flags.page_seen) store.updateSettings({ onboarding: { ...flags, page_seen: true } })
    if (ui.settingsSub === 'rules' && !flags.rules_seen) store.updateSettings({ onboarding: { ...flags, rules_seen: true } })
  })
  // A player never stays on a GM-only view.
  $effect(() => {
    if (!store.isGm && ui.tab === 'table') ui.tab = 'chat'
    if (!store.isGm && (ui.settingsSub === 'page' || ui.settingsSub === 'history')) ui.settingsSub = 'me'
  })
</script>

<aside class="sidebar">
  <nav class="tabs">
    {#each tabs as tab, i (tab.id)}
      <button class:active={ui.tab === tab.id} onclick={() => (ui.tab = tab.id)} title="{tab.title} (Alt+{i + 1})" aria-label={tab.label}>
        <span class="icon">{tab.icon}</span><span class="label">{tab.label}</span>
      </button>
    {/each}
  </nav>
  {#if ui.tab === 'tools' || ui.tab === 'settings'}
    <div class="subs" role="tablist">
      {#each ui.tab === 'tools' ? toolSubs : settingSubs as s (s.id)}
        <button role="tab" aria-selected={(ui.tab === 'tools' ? ui.toolsSub : ui.settingsSub) === s.id} aria-label={s.aria}
          class:active={(ui.tab === 'tools' ? ui.toolsSub : ui.settingsSub) === s.id}
          onclick={() => (ui.tab === 'tools' ? (ui.toolsSub = s.id as ToolsSub) : (ui.settingsSub = s.id as SettingsSub))}>{s.label}</button>
      {/each}
    </div>
  {/if}
  <div class="content">
    {#if ui.tab === 'chat'}
      <Chat />
    {:else if ui.tab === 'journal'}
      <JournalPanel />
    {:else if ui.tab === 'compendium'}
      <CompendiumPanel />
    {:else if ui.tab === 'tools'}
      {#if ui.toolsSub === 'macros'}<MacrosPanel />{:else if ui.toolsSub === 'collections'}<CollectionsPanel />{:else}<ArtLibraryPanel />{/if}
    {:else if ui.tab === 'table' && store.isGm}
      <GmPanel />
    {:else if ui.tab === 'settings'}
      {#if ui.settingsSub === 'rules'}<GameOptions />
      {:else if ui.settingsSub === 'players'}<PlayersPanel />
      {:else if ui.settingsSub === 'page' && store.isGm}<PageSettings />
      {:else if ui.settingsSub === 'history' && store.isGm}<HistoryPanel />
      {:else}<Settings {onLeave} />{/if}
    {/if}
  </div>
</aside>

<style>
  .sidebar {
    width: var(--sidebar-w);
    display: flex;
    flex-direction: column;
    background: var(--surface);
    border-left: 1px solid var(--border);
    min-height: 0;
  }
  .tabs {
    display: flex;
    padding: 4px 4px 0;
    border-bottom: 1px solid var(--border);
  }
  .tabs button {
    flex: 1;
    display: flex;
    flex-direction: column;
    align-items: center;
    gap: 1px;
    border: none;
    background: none;
    padding: 6px 2px 5px;
    cursor: pointer;
    color: var(--text-muted);
    border-bottom: 2px solid transparent;
  }
  .tabs .icon {
    font-size: 1rem;
  }
  .tabs .label {
    font-size: 0.62rem;
    letter-spacing: 0.02em;
  }
  .tabs button:hover {
    color: var(--text);
  }
  .tabs button.active {
    color: var(--text);
    border-bottom-color: var(--accent);
  }
  .subs {
    display: flex;
    flex-wrap: wrap;
    gap: 4px;
    padding: 6px 8px;
    border-bottom: 1px solid var(--border);
  }
  .subs button {
    padding: 3px 10px;
    border-radius: 999px;
    border: 1px solid var(--border);
    background: var(--surface-2);
    color: var(--text-muted);
    font-size: 0.78rem;
    cursor: pointer;
  }
  .subs button.active {
    border-color: var(--accent);
    color: var(--text);
    background: var(--surface-3);
  }
  .content {
    flex: 1;
    min-height: 0;
    display: flex;
    flex-direction: column;
    overflow-y: auto;
  }
  @media (max-width: 900px) {
    .sidebar {
      width: 280px;
    }
  }
</style>
