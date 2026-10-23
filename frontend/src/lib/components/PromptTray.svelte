<script lang="ts">
  // Things waiting for me, derived from server state so they survive a reload: saving throws
  // of my tokens on combat cards. Never blocks: the GM can always roll the rest.
  import { store } from '../state/game.svelte'

  const ABILITY: Record<string, string> = { str: 'STR', dex: 'DEX', con: 'CON', int: 'INT', wis: 'WIS', cha: 'CHA' }

  const pending = $derived(store.pendingSaves)
  /** Mine to roll: GMs only see their own (monsters roll at once) plus a summary per card. */
  const mine = $derived(pending.filter(({ row }) => {
    const o = row.token_id ? store.objects.get(row.token_id) : undefined
    return !!o && !store.isGm && store.controls(o)
  }))
  const waitingCards = $derived.by(() => {
    if (!store.isGm) return []
    const byCard = new Map<number, { id: number; action: string; names: string[] }>()
    for (const { msg, row } of pending) {
      const entry = byCard.get(msg.id) ?? { id: msg.id, action: msg.roll?.card?.action ?? '', names: [] }
      entry.names.push(row.name)
      byCard.set(msg.id, entry)
    }
    return [...byCard.values()]
  })

  function onKey(e: KeyboardEvent) {
    const el = e.target as HTMLElement
    if (el.closest('input, textarea, select, [contenteditable="true"]') || store.targeting) return
    const last = mine.at(-1)
    if (!last || !last.row.token_id || e.ctrlKey || e.metaKey || e.altKey) return
    const mode = e.key === 'Enter' ? 'normal' : e.key === 'a' || e.key === 'A' ? 'advantage' : e.key === 'd' || e.key === 'D' ? 'disadvantage' : null
    if (!mode || (mode !== 'normal' && !e.shiftKey)) return
    e.preventDefault()
    store.rollPending(last.msg.id, last.row.token_id, mode)
  }
</script>

<svelte:window onkeydown={onKey} />

{#if mine.length || waitingCards.length}
  <div class="tray" aria-live="polite">
    {#each mine as { msg, row } (`${msg.id}:${row.token_id}`)}
      <div class="prompt panel">
        <div class="what">
          <strong>{ABILITY[row.save ?? ''] ?? ''} save · DC {row.dc}</strong>
          <span class="muted">{row.name} · {msg.roll?.card?.action}</span>
        </div>
        <div class="buttons">
          <button class="btn small" title="Disadvantage (Shift+D)" onclick={() => row.token_id && store.rollPending(msg.id, row.token_id, 'disadvantage')}>Dis</button>
          <button class="btn small primary" title="Roll (Enter)" onclick={() => row.token_id && store.rollPending(msg.id, row.token_id)}>🎲 Roll</button>
          <button class="btn small" title="Advantage (Shift+A)" onclick={() => row.token_id && store.rollPending(msg.id, row.token_id, 'advantage')}>Adv</button>
        </div>
      </div>
    {/each}
    {#each waitingCards as c (c.id)}
      <div class="prompt panel gm">
        <div class="what">
          <strong>Waiting: {c.names.join(', ')}</strong>
          <span class="muted">{c.action}</span>
        </div>
        <button class="btn small" onclick={() => store.rollRest(c.id)}>Roll the rest</button>
      </div>
    {/each}
  </div>
{/if}

<style>
  .tray {
    position: absolute;
    right: 14px;
    bottom: 120px;
    z-index: 22;
    display: flex;
    flex-direction: column;
    gap: 8px;
    width: 280px;
  }
  .prompt {
    display: flex;
    flex-direction: column;
    gap: 6px;
    padding: 10px 12px;
    border-color: color-mix(in srgb, var(--connecting) 60%, var(--border));
    box-shadow: 0 0 18px color-mix(in srgb, var(--connecting) 22%, transparent);
    animation: pop 0.25s ease-out;
  }
  .prompt.gm {
    border-color: var(--border);
    box-shadow: none;
  }
  .what {
    display: flex;
    flex-direction: column;
    gap: 2px;
  }
  .what .muted {
    font-size: 0.78rem;
  }
  .buttons {
    display: flex;
    gap: 6px;
  }
  .buttons .primary {
    flex: 1;
  }
  @keyframes pop {
    from {
      transform: translateY(8px);
      opacity: 0;
    }
  }
</style>
