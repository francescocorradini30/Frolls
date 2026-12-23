<script lang="ts">
  import { abilityShort, damageType, num, sizeName, skillName, t } from '../i18n/index.svelte'
  import type { AbilityKey, Character, SheetAttack, SheetRollKind } from '../net/protocol'
  import { store } from '../state/game.svelte'
  import { minimd } from '../util/minimd'

  /** Play mode of an NPC sheet: a classic stat block; names act like the action bar. */
  let { character, tokenId }: { character: Character; tokenId: string | null } = $props()

  const ABILITIES: AbilityKey[] = ['str', 'dex', 'con', 'int', 'wis', 'cha']
  const sheet = $derived(character.sheet!)
  const d = $derived(character.derived)
  const metric = $derived(store.measurement === 'metric')
  const token = $derived.by(() => {
    void store.objectsVersion
    return tokenId ? store.objects.get(tokenId) : undefined
  })
  const npc = $derived((token?.props.npc ?? {}) as { charged?: Record<string, boolean>; uses?: Record<string, number>; legendary_used?: number; lair?: boolean; once?: string[] })
  const hp = $derived(token?.props.bar1 ?? null)

  const signed = (n: number | null | undefined) => (n == null ? '—' : n >= 0 ? `+${n}` : `${n}`)
  const dist = (ft: number) => (metric ? `${num(Math.round((ft / 5) * 1.5 * 10) / 10)} m` : `${ft} ft`)
  const label = (key: string) => key.replace(/_/g, ' ').replace(/\b\w/g, (c) => c.toUpperCase())

  const by = (cost: string) => sheet.attacks.filter((a) => (a.cost ?? 'action') === cost)
  const skills = $derived(Object.keys(sheet.skills).map((s) => `${skillName(s)} ${signed(d?.skills[s])}`).join(', '))
  const legendaryMax = $derived((sheet.legendary_uses ?? 0) + (npc.lair ? 1 : 0))
  const legendaryLeft = $derived(Math.max(0, legendaryMax - (npc.legendary_used ?? 0)))

  function roll(e: MouseEvent, kind: SheetRollKind, key: string | null = null) {
    const before = store.sheetMode
    store.sheetMode = e.shiftKey ? 'advantage' : e.ctrlKey || e.metaKey ? 'disadvantage' : before
    store.sheetRoll(character.id, kind, key, tokenId ? { tokenId } : {})
    store.sheetMode = before
  }

  function act(e: MouseEvent, a: SheetAttack) {
    const actor = tokenId ?? store.tokenFor(character.id)
    if (actor) store.startAttack(actor, a)
    else roll(e, 'attack', a.id)
  }

  /** Spent: a recharge not charged, or X/Day uses gone (only known with a token). */
  function spent(a: SheetAttack): boolean {
    if (!token) return false
    if (a.recharge && npc.charged?.[a.id] === false) return true
    if (a.uses && (npc.uses?.[a.id] ?? 0) >= a.uses.max) return true
    return !!a.once && !!npc.once?.includes(a.id)
  }
</script>

