<script lang="ts">
  import { t } from '../i18n/index.svelte'
  import type { Card, Deck, RollableTable, TableItem } from '../net/protocol'
  import { store } from '../state/game.svelte'
  import { baseName, pickFile, pickFiles, uploadImage } from '../util/upload'

  // --- Rollable tables ---
  const tables = $derived([...store.tables].sort((a, b) => a.name.localeCompare(b.name)))
  // Table being edited: a draft, saved with one message.
  let tableDraft = $state<{ id: string; name: string; show_players: boolean; items: TableItem[] } | null>(null)
  let uploading = $state(false)

  function newTable() {
    const n = store.tables.length + 1
    store.createTable(`table-${n}`)
  }

  function editTable(tb: RollableTable) {
    tableDraft = { id: tb.id, name: tb.name, show_players: tb.show_players, items: tb.items.map((i) => ({ ...i })) }
  }

  function saveTable() {
    if (!tableDraft) return
    const { id, name, show_players, items } = $state.snapshot(tableDraft)
    store.updateTable(id, {
      name: name.trim(),
      show_players,
      items: items
        .filter((i) => i.name.trim())
        .map((i) => ({ ...i, name: i.name.trim(), weight: Math.max(0, Math.round(Number(i.weight) || 0)) })),
    })
    tableDraft = null
  }

  async function itemImage(item: TableItem) {
    const file = await pickFile()
    if (!file) return
    uploading = true
    try {
      item.image = await uploadImage(file)
      if (!item.name.trim()) item.name = baseName(file)
    } catch (e) {
      store.toast((e as Error).message)
    } finally {
      uploading = false
    }
  }

  /** One item per picture, named after the file. */
  async function itemsFromImages() {
    if (!tableDraft) return
    const files = await pickFiles()
    uploading = true
    try {
      for (const f of files) {
        tableDraft.items.push({ id: crypto.randomUUID(), name: baseName(f), weight: 1, image: await uploadImage(f) })
      }
    } catch (e) {
      store.toast((e as Error).message)
    } finally {
      uploading = false
    }
  }

  function rollTable(tb: RollableTable) {
    store.sendChat(`/r 1t[${tb.name}]`)
  }

  // --- Card decks ---
  const decks = $derived([...store.decks].sort((a, b) => a.name.localeCompare(b.name)))
  let deckDraft = $state<{ id: string; name: string; back: string | null; cards: Card[] } | null>(null)
  let dealTo = $state<Record<string, string>>({})
  const others = $derived(store.players.filter((p) => !p.is_gm))

  function newDeck() {
    store.createDeck(t('coll.deckN', { n: store.decks.length + 1 }))
  }

  function editDeck(d: Deck) {
    deckDraft = { id: d.id, name: d.name, back: d.back, cards: (d.cards ?? []).map((c) => ({ ...c })) }
  }

  function saveDeck() {
    if (!deckDraft) return
    const { id, name, back, cards } = $state.snapshot(deckDraft)
    store.updateDeck(id, { name: name.trim() || 'Deck', back, cards })
    deckDraft = null
  }

  async function cardsFromImages() {
    if (!deckDraft) return
    const files = await pickFiles()
    uploading = true
    try {
      for (const f of files) {
        deckDraft.cards.push({ id: crypto.randomUUID(), name: baseName(f), image: await uploadImage(f) })
      }
    } catch (e) {
      store.toast((e as Error).message)
    } finally {
      uploading = false
    }
  }

  async function deckBack() {
    if (!deckDraft) return
    const file = await pickFile()
    if (!file) return
    uploading = true
    try {
      deckDraft.back = await uploadImage(file)
    } catch (e) {
      store.toast((e as Error).message)
    } finally {
      uploading = false
    }
  }

  function playerName(id: string): string {
    return store.players.find((p) => p.id === id)?.name ?? '?'
  }

  function dragTable(e: DragEvent, tb: RollableTable) {
    e.dataTransfer?.setData('application/x-frolls-table', tb.id)
  }
</script>

