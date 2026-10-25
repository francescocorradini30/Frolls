<script lang="ts">
  // Things waiting for me, derived from server state so they survive a reload: saving throws
  // of my tokens on combat cards. Never blocks: the GM can always roll the rest.
  import { store } from '../state/game.svelte'
  import { isActivation, keyIsBusy } from '../util/keys'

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

  /** GM: creatures with legendary actions left, between other creatures' turns. */
  const legendary = $derived.by(() => {
    const g = store.game
    if (!store.isGm || !g || (g.settings.round ?? 0) < 1) return []
    const current = g.turn_order[0]?.object_id
    const out = []
    for (const e of g.turn_order) {
      const o = e.object_id ? store.objects.get(e.object_id) : undefined
      const sheet = o ? store.character(o.props.represents)?.sheet : null
      if (!o || !sheet?.legendary_uses || o.id === current) continue
      const npc = (o.props.npc ?? {}) as { legendary_used?: number; lair?: boolean }
      const left = sheet.legendary_uses + (npc.lair ? 1 : 0) - (npc.legendary_used ?? 0)
      const actions = sheet.attacks.filter((a) => a.cost === 'legendary' && (a.legendary_cost ?? 1) <= left)
      if (left > 0 && actions.length) out.push({ token: o, left, max: sheet.legendary_uses + (npc.lair ? 1 : 0), actions })
    }
    return out
  })

  function legendaryAction(tokenId: string, a: (typeof legendary)[number]['actions'][number]) {
    store.setSelection([tokenId])
    store.startTargeting({
      actorId: tokenId,
      action: { kind: 'attack', id: a.id },
      label: a.name,
      multi: a.kind === 'save',
      range: { reach: a.range_normal == null ? (a.reach ?? 5) : (a.reach ?? null), normal: a.range_normal ?? null, long: a.range_long ?? null },
    })
  }

  function onKey(e: KeyboardEvent) {
    if (keyIsBusy(e) || isActivation(e) || store.targeting) return
    const last = mine.at(-1)
    if (!last || !last.row.token_id || e.ctrlKey || e.metaKey || e.altKey) return
    const mode = e.key === 'Enter' ? 'normal' : e.key === 'a' || e.key === 'A' ? 'advantage' : e.key === 'd' || e.key === 'D' ? 'disadvantage' : null
    if (!mode || (mode !== 'normal' && !e.shiftKey)) return
    // Captured before the map: Shift+D rolls with disadvantage and does not pick the draw tool.
    e.preventDefault()
    e.stopImmediatePropagation()
    store.rollPending(last.msg.id, last.row.token_id, mode)
  }
</script>

<svelte:window onkeydowncapture={onKey} />

{#if mine.length || waitingCards.length || legendary.length || store.pendingInitiative.length || store.pendingDeathSave || store.prompts.length}
  <div class="tray" aria-live="polite">
    {#each store.prompts as pr (pr.id)}
      <div class="prompt panel">
        <div class="what">
          <strong>Opportunity attack</strong>
          <span class="muted">{pr.target_name} leaves the reach of {pr.actor_name}</span>
        </div>
        <div class="buttons">
          <button class="btn small primary" onclick={() => store.acceptPrompt(pr)}>⚔ {pr.attack_name}</button>
          <button class="btn small" onclick={() => store.dismissPrompt(pr)}>Let it go</button>
        </div>
      </div>
    {/each}
    {#each store.pendingInitiative as e (e.id)}
      <div class="prompt panel">
        <div class="what">
          <strong>Roll initiative</strong>
          <span class="muted">{e.name}{e.surprised ? ' · surprised (disadvantage)' : ''}</span>
        </div>
        <div class="buttons">
          <button class="btn small primary" onclick={() => e.object_id && store.rollInitiativeFor(e.object_id)}>🎲 Roll</button>
          <button class="btn small" onclick={() => e.object_id && store.rollInitiativeFor(e.object_id, 'advantage')}>Adv</button>
        </div>
      </div>
    {/each}
    {#if store.pendingDeathSave}
      {@const d = store.pendingDeathSave}
      <div class="prompt panel death">
        <div class="what">
          <strong>Death saving throw</strong>
          <span class="muted">{d.entry.name} is dying</span>
        </div>
        <button class="btn small primary" onclick={() => store.sheetRoll(d.characterId, 'death_save')}>🎲 Roll death save</button>
      </div>
    {/if}
    {#each mine as { msg, row } (`${msg.id}:${row.token_id}`)}
      <div class="prompt panel">
        <div class="what">
          {#if msg.roll?.card?.kind === 'check'}
            <strong>{msg.roll.card.action}{row.dc ? ` · DC ${row.dc}` : ''}</strong>
            <span class="muted">{row.name} · asked by the GM</span>
          {:else}
            <strong>{ABILITY[row.save ?? ''] ?? ''} save · DC {row.dc}</strong>
            <span class="muted">{row.name} · {msg.roll?.card?.action}</span>
          {/if}
        </div>
        <div class="buttons">
          <button class="btn small" title="Disadvantage (Shift+D)" onclick={() => row.token_id && store.rollPending(msg.id, row.token_id, 'disadvantage')}>Dis</button>
          <button class="btn small primary" title="Roll (Enter)" onclick={() => row.token_id && store.rollPending(msg.id, row.token_id)}>🎲 Roll</button>
          <button class="btn small" title="Advantage (Shift+A)" onclick={() => row.token_id && store.rollPending(msg.id, row.token_id, 'advantage')}>Adv</button>
        </div>
      </div>
    {/each}
    {#each legendary as l (l.token.id)}
      <div class="prompt panel gm">
        <div class="what">
          <strong>{l.token.props.name || 'Token'} {'◆'.repeat(l.left)}{'◇'.repeat(Math.max(0, l.max - l.left))}</strong>
          <span class="muted">Legendary actions, after another creature's turn</span>
        </div>
        <div class="buttons wrap">
          {#each l.actions as a (a.id)}
            <button class="btn small" onclick={() => legendaryAction(l.token.id, a)}>{a.name}{(a.legendary_cost ?? 1) > 1 ? ` ×${a.legendary_cost}` : ''}</button>
          {/each}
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
  .prompt.death {
    border-color: var(--danger);
    box-shadow: 0 0 18px color-mix(in srgb, var(--danger) 25%, transparent);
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
  .buttons.wrap {
    flex-wrap: wrap;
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
