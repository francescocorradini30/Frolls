<script lang="ts">
  import { t } from '../i18n/index.svelte'
  // "Get your table ready": steps that tick themselves from the game's state.
  import { store } from '../state/game.svelte'
  import { ui } from '../state/ui.svelte'
  import { api, OPEN_GAME_ID, type GameEntry } from '../net/api'
  import { copyText } from '../util/clipboard'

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
    { id: 'map', done: hasMap, title: t('check.map'), hint: t('check.mapHint') },
    { id: 'page', done: !!flags.page_seen, title: t('check.page'), hint: t('check.pageHint'), action: { label: t('top.pageSettings'), run: () => ui.openTab('settings', 'page') } },
    { id: 'players', done: players.length > 0, title: t('check.players'), hint: t('check.playersHint'), action: { label: copied ? t('check.copied') : t('check.copyLink'), run: copyLink } },
    { id: 'characters', done: players.length > 0 && withoutCharacter.length === 0, title: t('check.characters'),
      hint: withoutCharacter.length ? t('check.charactersMissing', { names: withoutCharacter.map((p) => p.name).join(', ') }) : t('check.charactersHint'),
      action: { label: t('check.newCharacter'), run: () => (store.wizardFor = '') } },
    { id: 'encounter', done: encounters > 0, title: t('check.encounter'), hint: t('check.encounterHint'), action: { label: t('check.encounterBuilder'), run: () => openEncounter() } },
    { id: 'rules', done: !!flags.rules_seen, title: t('check.rules'), hint: t('check.rulesHint'), action: { label: t('check.gameRules'), run: () => ui.openTab('settings', 'rules') } },
    { id: 'combat', done: !!flags.combat_started, title: t('check.combat'), hint: t('check.combatHint'), action: { label: t('top.turnOrder'), run: () => (ui.trackerOpen = true) } },
  ])
  const done = $derived(steps.filter((s) => s.done).length)

  let { onEncounter }: { onEncounter: () => void } = $props()
  function openEncounter() {
    onEncounter()
  }

  /** The game's invite link (the open test table: its address). */
  async function gameLink(): Promise<string> {
    if (store.gameId === OPEN_GAME_ID) return location.href
    try {
      const game = (await api<GameEntry[]>('/api/games')).find((g) => g.id === store.gameId)
      if (game?.invite_code) return `${location.origin}/join/${game.invite_code}`
    } catch {
      /* not signed in as the owner: the game's address */
    }
    return location.href
  }

  async function copyLink() {
    const url = await gameLink()
    if (await copyText(url)) {
      copied = true
      store.toast(t('check.copiedLink', { url }), 'success')
    } else store.toast(t('check.sendPlayers', { url }))
  }
</script>

<div class="checklist" data-testid="checklist">
  <header>
    <div class="ring" style:--p={done / steps.length}><span>{done}/{steps.length}</span></div>
    <div>
      <strong>{t('check.title')}</strong>
      <p class="muted">{t('check.subtitle')}</p>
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
  <button class="btn small hide" onclick={() => store.updateSettings({ onboarding: { ...flags, hidden: true } })}>{t('check.hide')}</button>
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
