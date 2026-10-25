<script lang="ts">
  // "Get your table ready": steps that tick themselves from the game's state.
  import { store } from '../state/game.svelte'
  import { ui } from '../state/ui.svelte'

  const flags = $derived(store.settings.onboarding ?? {})
  const players = $derived(store.players.filter((p) => !p.is_gm))
  const withoutCharacter = $derived(players.filter((p) => !store.characters.some((c) => c.player_id === p.id && !c.archived)))
  const hasMap = $derived.by(() => {
    void store.objectsVersion
    return [...store.objects.values()].some((o) => o.layer === 'map')
  })
  const encounters = $derived(((store.game?.settings.encounters as unknown[]) ?? []).length)
  let copied = $state(false)

  const steps = $derived([
    { id: 'map', done: hasMap, title: 'Put a map on the page', hint: 'Drop an image on the map while the Map layer is active, or use 🖼 Upload in the toolbar.' },
    { id: 'page', done: !!flags.page_seen, title: 'Check the grid and the scale', hint: 'Page settings: grid size, cell scale, snap.', action: { label: 'Page settings', run: () => ui.openTab('settings', 'page') } },
    { id: 'players', done: players.length > 0, title: 'Invite your players', hint: 'Send them this address; each opens it, types a name and joins.', action: { label: copied ? 'Copied ✓' : 'Copy the link', run: copyLink } },
    { id: 'characters', done: players.length > 0 && withoutCharacter.length === 0, title: 'Every player has a character',
      hint: withoutCharacter.length ? `Still without one: ${withoutCharacter.map((p) => p.name).join(', ')}. They can create or claim one in the Journal.` : 'Players create them in the Journal, or you set "Played by".',
      action: { label: '+ Character', run: () => (store.wizardFor = '') } },
    { id: 'encounter', done: encounters > 0, title: 'Prepare an encounter', hint: 'Pick monsters against the party\'s XP budget and save it.', action: { label: 'Encounter builder', run: () => openEncounter() } },
    { id: 'rules', done: !!flags.rules_seen, title: 'Choose the automation and house rules', hint: 'How much Frolls does for you: attacks, saves, initiative, crits, flanking…', action: { label: 'Game rules', run: () => ui.openTab('settings', 'rules') } },
    { id: 'combat', done: !!flags.combat_started, title: 'Try a combat', hint: 'Select a few tokens and press Start combat in the turn order (Ctrl+Z undoes what you try).', action: { label: 'Turn order', run: () => (ui.trackerOpen = true) } },
  ])
  const done = $derived(steps.filter((s) => s.done).length)

  let { onEncounter }: { onEncounter: () => void } = $props()
  function openEncounter() {
    onEncounter()
  }

  async function copyLink() {
    try {
      await navigator.clipboard.writeText(location.origin)
      copied = true
    } catch {
      store.toast(`Send your players: ${location.origin}`)
    }
  }
</script>

<div class="checklist" data-testid="checklist">
  <header>
    <div class="ring" style:--p={done / steps.length}><span>{done}/{steps.length}</span></div>
    <div>
      <strong>Get your table ready</strong>
      <p class="muted">Each step ticks itself when it's done.</p>
    </div>
  </header>
  <ol>
    {#each steps as s (s.id)}
      <li class:done={s.done} data-step={s.id}>
        <span class="box">{s.done ? '✓' : ''}</span>
        <div class="txt">
          <b>{s.title}</b>
          {#if !s.done}<small class="muted">{s.hint}</small>{/if}
        </div>
        {#if !s.done && s.action}<button class="btn small" onclick={s.action.run}>{s.action.label}</button>{/if}
      </li>
    {/each}
  </ol>
  <button class="btn small hide" onclick={() => store.updateSettings({ onboarding: { ...flags, hidden: true } })}>Hide the checklist</button>
</div>

<style>
  .checklist {
    padding: 0 10px 10px;
    display: flex;
    flex-direction: column;
    gap: 10px;
  }
  header {
    display: flex;
    gap: 12px;
    align-items: center;
  }
  header p {
    margin: 2px 0 0;
    font-size: 0.8rem;
  }
  .muted {
    color: var(--text-muted);
  }
  .ring {
    width: 46px;
    height: 46px;
    border-radius: 50%;
    display: grid;
    place-items: center;
    background: conic-gradient(var(--success) calc(var(--p) * 360deg), var(--surface-3) 0);
    flex-shrink: 0;
  }
  .ring span {
    width: 36px;
    height: 36px;
    border-radius: 50%;
    background: var(--surface);
    display: grid;
    place-items: center;
    font-size: 0.75rem;
    font-weight: 700;
  }
  ol {
    list-style: none;
    margin: 0;
    padding: 0;
    display: flex;
    flex-direction: column;
    gap: 6px;
  }
  li {
    display: flex;
    gap: 8px;
    align-items: flex-start;
    padding: 6px 8px;
    border-radius: 8px;
    background: var(--surface-2);
  }
  li.done {
    opacity: 0.6;
  }
  .box {
    width: 18px;
    height: 18px;
    border-radius: 4px;
    border: 1.5px solid var(--border);
    display: grid;
    place-items: center;
    font-size: 0.75rem;
    flex-shrink: 0;
    margin-top: 1px;
  }
  .done .box {
    background: var(--success);
    border-color: var(--success);
    color: var(--accent-contrast);
  }
  .txt {
    flex: 1;
    display: flex;
    flex-direction: column;
    gap: 2px;
    font-size: 0.85rem;
  }
  .done b {
    text-decoration: line-through;
  }
  .hide {
    align-self: flex-start;
  }
</style>