<div class="collections">
  <section aria-labelledby="tables-h">
    <header>
      <h3 id="tables-h">{t('coll.tables')}</h3>
      {#if store.isGm}<button class="btn small primary" onclick={newTable}>{t('coll.addTable')}</button>{/if}
    </header>
    <p class="hint muted">
      {t('coll.tablesHint')} <code>1t[name]</code> · <code>[[1t[name]]]</code>
      {#if store.isGm}{t('coll.tablesHintGm')}{/if}
    </p>
    <ul>
      {#each tables as tb (tb.id)}
        <li>
          {#if tableDraft?.id === tb.id}
            <div class="edit">
              <input bind:value={tableDraft.name} maxlength="60" aria-label={t('coll.tableName')} />
              <label class="check"><input type="checkbox" bind:checked={tableDraft.show_players} /> {t('coll.tablePlayers')}</label>
              <div class="items">
                <div class="item head muted"><span></span><span>{t('coll.item')}</span><span>{t('coll.weight')}</span><span></span></div>
                {#each tableDraft.items as item, i (item.id)}
                  <div class="item">
                    <button
                      class="thumb"
                      title={item.image ? t('coll.changePicture') : t('coll.addPicture')}
                      aria-label={t('coll.itemPicture', { n: i + 1 })}
                      style:background-image={item.image ? `url(${item.image})` : 'none'}
                      onclick={() => itemImage(item)}>{item.image ? '' : '+'}</button
                    >
                    <input bind:value={item.name} maxlength="200" aria-label={t('coll.itemName', { n: i + 1 })} />
                    <input type="number" min="0" max="1000" bind:value={item.weight} aria-label={t('coll.itemWeight', { n: i + 1 })} />
                    <button class="mini" aria-label={t('coll.removeItem', { n: i + 1 })} onclick={() => tableDraft?.items.splice(i, 1)}>✕</button>
                  </div>
                {/each}
              </div>
              <div class="row">
                <button class="btn small" onclick={() => tableDraft?.items.push({ id: crypto.randomUUID(), name: '', weight: 1, image: null })}>{t('coll.addItem')}</button>
                <button class="btn small" disabled={uploading} onclick={itemsFromImages}>{uploading ? t('common.uploading') : t('coll.itemsFromPictures')}</button>
              </div>
              <div class="row">
                <button class="btn small danger" onclick={() => (store.deleteTable(tb.id), (tableDraft = null))}>{t('common.delete')}</button>
                <span class="spacer"></span>
                <button class="btn small" onclick={() => (tableDraft = null)}>{t('common.cancel')}</button>
                <button class="btn small primary" onclick={saveTable}>{t('common.save')}</button>
              </div>
            </div>
          {:else}
            <div class="row" draggable={store.isGm} ondragstart={(e) => dragTable(e, tb)} role="listitem">
              <button class="btn small run" title={`/r 1t[${tb.name}]`} onclick={() => rollTable(tb)}>🎲 {tb.name}</button>
              <span class="muted small">{t('coll.items', { n: tb.items.length })}</span>
              {#if store.isGm && !tb.show_players}<span class="badge" title={t('coll.hidden')}>GM</span>{/if}
              <span class="spacer"></span>
              {#if store.isGm}<button class="mini" aria-label={t('macros.editOne', { name: tb.name })} onclick={() => editTable(tb)}>✎</button>{/if}
            </div>
          {/if}
        </li>
      {:else}
        <li class="muted empty">{t('coll.noTables')}</li>
      {/each}
    </ul>
  </section>

  <section aria-labelledby="decks-h">
    <header>
      <h3 id="decks-h">{t('coll.decks')}</h3>
      {#if store.isGm}<button class="btn small primary" onclick={newDeck}>{t('coll.addDeck')}</button>{/if}
    </header>
    <ul>
      {#each decks as d (d.id)}
        <li class="deck">
          {#if deckDraft?.id === d.id}
            <div class="edit">
              <input bind:value={deckDraft.name} maxlength="60" aria-label={t('coll.deckName')} />
              <div class="row">
                <button class="card-tile back" style:background-image={deckDraft.back ? `url(${deckDraft.back})` : 'none'}
                  onclick={deckBack} title={t('coll.cardBack')} aria-label={t('coll.cardBack')}>{deckDraft.back ? '' : t('coll.back')}</button>
                <span class="muted small">{t('coll.backHint')}</span>
              </div>
              <div class="cards">
                {#each deckDraft.cards as card, i (card.id)}
                  <div class="card-edit">
                    <div class="card-tile" style:background-image={card.image ? `url(${card.image})` : 'none'}>
                      {card.image ? '' : card.name}
                    </div>
                    <input bind:value={card.name} maxlength="120" aria-label={t('coll.cardName', { n: i + 1 })} />
                    <button class="mini" aria-label={t('coll.removeCard', { n: i + 1 })} onclick={() => deckDraft?.cards.splice(i, 1)}>✕</button>
                  </div>
                {/each}
              </div>
              <div class="row">
                <button class="btn small" disabled={uploading} onclick={cardsFromImages}>{uploading ? t('common.uploading') : t('coll.cardsFromPictures')}</button>
                <button class="btn small" onclick={() => deckDraft?.cards.push({ id: crypto.randomUUID(), name: t('coll.cardN', { n: (deckDraft?.cards.length ?? 0) + 1 }), image: null })}>{t('coll.textCard')}</button>
              </div>
              <div class="row">
                <button class="btn small danger" onclick={() => (store.deleteDeck(d.id), (deckDraft = null))}>{t('common.delete')}</button>
                <span class="spacer"></span>
                <button class="btn small" onclick={() => (deckDraft = null)}>{t('common.cancel')}</button>
                <button class="btn small primary" onclick={saveDeck}>{t('common.save')}</button>
              </div>
            </div>
          {:else}
            <div class="row">
              <strong>🂠 {d.name}</strong>
              {#if store.isGm && !d.settings.show_players}<span class="badge" title={t('coll.hidden')}>GM</span>{/if}
              <span class="spacer"></span>
              {#if store.isGm}<button class="mini" aria-label={t('macros.editOne', { name: d.name })} onclick={() => editDeck(d)}>✎</button>{/if}
            </div>
            <div class="counts muted small">
              <span title={t('coll.pileTitle')}>{t('coll.inDeck', { n: d.pile_count })}</span>
              <span title={t('coll.tableTitle')}>{t('coll.onTable', { n: d.table_count })}</span>
              <span title={t('coll.discardTitle')}>{t('coll.discarded', { n: d.discard_count })}</span>
            </div>
            {#if Object.keys(d.hand_counts).length}
              <div class="counts muted small">
                {#each Object.entries(d.hand_counts) as [pid, n] (pid)}<span>{t('coll.inHand', { name: playerName(pid), n })}</span>{/each}
              </div>
            {/if}
            <div class="row wrap">
              {#if store.isGm || d.settings.players_draw}
                <button class="btn small" disabled={!d.pile_count} onclick={() => store.deckAction(d.id, 'draw')}>{t('coll.draw')}</button>
              {/if}
              {#if store.isGm}
                <select bind:value={dealTo[d.id]} aria-label={t('coll.dealFrom', { name: d.name })}>
                  <option value={undefined}>{t('coll.dealTo')}</option>
                  {#each others as pl (pl.id)}<option value={pl.id}>{pl.name}</option>{/each}
                </select>
                <button class="btn small" disabled={!dealTo[d.id] || !d.pile_count}
                  onclick={() => store.deckAction(d.id, 'draw', { player_id: dealTo[d.id] })}>{t('coll.deal')}</button>
                <button class="btn small" disabled={!d.pile_count} title={t('coll.toTableTitle')}
                  onclick={() => store.deckAction(d.id, 'play', { x: store.viewCenter().x, y: store.viewCenter().y })}>{t('coll.toTable')}</button>
                <button class="btn small" title={t('coll.shuffleTitle')} onclick={() => store.deckAction(d.id, 'shuffle')}>{t('coll.shuffle')}</button>
                <button class="btn small" title={t('coll.recallTitle')}
                  onclick={() => store.deckAction(d.id, 'recall')}>{t('coll.recall')}</button>
              {/if}
            </div>
            {#if store.isGm}
              <div class="row wrap small">
                <label class="check"><input type="checkbox" checked={d.settings.show_players}
                  onchange={(e) => store.updateDeck(d.id, { settings: { show_players: e.currentTarget.checked } })} /> {t('coll.playersSee')}</label>
                <label class="check"><input type="checkbox" checked={d.settings.players_draw}
                  onchange={(e) => store.updateDeck(d.id, { settings: { players_draw: e.currentTarget.checked } })} /> {t('coll.playersDraw')}</label>
              </div>
            {/if}
          {/if}
        </li>
      {:else}
        <li class="muted empty">{t('coll.noDecks')}</li>
      {/each}
    </ul>
  </section>
</div>

<style>
  .collections {
    display: flex;
    flex-direction: column;
    gap: 16px;
    padding: 8px;
  }
  section {
    display: flex;
    flex-direction: column;
    gap: 6px;
  }
  header {
    display: flex;
    align-items: center;
    justify-content: space-between;
  }
  h3 {
    margin: 0;
    font-size: 0.8rem;
    text-transform: uppercase;
    letter-spacing: 0.06em;
    color: var(--text-muted);
  }
  .hint {
    font-size: 0.75rem;
    margin: 0 2px;
  }
  code {
    font-family: ui-monospace, monospace;
    background: var(--bg);
    padding: 0 3px;
    border-radius: 3px;
  }
  ul {
    list-style: none;
    margin: 0;
    padding: 0;
    display: flex;
    flex-direction: column;
    gap: 6px;
  }
  li {
    border: 1px solid var(--border);
    border-radius: 8px;
    padding: 6px;
    background: var(--surface-2);
  }
  li.empty {
    border-style: dashed;
    background: none;
    font-size: 0.85rem;
  }
  .deck {
    display: flex;
    flex-direction: column;
    gap: 6px;
  }
  .row {
    display: flex;
    align-items: center;
    gap: 6px;
  }
  .wrap {
    flex-wrap: wrap;
  }
  .spacer {
    flex: 1;
  }
  .small {
    font-size: 0.78rem;
  }
  .counts {
    display: flex;
    flex-wrap: wrap;
    gap: 2px 10px;
  }
  .run {
    max-width: 70%;
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
  }
  .mini {
    border: none;
    background: none;
    cursor: pointer;
    color: var(--text-muted);
  }
  .edit {
    display: flex;
    flex-direction: column;
    gap: 6px;
  }
  .check {
    display: flex;
    align-items: center;
    gap: 6px;
    font-size: 0.82rem;
  }
  .items {
    display: flex;
    flex-direction: column;
    gap: 4px;
  }
  .item {
    display: grid;
    grid-template-columns: 30px 1fr 58px 22px;
    gap: 4px;
    align-items: center;
  }
  .item.head {
    font-size: 0.72rem;
  }
  .thumb {
    width: 30px;
    height: 30px;
    padding: 0;
    border: 1px dashed var(--border);
    border-radius: 5px;
    background: var(--surface-3) center / cover no-repeat;
    cursor: pointer;
  }
  .cards {
    display: grid;
    grid-template-columns: repeat(auto-fill, minmax(78px, 1fr));
    gap: 6px;
  }
  .card-edit {
    display: grid;
    grid-template-columns: 1fr 18px;
    gap: 2px;
  }
  .card-edit .card-tile {
    grid-column: 1 / -1;
  }
  .card-edit input {
    min-width: 0;
    font-size: 0.75rem;
  }
  .card-tile {
    aspect-ratio: 5 / 7;
    width: 100%;
    border: 1px solid var(--border);
    border-radius: 6px;
    background: var(--surface-3) center / cover no-repeat;
    display: grid;
    place-items: center;
    font-size: 0.7rem;
    padding: 4px;
    overflow: hidden;
    overflow-wrap: anywhere;
  }
  .card-tile.back {
    width: 46px;
    flex-shrink: 0;
    cursor: pointer;
  }
  select {
    max-width: 110px;
    padding: 3px 6px;
    font-size: 0.8rem;
  }
</style>