{#snippet actions(title: string, list: SheetAttack[])}
  {#if list.length}
    <h5>{title}</h5>
    {#each list as a (a.id)}
      {@const da = d?.attacks[a.id]}
      <p class="entry" class:spent={spent(a)}>
        <button class="name" onclick={(e) => act(e, a)} title={t('sb.useTitle')}>{a.name}</button>
        {#if a.recharge}<small>({t('sb.recharge', { range: a.recharge === 6 ? '6' : `${a.recharge}–6` })})</small>{/if}
        {#if a.uses}<small>({a.uses.max}/{a.uses.reset === 'day' ? 'Day' : a.uses.reset})</small>{/if}
        {#if a.cost === 'legendary' && (a.legendary_cost ?? 1) > 1}<small>({t('sb.costs', { n: a.legendary_cost ?? 1 })})</small>{/if}
        {#if a.once}<small>({t('sb.once')})</small>{/if}
        {#if a.kind === 'attack'}
          <span class="hit">{a.range_normal && a.reach == null ? t('sb.ranged') : t('sb.melee')} {signed(da?.to_hit)}</span>
          <span class="muted">{a.range_normal ? `${dist(a.range_normal)}/${dist(a.range_long ?? a.range_normal)}` : dist(a.reach ?? 5)}.</span>
        {:else if a.save}
          <span class="hit">{t('card.dc', { dc: da?.dc ?? 0 })} {abilityShort(a.save)}</span>
        {/if}
        {#if da?.damage}<span class="dmg">{da.damage} {damageType(a.damage_type)}</span>{/if}
        {#if a.notes}<span class="notes">{a.notes}</span>{/if}
      </p>
    {/each}
  {/if}
{/snippet}

<div class="block">
  <p class="sub">{sizeName(sheet.size)} {sheet.creature_type}{sheet.alignment ? `, ${sheet.alignment}` : ''}</p>
  <div class="line">
    <span><b>{t('gm.ac')}</b> {sheet.ac}</span>
    <button class="link" onclick={(e) => roll(e, 'initiative')}><b>{t('tracker.init')}</b> {signed(d?.initiative)}</button>
    <span><b>{t('gm.hp')}</b> {#if hp && hp.value != null}{hp.value}/{hp.max}{:else}{sheet.hp.max}{/if}</span>
    <span><b>{t('gm.speedTitle')}</b> {dist(sheet.speed)}</span>
  </div>
  <div class="abilities">
    {#each ABILITIES as a (a)}
      <div class="ab">
        <small>{abilityShort(a)}</small>
        <button class="link" title={t('sb.check')} onclick={(e) => roll(e, 'check', a)}>{sheet.abilities[a]} ({signed(d?.modifiers[a])})</button>
        <button class="link save" title={t('sb.saveTitle')} onclick={(e) => roll(e, 'save', a)}>{t('sb.save', { mod: signed(d?.saves[a]) })}</button>
      </div>
    {/each}
  </div>
  {#if skills}<p><b>{t('sb.skills')}</b> {skills}</p>{/if}
  {#if sheet.resistances.length}<p><b>{t('sb.resistances')}</b> {sheet.resistances.join(', ')}</p>{/if}
  {#if sheet.immunities.length}<p><b>{t('sb.immunities')}</b> {sheet.immunities.join(', ')}</p>{/if}
  {#if sheet.vulnerabilities.length}<p><b>{t('sb.vulnerabilities')}</b> {sheet.vulnerabilities.join(', ')}</p>{/if}
  {#if sheet.condition_immunities.length}<p><b>{t('sb.conditionImmunities')}</b> {sheet.condition_immunities.join(', ')}</p>{/if}
  <p><b>{t('sb.senses')}</b> {sheet.senses || t('sb.passivePerception', { n: d?.passive_perception ?? 10 })}{#if sheet.languages} · <b>{t('sb.languages')}</b> {sheet.languages}{/if}</p>
  <p><b>{t('enc.crLabel')}</b> {t('sb.crLine', { cr: sheet.cr ?? '', xp: d?.xp ?? '—', pb: signed(d?.proficiency) })}</p>

  {#if sheet.features.length}
    <h5>{t('sb.traits')}</h5>
    {#each sheet.features as f (f.id)}<div class="entry md"><b>{f.name}.</b> {@html minimd(f.text)}</div>{/each}
  {/if}
  {#if sheet.multiattack_note || sheet.multiattack?.length}
    <h5>{t('sb.actions')}</h5>
    {#if sheet.multiattack_note}<p class="entry"><b>{t('sb.multiattack')}</b> {sheet.multiattack_note}</p>{/if}
    {@render actions('', by('action'))}
  {:else}
    {@render actions(t('sb.actions'), by('action'))}
  {/if}
  {@render actions(t('sb.bonusActions'), by('bonus'))}
  {@render actions(t('sb.reactions'), by('reaction'))}
  {#if legendaryMax}
    <h5>{t('sb.legendary')}
      {#if token}<span class="pips">{#each Array.from({ length: legendaryMax }, (_, i) => i) as i (i)}<i class:on={i < legendaryLeft}></i>{/each}</span>{/if}
    </h5>
    {@render actions('', by('legendary'))}
  {/if}
  {#if sheet.notes}<div class="notes md">{@html minimd(sheet.notes)}</div>{/if}
</div>

<style>
  .block {
    display: flex;
    flex-direction: column;
    gap: 4px;
    font-size: 0.9rem;
  }
  .block p {
    margin: 0;
  }
  .sub {
    font-style: italic;
    color: var(--text-muted);
  }
  .line {
    display: flex;
    flex-wrap: wrap;
    gap: 14px;
    padding: 6px 0;
    border-top: 1px solid var(--accent);
    border-bottom: 1px solid var(--accent);
  }
  .abilities {
    display: grid;
    grid-template-columns: repeat(6, 1fr);
    gap: 4px;
    padding: 4px 0;
    border-bottom: 1px solid var(--accent);
  }
  .ab {
    display: flex;
    flex-direction: column;
    align-items: center;
  }
  .ab small {
    color: var(--text-muted);
    font-weight: 700;
  }
  .link {
    border: none;
    background: none;
    padding: 0;
    color: var(--text);
    cursor: pointer;
    font: inherit;
  }
  .link:hover {
    color: var(--accent-3);
  }
  .save {
    font-size: 0.75rem;
    color: var(--text-muted);
  }
  h5 {
    margin: 10px 0 2px;
    padding-bottom: 2px;
    border-bottom: 1px solid var(--border);
    color: var(--accent-2);
    font-size: 0.8rem;
    letter-spacing: 0.06em;
    text-transform: uppercase;
    display: flex;
    align-items: center;
    gap: 8px;
  }
  .entry {
    display: flex;
    flex-wrap: wrap;
    align-items: baseline;
    gap: 6px;
  }
  .entry.spent {
    opacity: 0.45;
  }
  .name {
    border: none;
    background: none;
    padding: 0;
    color: var(--accent-3);
    font: inherit;
    font-weight: 700;
    font-style: italic;
    cursor: pointer;
  }
  .name:hover {
    text-decoration: underline;
  }
  .hit {
    padding: 0 6px;
    border: 1px solid var(--roll-attack);
    border-radius: 999px;
    font-size: 0.8rem;
  }
  .dmg {
    padding: 0 6px;
    border-radius: 999px;
    background: var(--roll-damage);
    color: var(--accent-contrast);
    font-size: 0.8rem;
  }
  .notes {
    color: var(--text-muted);
    font-size: 0.85rem;
  }
  .md :global(p) {
    display: inline;
    margin: 0;
  }
  /* The statblock's notes keep their paragraphs (header, HP line, each action). */
  .notes.md :global(p) {
    display: block;
    margin: 0 0 0.4em;
  }
  .pips {
    display: inline-flex;
    gap: 3px;
  }
  .pips i {
    width: 9px;
    height: 9px;
    transform: rotate(45deg);
    border: 1px solid var(--accent);
  }
  .pips i.on {
    background: var(--accent);
  }
</style>
