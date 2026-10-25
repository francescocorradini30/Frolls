<script lang="ts">
  import { onMount } from 'svelte'
  import ColorSwatches from './ColorSwatches.svelte'
  import { api, currentUser, OPEN_GAME_ID, setDevToken, signOut, type GameEntry, type User } from '../net/api'
  import { ui } from '../state/ui.svelte'
  import { PLAYER_COLORS } from '../theme'

  /** With an invite code the lobby offers to join that game. */
  let { invite = null }: { invite?: string | null } = $props()

  let loading = $state(true)
  let user = $state<User | null>(null)
  let providers = $state<Record<string, boolean>>({})
  let games = $state<GameEntry[]>([])
  let invited = $state<{ game_id: number; name: string; gm: string | null } | null>(null)
  let error = $state('')
  let notice = $state('')

  let devName = $state('')
  let newName = $state('')
  let color = $state<string>(PLAYER_COLORS[0])
  let code = $state('')
  let joinName = $state('')

  const here = $derived(invite ? `/join/${invite}` : '/')

  onMount(async () => {
    try {
      providers = await api('/api/auth/providers')
      if (invite) invited = await api<typeof invited>(`/api/invite/${invite}`).catch(() => null)
      await refresh()
    } catch (e) {
      error = (e as Error).message
    } finally {
      loading = false
    }
  })

  async function refresh() {
    user = await currentUser()
    if (user) {
      games = await api<GameEntry[]>('/api/games')
      joinName ||= user.name
    }
  }

  async function act(fn: () => Promise<void>) {
    error = ''
    notice = ''
    try {
      await fn()
    } catch (e) {
      error = (e as Error).message
    }
  }

  const devSignIn = (e: Event) =>
    act(async () => {
      e.preventDefault()
      const res = await api<{ token: string }>('/api/auth/dev', { method: 'POST', body: { name: devName.trim() } })
      setDevToken(res.token)
      await refresh()
    })

  const createGame = (e: Event) =>
    act(async () => {
      e.preventDefault()
      const res = await api<{ id: number }>('/api/games', { method: 'POST', body: { name: newName.trim(), color } })
      location.assign(`/game/${res.id}`)
    })

  const joinInvite = () =>
    act(async () => {
      const res = await api<{ game_id: number }>(`/api/invite/${invite}/join`, {
        method: 'POST',
        body: { name: joinName.trim() || undefined, color },
      })
      location.assign(`/game/${res.game_id}`)
    })

  function goToCode(e: Event) {
    e.preventDefault()
    // A whole invite link works as well as the bare code.
    const c = code.trim().split('/join/').pop()?.replace(/\/$/, '')
    if (c) location.assign(`/join/${c}`)
  }

  const inviteLink = (c: string) => `${location.origin}/join/${c}`

  const copyInvite = (g: GameEntry) =>
    act(async () => {
      await navigator.clipboard.writeText(inviteLink(g.invite_code!))
      notice = `Invite link for ${g.name} copied.`
    })

  const newInvite = (g: GameEntry) =>
    act(async () => {
      const ok = await ui.confirm(`Make a new invite link for ${g.name}? The old link stops working.`, { ok: 'New link' })
      if (!ok) return
      await api(`/api/games/${g.id}/invite`, { method: 'POST' })
      await refresh()
      notice = 'New invite link ready.'
    })

  const renameGame = (g: GameEntry) =>
    act(async () => {
      const name = (await ui.ask('New name for the game', g.name, 'Rename'))?.trim()
      if (!name || name === g.name) return
      await api(`/api/games/${g.id}`, { method: 'PATCH', body: { name } })
      await refresh()
    })

  const archiveGame = (g: GameEntry, archived: boolean) =>
    act(async () => {
      if (archived) {
        const ok = await ui.confirm(
          `Archive ${g.name}? Everything is kept and its players can still open it, but the invite link stops working.`,
          { ok: 'Archive' },
        )
        if (!ok) return
      }
      await api(`/api/games/${g.id}`, { method: 'PATCH', body: { archived } })
      await refresh()
    })

  const active = $derived(games.filter((g) => !g.archived))
  const archivedGames = $derived(games.filter((g) => g.archived))

  const deleteGame = (g: GameEntry) =>
    act(async () => {
      const ok = await ui.confirm(`Delete ${g.name} for everyone? Its pages, characters and chat are gone for good.`, {
        ok: 'Delete game',
        danger: true,
      })
      if (!ok) return
      await api(`/api/games/${g.id}`, { method: 'DELETE' })
      await refresh()
    })

  const logOut = () =>
    act(async () => {
      await signOut()
      user = null
      games = []
    })

  // A fetch, not a link: the development sign-in token is a header, not a cookie.
  const exportData = () =>
    act(async () => {
      const data = await api('/api/me/export')
      const url = URL.createObjectURL(new Blob([JSON.stringify(data, null, 2)], { type: 'application/json' }))
      const a = Object.assign(document.createElement('a'), { href: url, download: 'frolls-my-data.json' })
      a.click()
      URL.revokeObjectURL(url)
    })

  const eraseAccount = () =>
    act(async () => {
      const ok = await ui.confirm(
        'Delete your account? Games you own are deleted; in other games your player stays as "Former player". This cannot be undone.',
        { ok: 'Delete my account', danger: true },
      )
      if (!ok) return
      await api('/api/me', { method: 'DELETE' })
      setDevToken(null)
      user = null
      games = []
    })
