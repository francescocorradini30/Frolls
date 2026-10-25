<script lang="ts">
  import { t } from '../i18n/index.svelte'
  import { onMount } from 'svelte'
  import { lastIdentity, newIdentity, type Identity } from '../state/identity'
  import { ui } from '../state/ui.svelte'
  import { PLAYER_COLORS } from '../theme'
  import ColorSwatches from './ColorSwatches.svelte'

  let { onJoin }: { onJoin: (identity: Identity) => void } = $props()

  interface Known {
    id: string
    name: string
    color: string
    is_gm: boolean
    online: boolean
  }

  const last = lastIdentity()
  let name = $state('')
  let color = $state<string>(PLAYER_COLORS[Math.floor(Math.random() * PLAYER_COLORS.length)])
  let isGm = $state(false)
  let known = $state<Known[]>([])
  /** Players who can come back (offline), and the GM already at the table. */
  const offline = $derived(known.filter((p) => !p.online && p.id !== last?.id))
  const gmOnline = $derived(known.find((p) => p.is_gm && p.online))

  onMount(async () => {
    try {
      const res = await fetch('/api/players')
      if (res.ok) known = await res.json()
    } catch {
      /* the list is a convenience: joining works without it */
    }
  })

  function submit(e: SubmitEvent) {
    e.preventDefault()
    const trimmed = name.trim()
    if (!trimmed) return
    onJoin(newIdentity(trimmed, color, isGm))
  }

  function rejoin(p: { id: string; name: string; color: string; is_gm: boolean }) {
    onJoin({ id: p.id, name: p.name, color: p.color, is_gm: p.is_gm })
  }
</script>

<div class="backdrop">
  <form class="card" onsubmit={submit}>
    <h1 class="text-gradient">Frolls</h1>
    <p class="muted">{t('join.intro')}</p>

    {#if last}
      <button type="button" class="btn primary continue" onclick={() => rejoin(last)}>
        {t('join.continueAs')} <i style:background={last.color}></i> {last.name} ({last.is_gm ? 'GM' : t('join.player')})
      </button>
    {/if}
    {#if offline.length}
      <div class="field">
        <span>{t('join.rejoinAs')}</span>
        <div class="chips">
          {#each offline as p (p.id)}
            <button type="button" class="chip" onclick={() => rejoin(p)} title={t('join.rejoinTitle')}>
              <i style:background={p.color}></i>{p.name}{p.is_gm ? ' (GM)' : ''}
            </button>
          {/each}
        </div>
      </div>
    {/if}
    {#if last || offline.length}<div class="or muted">{t('join.orNew')}</div>{/if}

    <label class="field">
      <span>{t('common.name')}</span>
      <!-- svelte-ignore a11y_autofocus -->
      <input bind:value={name} maxlength="60" placeholder={t('join.namePlaceholder')} autofocus={!last} />
    </label>

    <div class="field">
      <span>{t('settings.color')}</span>
      <ColorSwatches value={color} onchange={(c) => (color = c)} />
    </div>

    <div class="field">
      <span>{t('join.role')}</span>
      <div class="segmented">
        <button type="button" class:active={!isGm} onclick={() => (isGm = false)}>{t('join.player')}</button>
        <button type="button" class:active={isGm} onclick={() => (isGm = true)}>{t('join.gm')}</button>
      </div>
      {#if gmOnline}<small class="muted">{t('join.gmOnline', { name: gmOnline.name })}</small>{/if}
    </div>

    <button class="btn primary" type="submit" disabled={!name.trim()}>{t('join.join')}</button>
    <footer class="muted">
      <button type="button" class="link" onclick={() => (ui.creditsOpen = true)}>{t('join.credits')}</button>
      <span>v{__APP_VERSION__}</span>
    </footer>
  </form>
</div>

<style>
  .backdrop {
    position: fixed;
    inset: 0;
    display: grid;
    place-items: center;
    padding: 16px;
    background: var(--halftone) 0 0 / 6px 6px, var(--glow), var(--bg);
  }
  .card {
    width: min(420px, 100%);
    display: flex;
    flex-direction: column;
    gap: 18px;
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
  p {
    margin: -8px 0 0;
  }
  i {
    display: inline-block;
    width: 10px;
    height: 10px;
    border-radius: 50%;
    margin: 0 4px;
  }
  .chips {
    display: flex;
    flex-wrap: wrap;
    gap: 6px;
  }
  .chip {
    display: flex;
    align-items: center;
    padding: 3px 10px 3px 6px;
    border-radius: 999px;
    border: 1px solid var(--border);
    background: var(--surface-2);
    color: var(--text);
    cursor: pointer;
  }
  .chip:hover {
    border-color: var(--accent);
  }
  .or {
    text-align: center;
    font-size: 0.8rem;
    margin: -6px 0;
  }
  footer {
    display: flex;
    justify-content: space-between;
    font-size: 0.75rem;
    margin-top: -6px;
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
</style>
