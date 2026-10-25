<script lang="ts">
  import CharacterSheet from './lib/components/CharacterSheet.svelte'
  import CharacterWizard from './lib/components/CharacterWizard.svelte'
  import JoinDialog from './lib/components/JoinDialog.svelte'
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
  import { ui, type Tab } from './lib/state/ui.svelte'
  import { store } from './lib/state/game.svelte'
  import { keyIsBusy } from './lib/util/keys'
  import { clearIdentity, loadIdentity, saveIdentity, type Identity } from './lib/state/identity'

  let identity = $state<Identity | null>(loadIdentity())
  let zoom = $state(1)
  let map: MapView | undefined = $state()
  const openCharacter = $derived(store.character(store.openCharacterId))
  const openHandout = $derived(store.handouts.find((h) => h.id === store.openHandoutId))

  $effect(() => {
    if (identity) store.connect(identity)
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
      const t = tabs[Number(e.code.slice(5)) - 1]
      if (t) {
        e.preventDefault()
        ui.openTab(t)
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
    clearIdentity()
    identity = null
  }
</script>

<svelte:window onkeydown={onKeyDown} />

{#if !identity}
  <JoinDialog onJoin={join} />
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
  <ConfirmHost />
  <Toasts />
{/if}
{#if ui.creditsOpen}<Credits />{/if}

<style>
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