</script>

<div class="backdrop">
  <div class="card">
    <h1 class="text-gradient">Frolls</h1>

    {#if loading}
      <p class="muted">Loading…</p>
    {:else}
      {#if invite}
        {#if invited}
          <section class="invite">
            <p>You're invited to <b>{invited.name}</b>{#if invited.gm}, run by {invited.gm}{/if}.</p>
          </section>
        {:else}
          <p class="error">This invite link is not valid any more. Ask the GM for a new one.</p>
        {/if}
      {/if}

      {#if !user}
        <p class="muted">Sign in to create games or join one.</p>
        <div class="signin">
          {#if providers.discord}
            <a class="btn primary" href={`/api/auth/discord/start?next=${encodeURIComponent(here)}`}>Sign in with Discord</a>
          {/if}
          {#if providers.google}
            <a class="btn primary" href={`/api/auth/google/start?next=${encodeURIComponent(here)}`}>Sign in with Google</a>
          {/if}
          {#if providers.dev}
            <form class="row" onsubmit={devSignIn}>
              <input bind:value={devName} maxlength="60" placeholder="Name (development sign-in)" aria-label="Development sign-in name" />
              <button class="btn" disabled={!devName.trim()}>Sign in</button>
            </form>
          {/if}
          {#if !providers.discord && !providers.google && !providers.dev}
            <p class="muted">No sign-in is set up on this server yet.</p>
          {/if}
        </div>
      {:else}
        <div class="who">
          <span>Signed in as <b>{user.name}</b></span>
          <button class="link" onclick={logOut}>Sign out</button>
        </div>

        {#if invite && invited}
          <section class="box">
            {#if games.some((g) => g.id === invited!.game_id)}
              <a class="btn primary" href={`/game/${invited.game_id}`}>Open {invited.name}</a>
            {:else}
              <label class="field">
                <span>Your name at this table</span>
                <input bind:value={joinName} maxlength="60" />
              </label>
              <div class="field">
                <span>Color</span>
                <ColorSwatches value={color} onchange={(c) => (color = c)} />
              </div>
              <button class="btn primary" onclick={joinInvite}>Join {invited.name}</button>
            {/if}
          </section>
        {/if}

        <section>
          <h2>Your games</h2>
          <ul class="games">
            {#each active as g (g.id)}
              {@render gameRow(g)}
            {/each}
          </ul>
          {#if archivedGames.length}
            <details class="archived">
              <summary>Archived ({archivedGames.length})</summary>
              <ul class="games">
                {#each archivedGames as g (g.id)}
                  {@render gameRow(g)}
                {/each}
              </ul>
            </details>
          {/if}
        </section>

        {#snippet gameRow(g: GameEntry)}
          <li>
            <a class="name" href={`/game/${g.id}`}>{g.name}</a>
            <span class="badge">{g.open ? 'Test table' : g.is_gm ? 'GM' : 'Player'}</span>
            <span class="muted count">{g.players} {g.players === 1 ? 'player' : 'players'}</span>
            {#if g.owner}
              <span class="tools">
                {#if !g.archived && g.invite_code}
                  <button class="icon" title="Copy the invite link" onclick={() => copyInvite(g)}>🔗</button>
                  <button class="icon" title="New invite link (the old one stops working)" onclick={() => newInvite(g)}>↻</button>
                {/if}
                <button class="icon" title="Rename the game" onclick={() => renameGame(g)}>✎</button>
                {#if g.archived}
                  <button class="icon" title="Restore from the archive" onclick={() => archiveGame(g, false)}>↺</button>
                {:else}
                  <button class="icon" title="Archive the game" onclick={() => archiveGame(g, true)}>📦</button>
                {/if}
                <button class="icon" title="Delete the game" onclick={() => deleteGame(g)}>🗑</button>
              </span>
            {/if}
          </li>
        {/snippet}

        <form class="box" onsubmit={createGame}>
          <h2>New game</h2>
          <input bind:value={newName} maxlength="120" placeholder="Game name, e.g. The Sunken Crypt" aria-label="New game name" />
          {#if !invite}
            <div class="field">
              <span>Your color</span>
              <ColorSwatches value={color} onchange={(c) => (color = c)} />
            </div>
          {/if}
          <button class="btn primary" disabled={!newName.trim()}>Create game</button>
        </form>

        <form class="row" onsubmit={goToCode}>
          <input bind:value={code} placeholder="Invite link or code" aria-label="Invite link or code" />
          <button class="btn" disabled={!code.trim()}>Join</button>
        </form>
      {/if}

      {#if notice}<p class="notice">{notice}</p>{/if}
      {#if error}<p class="error">{error}</p>{/if}
    {/if}

    <footer class="muted">
      <a href="/privacy">Privacy</a>
      {#if user}
        <button class="link" onclick={exportData}>Export my data</button>
        <button class="link danger" onclick={eraseAccount}>Delete account</button>
      {/if}
      <button class="link" onclick={() => (ui.creditsOpen = true)}>Credits</button>
      {#if !user && providers.dev}<a href={`/game/${OPEN_GAME_ID}`}>Open test table</a>{/if}
      <span>v{__APP_VERSION__}</span>
    </footer>
  </div>
</div>

<style>
  .backdrop {
    position: fixed;
    inset: 0;
    display: grid;
    place-items: center;
    padding: 16px;
    overflow: auto;
    background: var(--halftone) 0 0 / 6px 6px, var(--glow), var(--bg);
  }
  .card {
    width: min(520px, 100%);
    display: flex;
    flex-direction: column;
    gap: 16px;
    padding: 28px;
    background: var(--gradient-surface);
    border: 1px solid var(--border);
    border-radius: 18px;
    box-shadow:
      var(--shadow),
      0 0 0 1px color-mix(in srgb, var(--accent) 18%, transparent);
  }
  h1 {
    margin: 0;
    font-size: 2.2rem;
    letter-spacing: 0.02em;
    width: fit-content;
  }
  h2 {
    margin: 0 0 8px;
    font-size: 1rem;
  }
  p {
    margin: 0;
  }
  .signin,
  .box {
    display: flex;
    flex-direction: column;
    gap: 10px;
  }
  .box {
    padding: 14px;
    border: 1px solid var(--border);
    border-radius: 12px;
    background: var(--surface-2);
  }
  .box h2 {
    margin: 0;
  }
  .row {
    display: flex;
    gap: 8px;
  }
  .row input {
    flex: 1;
  }
  a.btn {
    text-align: center;
    text-decoration: none;
  }
  .who {
    display: flex;
    justify-content: space-between;
    align-items: center;
  }
  .games {
    list-style: none;
    margin: 0;
    padding: 0;
    display: flex;
    flex-direction: column;
    gap: 6px;
  }
  .games li {
    display: flex;
    align-items: center;
    gap: 8px;
    padding: 6px 10px;
    border-radius: 10px;
    border: 1px solid var(--border);
  }
  .games li:hover {
    border-color: var(--accent);
  }
  .name {
    flex: 1;
    color: var(--text);
    font-weight: 600;
    text-decoration: none;
  }
  .count {
    font-size: 0.75rem;
  }
  .tools {
    display: flex;
    gap: 2px;
  }
  .icon {
    background: none;
    border: none;
    cursor: pointer;
    padding: 2px 4px;
    color: var(--text);
  }
  .archived {
    margin-top: 10px;
  }
  .archived summary {
    cursor: pointer;
    font-size: 0.8rem;
    color: var(--text-muted);
    margin-bottom: 6px;
  }
  .notice {
    color: var(--success);
  }
  .error {
    color: var(--danger);
  }
  footer {
    display: flex;
    flex-wrap: wrap;
    gap: 12px;
    justify-content: space-between;
    font-size: 0.75rem;
  }
  footer a {
    color: var(--accent-3);
  }
  .link {
    background: none;
    border: none;
    padding: 0;
    color: var(--accent-3);
    cursor: pointer;
    font: inherit;
    text-decoration: underline;
  }
  .link.danger {
    color: var(--danger);
  }
</style>
