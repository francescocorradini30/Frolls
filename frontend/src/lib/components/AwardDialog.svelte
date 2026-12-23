<script lang="ts">
  import { lookup, t } from '../i18n/index.svelte'
  // GM: XP, milestone levels, coins and items for characters, in one card and one undo.
  import type { Coin, SheetItem } from '../net/protocol'
  import { store } from '../state/game.svelte'
  import { uid } from '../util/ids'
  import Dialog from './ui/Dialog.svelte'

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

<Dialog title={t('gm.award')} size="md" {onClose}>
    <div class="chips">
      {#each party as c (c.id)}
        <button class:active={chosen.includes(c.id)} onclick={() => toggle(c.id)}>{c.name}</button>
      {/each}
    </div>
    {#if advancement !== 'milestone' || xp}
      <div class="line">
      <label>{t('award.xp')} <input type="number" min="0" bind:value={xp} aria-label={t('award.xp')} /></label>
      <label class="check"><input type="checkbox" bind:checked={xpEach} /> {t('award.each')}</label>
      <span class="muted">{t('award.share', { xp: share })}</span>
      </div>
    {/if}
    <div class="line">
      <label title={advancement === 'milestone' ? t('award.levelsUnlock') : t('award.levelsMilestone')}
        >{t('award.levels')} <input type="number" min="0" max="5" bind:value={levels} aria-label={t('award.levels')} /></label
      >
      {#if advancement !== 'milestone' && levels}<span class="muted">{t('award.notMilestone')}</span>{/if}
    </div>
    <div class="line coins">
      {#each COINS as c (c)}
        <label>{lookup(`coin.${c}`) ?? c} <input type="number" min="0" bind:value={coins[c]} aria-label={c} /></label>
      {/each}
    </div>
    <span class="muted small">{t('award.coinsHint')}</span>
    <div class="line">
      <input bind:value={query} placeholder={t('award.itemPlaceholder')} aria-label={t('coll.item')}
        onkeydown={(e) => e.key === 'Enter' && search()} />
      <button class="btn small" onclick={search}>{t('common.search')}</button>
      <button class="btn small" onclick={() => query.trim() && addItem(query.trim(), null)}>{t('award.custom')}</button>
    </div>
    {#if query.trim() && store.itemResults.length}
      <div class="results">
        {#each store.itemResults.filter((r) => !r.bases).slice(0, 30) as r (r.key)}
          <button onclick={() => addItem(r.name, r.key)}>{r.name}</button>
        {/each}
      </div>
    {/if}
    <!-- Always this tall: adding an item must not move what is above. -->
    <div class="items">
      {#each items as it (it.key)}
        <div class="line item">
          <span class="iname">{it.name}</span>
          <input type="number" min="1" bind:value={it.qty} aria-label={t('award.qty')} />
          <select bind:value={it.to} aria-label={t('award.givenTo')}>
            {#each party.filter((c) => chosen.includes(c.id)) as c (c.id)}<option value={c.id}>{c.name}</option>{/each}
          </select>
          <button class="icon" aria-label={t('common.remove')} onclick={() => (items = items.filter((x) => x.key !== it.key))}>✕</button>
        </div>
      {/each}
    </div>
    <input bind:value={reason} placeholder={t('award.reasonPlaceholder')} aria-label={t('award.reason')} />
  {#snippet actions()}
    <button class="btn" onclick={onClose}>{t('common.cancel')}</button>
    <button class="btn primary" disabled={empty || !chosen.length} onclick={send}>{t('gm.award')}</button>
  {/snippet}
</Dialog>

<style>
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
  .items {
    height: 96px;
    overflow-y: auto;
    display: flex;
    flex-direction: column;
    gap: 4px;
  }
  .results {
    height: 96px;
    align-content: flex-start;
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
</style>
