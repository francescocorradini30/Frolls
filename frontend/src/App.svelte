<script lang="ts">
  import { t } from './lib/i18n/index.svelte'
  import CharacterSheet from './lib/components/CharacterSheet.svelte'
  import CharacterWizard from './lib/components/CharacterWizard.svelte'
  import JoinDialog from './lib/components/JoinDialog.svelte'
  import Lobby from './lib/components/Lobby.svelte'
  import Privacy from './lib/components/Privacy.svelte'
  import { api, currentUser, OPEN_GAME_ID, parseRoute, type GameEntry } from './lib/net/api'
  import { PLAYER_COLORS } from './lib/theme'
  import MapView from './lib/components/MapView.svelte'
  import QueryDialog from './lib/components/QueryDialog.svelte'
  import EffectDialog from './lib/components/EffectDialog.svelte'
  import Sidebar from './lib/components/Sidebar.svelte'
  import Toasts from './lib/components/Toasts.svelte'
  import ShowOverlay from './lib/components/ShowOverlay.svelte'
  import ModeBanner from './lib/components/ModeBanner.svelte'
  import ShortcutsOverlay from './lib/components/ShortcutsOverlay.svelte'
  import CommandPalette from './lib/components/CommandPalette.svelte'
  import Credits from './lib/components/Credits.svelte'
  import ConfirmHost from './lib/components/ui/ConfirmHost.svelte'
  import Toolbar from './lib/components/Toolbar.svelte'
  import TopBar from './lib/components/TopBar.svelte'
  import TurnTracker from './lib/components/TurnTracker.svelte'
  import RollRequest from './lib/components/RollRequest.svelte'
  import AwardDialog from './lib/components/AwardDialog.svelte'
  import HandoutDialog from './lib/components/HandoutDialog.svelte'
  import RulesEditor from './lib/components/RulesEditor.svelte'
  import { ui, type Tab } from './lib/state/ui.svelte'
  import { store } from './lib/state/game.svelte'
  import { keyIsBusy } from './lib/util/keys'
  import { clearIdentity, loadIdentity, saveIdentity, type Identity } from './lib/state/identity'

  const route = parseRoute(location.pathname)
  const gameId = route.kind === 'game' ? route.id : null
  // The open test table lets each tab pick a name; other games take the player from the account.
  const openTable = gameId === OPEN_GAME_ID
  let identity = $state<Identity | null>(openTable ? loadIdentity() : null)
  let blocked = $state('')
  let zoom = $state(1)
  let map: MapView | undefined = $state()
  const openCharacter = $derived(store.character(store.openCharacterId))
  const openHandout = $derived(store.handouts.find((h) => h.id === store.openHandoutId))

  if (gameId !== null && !openTable) void sitDown(gameId)

  async function sitDown(id: number) {
    try {
      const user = await currentUser()
      if (!user) return (blocked = t('app.signIn'))
      const games = await api<GameEntry[]>('/api/games')
      if (!games.some((g) => g.id === id)) return (blocked = t('app.notInGame'))
      // The server sends the real player (name, color, role) in its welcome.
      identity = { id: user.id, name: user.name, color: PLAYER_COLORS[0], is_gm: false }
    } catch (e) {
      blocked = (e as Error).message
    }
  }

  $effect(() => {
    if (identity && gameId !== null) store.connect(identity, gameId)
    return () => store.disconnect()
  })

  // Open the tracker for the GM when combat starts (players follow the initiative ribbon).
  let lastTurnCount = 0
  $effect(() => {
    const n = store.game?.turn_order.length ?? 0
    if (n > 0 && lastTurnCount === 0 && store.isGm) ui.trackerOpen = true
    const flags = store.settings.onboarding ?? {}
    if (store.isGm && (store.game?.settings.round ?? 0) > 0 && !flags.combat_started)
      store.updateSettings({ onboarding: { ...flags, combat_started: true } })
    lastTurnCount = n
  })

  function join(id: Identity) {
    saveIdentity(id)
    identity = id
  }

  function blockBrowserMenu(e: MouseEvent) {
    const el = e.target as HTMLElement
    if (el.closest('input, textarea, [contenteditable="true"], .sidebar')) return
    e.preventDefault()
  }

  /** Global shortcuts (listed in lib/commands.ts): G, Shift+G, Shift+Z, Ctrl+Shift+P, Alt+1…6, ?, Ctrl+K. */
  function onKeyDown(e: KeyboardEvent) {
    if (e.key.toLowerCase() === 'k' && (e.ctrlKey || e.metaKey) && !e.shiftKey) {
      e.preventDefault()
      ui.paletteOpen = !ui.paletteOpen
      return
    }
    if (e.altKey && !e.ctrlKey && /^Digit[1-6]$/.test(e.code)) {
      const tabs: Tab[] = ['chat', 'journal', 'compendium', 'tools', ...(store.isGm ? (['table'] as Tab[]) : []), 'settings']
      const tab = tabs[Number(e.code.slice(5)) - 1]
      if (tab) {
        e.preventDefault()
        ui.openTab(tab)
      }
      return
    }
    if (e.key === '?' && !keyIsBusy(e)) {
      ui.shortcutsOpen = !ui.shortcutsOpen
      return
    }
    if (e.code === 'KeyP' && e.shiftKey && (e.ctrlKey || e.metaKey) && store.isGm) {
      e.preventDefault()
      store.send({ type: 'game.pause', paused: !store.paused })
      return
    }
    if (e.code === 'KeyZ' && e.shiftKey && !e.ctrlKey && !e.metaKey && store.isGm) {
      if (keyIsBusy(e)) return
      const o = store.selection.length === 1 ? store.objects.get(store.selection[0]) : undefined
      if (o?.props.image) store.showToPlayers({ image: o.props.image, title: o.props.name ?? '' })
      return
    }
    if ((e.key !== 'g' && e.key !== 'G') || e.ctrlKey || e.metaKey || e.altKey || !store.isGm) return
    if (keyIsBusy(e)) return
    if (e.shiftKey) {
      // Shift+G: request a roll from the selected tokens.
      const ids = store.selection.filter((id) => store.objects.get(id)?.kind === 'token')
      if (ids.length) store.rollRequestFor = ids
      return
    }
    ui.toggleTable()
  }

  function leave() {
    if (!openTable) return location.assign('/')
    clearIdentity()
    identity = null
  }
