<script lang="ts">
  // GM: XP, milestone levels, coins and items for characters, in one card and one undo.
  import type { Coin, SheetItem } from '../net/protocol'
  import { store } from '../state/game.svelte'
  import { uid } from '../util/ids'

  let { characterIds, xp: startXp, onClose }: { characterIds: string[]; xp: number; onClose: () => void } = $props()

  const COINS: Coin[] = ['cp', 'sp', 'ep', 'gp', 'pp']
  const party = $derived(store.characters.filter((c) => c.player_id && !c.archived && c.sheet))
  // svelte-ignore state_referenced_locally
  let chosen = $state<string[]>(characterIds.length ? [...characterIds] : [])
  // svelte-ignore state_referenced_locally
  let xp = $state(startXp)
  let xpEach = $state(false)
  let levels = $state(0)
  let coins = $state<Record<Coin, number>>({ cp: 0, sp: 0, ep: 0, gp: 0, pp: 0 })
  let reason = $state('')
  let items = $state<{ key: string; name: string; ref: string | null; to: string; qty: number }[]>([])
  let query = $state('')

  $effect(() => {
    if (!chosen.length && party.length) chosen = party.map((c) => c.id)
  })

  const n = $derived(Math.max(1, chosen.length))
  const share = $derived(xpEach ? xp : Math.floor(xp / n))
  const advancement = $derived(store.option<string>('advancement'))

  function toggle(id: string) {
    chosen = chosen.includes(id) ? chosen.filter((c) => c !== id) : [...chosen, id]
  }

  function search() {
    if (query.trim()) store.searchItems(query, null, null)
  }

  function addItem(name: string, ref: string | null) {
    items = [...items, { key: uid(), name, ref, to: chosen[0] ?? '', qty: 1 }]
  }

  function custom(name: string): SheetItem {
    return {
      id: uid(), ref: '', name, kind: 'gear', qty: 1, weight: 0, equipped: false, attuned: false,
      requires_attunement: false, rarity: '', proficient: null, weapon: null, armor: null, bonus_hit: 0,
      bonus_dmg: 0, bonus_ac: 0, bonus_save: 0, charges: null, use: null, notes: '',
    }
  }

  const empty = $derived(!xp && !levels && COINS.every((c) => !coins[c]) && !items.length)

  function send() {
    if (!chosen.length || empty) return
    store.send({
      type: 'party.award',
      character_ids: chosen,
      xp: Math.max(0, Math.round(xp || 0)),
      xp_each: xpEach,
      levels,
      coins: Object.fromEntries(COINS.filter((c) => coins[c] > 0).map((c) => [c, Math.round(coins[c])])),
      items: items
        .filter((i) => chosen.includes(i.to))
        .map((i) => ({ character_id: i.to, qty: i.qty, ref: i.ref, item: i.ref ? null : custom(i.name) })),
      reason: reason.trim(),
    })
    onClose()
  }
</script>

<div class="backdrop" role="presentation" onclick={(e) => e.target === e.currentTarget && onClose()}>
  <div class="dialog panel" role="dialog" aria-label="Award" tabindex="-1" onkeydown={(e) => e.key === 'Escape' && onClose()}>
    <h3>Award</h3>
    <div class="chips">
      {#each party as c (c.id)}
        <button class:active={chosen.includes(c.id)} onclick={() => toggle(c.id)}>{c.name}</button>
      {/each}
    </div>
    <div class="line">
      <label>XP <input type="number" min="0" bind:value={xp} aria-label="XP" /></label>
      <label class="check"><input type="checkbox" bind:checked={xpEach} /> each</label>
      <span class="muted">{share} XP each</span>
    </div>
    <div class="line">
      <label title={advancement === 'milestone' ? 'Unlocks Level up' : 'Used when advancement is by milestones'}
        >Levels <input type="number" min="0" max="5" bind:value={levels} aria-label="Levels" /></label
      >
      {#if advancement !== 'milestone' && levels}<span class="muted">Advancement is not by milestones</span>{/if}
    </div>
    <div class="line coins">
      {#each COINS as c (c)}
        <label>{c} <input type="number" min="0" bind:value={coins[c]} aria-label={c} /></label>
      {/each}
    </div>
    <span class="muted small">Coins are split evenly; the rest goes to the first.</span>
    <div class="line">
      <input bind:value={query} placeholder="Item: search or type a name" aria-label="Item"
        onkeydown={(e) => e.key === 'Enter' && search()} />
      <button class="btn small" onclick={search}>Search</button>
      <button class="btn small" onclick={() => query.trim() && addItem(query.trim(), null)}>+ Custom</button>
    </div>
    {#if query.trim() && store.itemResults.length}
      <div class="results">
        {#each store.itemResults.filter((r) => !r.bases).slice(0, 30) as r (r.key)}
          <button onclick={() => addItem(r.name, r.key)}>{r.name}</button>
        {/each}
      </div>
    {/if}
    {#each items as it (it.key)}
      <div class="line item">
        <span class="iname">{it.name}</span>
        <input type="number" min="1" bind:value={it.qty} aria-label="Quantity" />
        <select bind:value={it.to} aria-label="Given to">
          {#each party.filter((c) => chosen.includes(c.id)) as c (c.id)}<option value={c.id}>{c.name}</option>{/each}
        </select>
        <button class="icon" aria-label="Remove" onclick={() => (items = items.filter((x) => x.key !== it.key))}>✕</button>
      </div>
    {/each}
    <input bind:value={reason} placeholder="Reason (optional)" aria-label="Reason" />
    <div class="buttons">
      <button class="btn" onclick={onClose}>Cancel</button>
      <button class="btn primary" disabled={empty || !chosen.length} onclick={send}>Award</button>
    </div>
  </div>
</div>

<style>
  .backdrop {
    position: fixed;
    inset: 0;
    background: var(--backdrop);
    display: grid;
    place-items: center;
    z-index: 60;
  }
  .dialog {
    width: 420px;
    max-height: 90vh;
    overflow-y: auto;
    padding: 16px;
    display: flex;
    flex-direction: column;
    gap: 10px;
    background: var(--gradient-surface);
    border-radius: var(--radius);
    box-shadow: var(--shadow);
  }
  h3 {
    margin: 0;
    font-size: 1rem;
  }
  .muted {
    color: var(--text-muted);
    font-size: 0.8rem;
  }
  .small {
    margin-top: -6px;
  }
  .chips,
  .results {
    display: flex;
    flex-wrap: wrap;
    gap: 4px;
  }
  .results {
    max-height: 120px;
    overflow-y: auto;
  }
  .chips button,
  .results button {
    padding: 3px 8px;
    border-radius: 999px;
    border: 1px solid var(--border);
    background: var(--surface-2);
    color: var(--text-muted);
    font-size: 0.8rem;
  }
  .chips button.active {
    border-color: var(--accent);
    color: var(--text);
    background: var(--surface-3);
  }
  .line {
    display: flex;
    align-items: center;
    gap: 8px;
    font-size: 0.85rem;
  }
  .line label {
    display: flex;
    align-items: center;
    gap: 4px;
  }
  .line input[type='number'] {
    width: 70px;
  }
  .coins input[type='number'] {
    width: 52px;
  }
  .line > input:not([type]) {
    flex: 1;
  }
  .item .iname {
    flex: 1;
  }
  .item input[type='number'] {
    width: 48px;
  }
  .icon {
    background: none;
    border: none;
    color: var(--text-muted);
  }
  .buttons {
    display: flex;
    justify-content: flex-end;
    gap: 6px;
  }
</style>
