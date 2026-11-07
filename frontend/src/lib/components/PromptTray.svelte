<script lang="ts">
  // Things waiting for me, derived from server state so they survive a reload: saving throws
  // of my tokens on combat cards. Never blocks: the GM can always roll the rest.
  import { store } from '../state/game.svelte'
  import { isActivation, keyIsBusy } from '../util/keys'
  import { abilityShort, t } from '../i18n/index.svelte'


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

{#if mine.length || waitingCards.length || legendary.length || store.pendingInitiative.length || store.pendingDeathSave || store.prompts.length || store.pendingReactions.length}
  <div class="tray" aria-live="polite">
    {#each store.pendingReactions as { msg, row, index, option } (`${msg.id}:${index}:${option.id}`)}
      {@const card = msg.roll?.card}
      {@const who = store.objects.get(option.by ?? '')?.props.name ?? ''}
      <div class="prompt panel">
        <div class="what">
          <strong>{t('prompt.reaction', { name: who })}</strong>
          <span class="muted">{!row
            ? option.on === 'disengage'
              ? t('prompt.reactDisengage', { actor: card?.actor_name ?? '' })
              : t('prompt.reactCast', { actor: card?.actor_name ?? '', action: card?.action ?? '' })
            : option.on === 'damaged'
              ? t('prompt.reactDamaged', { actor: card?.actor_name ?? '', target: row.name })
              : t('prompt.reactHit', { actor: card?.actor_name ?? '', target: row.name, action: row.attack ?? card?.action ?? '' })}</span>
        </div>
        <div class="buttons">
          {#each option.slots?.length ? option.slots : [undefined] as slot (slot ?? 0)}
            <button class="btn small primary" onclick={() => store.useReaction(msg.id, row, index, option, slot)}
              >⟲ {slot && option.slots && option.slots.length > 1 ? t('card.castOnHit', { name: option.name, slot }) : option.name}</button
            >
          {/each}
          <button class="btn small" onclick={() => store.dismissReaction(msg.id, index, option.id)}>{t('prompt.letGo')}</button>
        </div>
      </div>
    {/each}
    {#each store.prompts as pr (pr.id)}
      <div class="prompt panel">
        <div class="what">
          <strong>{t('prompt.opportunity')}</strong>
          <span class="muted">{t('prompt.leavesReach', { target: pr.target_name, actor: pr.actor_name })}</span>
        </div>
        <div class="buttons">
          <button class="btn small primary" onclick={() => store.acceptPrompt(pr)}>⚔ {pr.attack_name}</button>
          <button class="btn small" onclick={() => store.dismissPrompt(pr)}>{t('prompt.letGo')}</button>
        </div>
      </div>
    {/each}
    {#each store.pendingInitiative as e (e.id)}
      <div class="prompt panel">
        <div class="what">
          <strong>{t('prompt.initiative')}</strong>
          <span class="muted">{e.surprised ? t('prompt.surprised', { name: e.name }) : e.name}</span>
        </div>
        <div class="buttons">
          <button class="btn small primary" onclick={() => e.object_id && store.rollInitiativeFor(e.object_id)}>🎲 {t('prompt.roll')}</button>
          <button class="btn small" onclick={() => e.object_id && store.rollInitiativeFor(e.object_id, 'advantage')}>{t('prompt.adv')}</button>
        </div>
      </div>
    {/each}
    {#if store.pendingDeathSave}
      {@const d = store.pendingDeathSave}
      <div class="prompt panel death">
        <div class="what">
          <strong>{t('prompt.deathSave')}</strong>
          <span class="muted">{t('prompt.dying', { name: d.entry.name })}</span>
        </div>
        <button class="btn small primary" onclick={() => store.sheetRoll(d.characterId, 'death_save')}>🎲 {t('prompt.rollDeathSave')}</button>
      </div>
    {/if}
    {#each mine as { msg, row } (`${msg.id}:${row.token_id}`)}
      <div class="prompt panel">
        <div class="what">
          {#if msg.roll?.card?.kind === 'check'}
            <strong>{row.dc ? t('prompt.checkDc', { action: msg.roll.card.action, dc: row.dc }) : msg.roll.card.action}</strong>
            <span class="muted">{t('prompt.askedByGm', { name: row.name })}</span>
          {:else}
            <strong>{t('prompt.saveDc', { ability: abilityShort(row.save ?? ''), dc: row.dc ?? 0 })}</strong>
            <span class="muted">{row.name} · {msg.roll?.card?.action}</span>
          {/if}
        </div>
        <div class="buttons">
          <button class="btn small" title={t('prompt.disTitle')} onclick={() => row.token_id && store.rollPending(msg.id, row.token_id, 'disadvantage')}>{t('prompt.dis')}</button>
          <button class="btn small primary" title={t('prompt.rollTitle')} onclick={() => row.token_id && store.rollPending(msg.id, row.token_id)}>🎲 {t('prompt.roll')}</button>
          <button class="btn small" title={t('prompt.advTitle')} onclick={() => row.token_id && store.rollPending(msg.id, row.token_id, 'advantage')}>{t('prompt.adv')}</button>
        </div>
      </div>
    {/each}
    {#each legendary as l (l.token.id)}
      <div class="prompt panel gm">
        <div class="what">
          <strong>{l.token.props.name || t('prompt.token')} {'◆'.repeat(l.left)}{'◇'.repeat(Math.max(0, l.max - l.left))}</strong>
          <span class="muted">{t('prompt.legendary')}</span>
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
          <strong>{t('prompt.waiting', { names: c.names.join(', ') })}</strong>
          <span class="muted">{c.action}</span>
        </div>
        <button class="btn small" onclick={() => store.rollRest(c.id)}>{t('prompt.rollRest')}</button>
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