</script>

<svelte:window onkeydown={onKeyDown} />

{#if route.kind === 'lobby' || route.kind === 'join'}
  <Lobby invite={route.kind === 'join' ? route.code : null} />
{:else if route.kind === 'privacy'}
  <Privacy />
{:else if blocked || store.gone}
  <div class="blocked">
    <p>{store.gone ? t('app.gone') : blocked}</p>
    <a class="btn primary" href="/">{t('app.toLobby')}</a>
  </div>
{:else if !identity}
  {#if openTable}<JoinDialog onJoin={join} />{/if}
{:else}
  <div class="app">
    <TopBar onPageSettings={() => ui.openTab('settings', 'page')} />
    <!-- The browser menu never opens over the map or the toolbar: right click is ours there.
         Text fields keep it (paste, spelling); the sidebar keeps it too. -->
    <div class="main" role="presentation" oncontextmenu={blockBrowserMenu}>
      <Toolbar
        {zoom}
        onZoom={(f) => map?.zoomBy(f)}
        onFit={() => map?.fit()}
        onAddToken={() => map?.addToken()}
        onUploadImage={() => map?.uploadAndPlace()}
      />
      <MapView bind:this={map} bind:zoom onOpenTracker={() => (ui.trackerOpen = true)} />
      <Sidebar onLeave={leave} />
    </div>
  </div>
  {#if ui.trackerOpen}
    <TurnTracker onClose={() => (ui.trackerOpen = false)} />
  {/if}
  {#if openCharacter}
    {#key openCharacter.id}
      <CharacterSheet character={openCharacter} onClose={() => (store.openCharacterId = null)} />
    {/key}
  {/if}
  {#if store.wizardFor !== null}
    {#key store.wizardFor}
      <CharacterWizard character={store.wizardFor ? (store.character(store.wizardFor) ?? null) : null}
        onClose={() => { store.wizardFor = null; store.buildPreview = null }} />
    {/key}
  {/if}
  {#if store.effectTargets}
    <EffectDialog targets={store.effectTargets} onClose={() => (store.effectTargets = null)} />
  {/if}
  {#if store.rollRequestFor}
    <RollRequest tokenIds={store.rollRequestFor} onClose={() => (store.rollRequestFor = null)} />
  {/if}
  {#if openHandout}
    {#key openHandout.id}
      <HandoutDialog handout={openHandout} onClose={() => (store.openHandoutId = null)} />
    {/key}
  {/if}
  {#if store.rulesEditor}
    <RulesEditor kind={store.rulesEditor.kind} entryKey={store.rulesEditor.key} onClose={() => (store.rulesEditor = null)} />
  {/if}
  {#if store.awardFor}
    <AwardDialog characterIds={store.awardFor.characterIds} xp={store.awardFor.xp} onClose={() => (store.awardFor = null)} />
  {/if}
  {#if store.queryPrompt}
    {#key store.queryPrompt}
      <QueryDialog pending={store.queryPrompt} />
    {/key}
  {/if}
  <ModeBanner />
  {#if ui.shortcutsOpen}<ShortcutsOverlay />{/if}
  {#if ui.paletteOpen}<CommandPalette />{/if}
  <ShowOverlay />
  <Toasts />
{/if}
<ConfirmHost />
{#if ui.creditsOpen}<Credits />{/if}

<style>
  .blocked {
    position: fixed;
    inset: 0;
    display: grid;
    place-content: center;
    gap: 16px;
    text-align: center;
    background: var(--halftone) 0 0 / 6px 6px, var(--glow), var(--bg);
  }
  .blocked a {
    text-decoration: none;
  }
  .app {
    display: flex;
    flex-direction: column;
    height: 100%;
  }
  .main {
    flex: 1;
    display: flex;
    min-height: 0;
  }
</style>
