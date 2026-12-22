<script lang="ts">
  import { abilityShort, damageType, lookup, t } from '../i18n/index.svelte'
  import type { AbilityKey, ActionCost, Area, DamagePart, SheetAttack } from '../net/protocol'

  /** The fields of one attack or action. `limited`: an attack the sheet makes from a weapon
   * (only what the player may change on it is shown; the rest follows the weapon). */
  let { a, limited = false, onchange, onremove, onreset }: {
    a: SheetAttack
    limited?: boolean
    onchange: (change: (a: SheetAttack) => void) => void
    onremove?: () => void
    onreset?: () => void
  } = $props()

  const ABILITIES = $derived((['str', 'dex', 'con', 'int', 'wis', 'cha'] as AbilityKey[]).map((key) => ({ key, short: abilityShort(key) })))
  const DAMAGE_TYPES = ['acid', 'bludgeoning', 'cold', 'fire', 'force', 'lightning', 'necrotic', 'piercing',
    'poison', 'psychic', 'radiant', 'slashing', 'thunder']
  const AREAS: Area['shape'][] = ['sphere', 'cylinder', 'emanation', 'cone', 'cube', 'line']

  const set = (change: (x: SheetAttack) => void) => onchange(change)

  /** Empty = none; otherwise a whole number of feet. */
  function feet(value: string): number | null {
    if (value.trim() === '') return null
    const n = Math.round(Number(value))
    return Number.isFinite(n) ? Math.min(5000, Math.max(0, n)) : null
  }

  function extraPart(formula: string, type: string): DamagePart[] {
    return formula.trim() ? [{ formula: formula.trim(), type }] : []
  }

  function areaOf(shape: string, size: number, width?: number | null): Area | null {
    if (!shape || !Number.isFinite(size)) return null
    const ft = (v: number, max: number) => Math.min(max, Math.max(5, Math.round(v / 5) * 5))
    const area: Area = { shape: shape as Area['shape'], size_ft: ft(size, 500) }
    if (shape === 'line' && width && Number.isFinite(width) && width > 5) area.width_ft = ft(width, 100)
    return area
  }

  function int(value: string, min: number, max: number, fallback: number): number {
    const n = Math.round(Number(value))
    return Number.isFinite(n) ? Math.min(max, Math.max(min, n)) : fallback
  }
</script>

<div class="attack-edit" data-testid="attack-edit">
{#if limited}
  <p class="wide muted">{t('atk.fromWeapon')}</p>
  <label>{t('common.name')} <input value={a.name} maxlength="120" onchange={(e) => set((x) => (x.name = e.currentTarget.value))} /></label>
  <label>{t('s5.extraBonus')} <input type="number" value={a.bonus} onchange={(e) => set((x) => (x.bonus = int(e.currentTarget.value, -99, 99, 0)))} /></label>
  <label>{t('card.damage')} <input value={a.damage} maxlength="80" placeholder="1d8" onchange={(e) => set((x) => (x.damage = e.currentTarget.value))} /></label>
  <label>{t('page.type')} <select value={a.damage_type} onchange={(e) => set((x) => (x.damage_type = e.currentTarget.value))}>
    {#each DAMAGE_TYPES as dt (dt)}<option value={dt}>{damageType(dt)}</option>{/each}</select></label>
  <label title={t('s5.extraDamageTitle')}>{t('card.extraDamage')}
    <span class="pair">
      <input value={a.extra_damage?.[0]?.formula ?? ''} maxlength="80" placeholder="1d8" aria-label={t('s5.extraDice')}
        onchange={(e) => set((x) => (x.extra_damage = extraPart(e.currentTarget.value, x.extra_damage?.[0]?.type ?? 'acid')))} />
      <select value={a.extra_damage?.[0]?.type ?? ''} aria-label={t('s5.extraType')}
        onchange={(e) => set((x) => (x.extra_damage = extraPart(x.extra_damage?.[0]?.formula ?? '', e.currentTarget.value)))}>
        <option value="">—</option>{#each DAMAGE_TYPES as dt (dt)}<option value={dt}>{damageType(dt)}</option>{/each}</select>
    </span></label>
  <label class="wide">{t('atk.description')} <textarea rows="2" value={a.notes} maxlength="2000" onchange={(e) => set((x) => (x.notes = e.currentTarget.value))}></textarea></label>
  {#if onreset}<button class="btn small" onclick={onreset}>{t('atk.reset')}</button>{/if}
{:else}
  <label>{t('common.name')} <input value={a.name} maxlength="120" onchange={(e) => set((x) => (x.name = e.currentTarget.value))} /></label>
  <label>{t('s5.kind')} <select value={a.kind} onchange={(e) => set((x) => (x.kind = e.currentTarget.value as SheetAttack['kind']))}>
    <option value="attack">{t('s5.attackRoll')}</option><option value="save">{t('sb.saveTitle')}</option>
    <option value="spell">{t('s5.castsSpell')}</option><option value="other">{t('s5.gmResolves')}</option></select></label>
  {#if a.kind === 'spell'}
    <label title={t('s5.spellKeyTitle')}>{t('s5.spellKey')} <input value={a.spell ?? ''} maxlength="80" placeholder="srd-2024_fear"
      onchange={(e) => set((x) => (x.spell = e.currentTarget.value.trim()))} /></label>
    <label>{t('s5.spellLevel')} <input type="number" min="1" max="9" value={a.spell_level ?? ''}
      onchange={(e) => set((x) => (x.spell_level = e.currentTarget.value === '' ? null : int(e.currentTarget.value, 1, 9, 1)))} /></label>
  {/if}
  <label class="check" title={t('s5.onceTitle')}><input type="checkbox" checked={!!a.once} onchange={(e) => set((x) => (x.once = e.currentTarget.checked))} /> {t('s5.once')}</label>
  <label>{t('s5.ability')} <select value={a.ability} onchange={(e) => set((x) => (x.ability = e.currentTarget.value as SheetAttack['ability']))}>
    {#each ABILITIES as ab (ab.key)}<option value={ab.key}>{ab.short}</option>{/each}
    <option value="spell">{t('s5.spellcasting')}</option><option value="none">{t('common.none')}</option></select></label>
  {#if a.kind === 'attack'}
    <label class="check"><input type="checkbox" checked={a.proficient} onchange={(e) => set((x) => (x.proficient = e.currentTarget.checked))} /> {t('s5.proficient')}</label>
    <label>{t('s5.extraBonus')} <input type="number" value={a.bonus} onchange={(e) => set((x) => (x.bonus = int(e.currentTarget.value, -99, 99, 0)))} /></label>
    <label title={t('s5.fixedHitTitle')}>{t('s5.fixedHit')} <input type="number" value={a.to_hit ?? ''}
      onchange={(e) => set((x) => (x.to_hit = e.currentTarget.value === '' ? null : int(e.currentTarget.value, -99, 99, 0)))} /></label>
  {:else}
    <label>{t('s5.save')} <select value={a.save ?? ''} onchange={(e) => set((x) => (x.save = (e.currentTarget.value || null) as AbilityKey | null))}>
      <option value="">—</option>{#each ABILITIES as ab (ab.key)}<option value={ab.key}>{ab.short}</option>{/each}</select></label>
    <label title={t('s5.fixedDcTitle')}>{t('s5.fixedDc')} <input type="number" value={a.dc ?? ''}
      onchange={(e) => set((x) => (x.dc = e.currentTarget.value === '' ? null : int(e.currentTarget.value, 1, 40, 10)))} /></label>
    <label class="check"><input type="checkbox" checked={a.half_on_save} onchange={(e) => set((x) => (x.half_on_save = e.currentTarget.checked))} /> {t('s5.halfDamage')}</label>
  {/if}
  <label>{t('card.damage')} <input value={a.damage} maxlength="80" placeholder="1d8" onchange={(e) => set((x) => (x.damage = e.currentTarget.value))} /></label>
  <label>{t('page.type')} <select value={a.damage_type} onchange={(e) => set((x) => (x.damage_type = e.currentTarget.value))}>
    {#each DAMAGE_TYPES as dt (dt)}<option value={dt}>{damageType(dt)}</option>{/each}</select></label>
  <label class="check"><input type="checkbox" checked={a.add_modifier} onchange={(e) => set((x) => (x.add_modifier = e.currentTarget.checked))} /> {t('atk.addModifier')}</label>
  <label title={t('s5.reachTitle')}>{t('s5.reach')} <input type="number" min="0" value={a.reach ?? ''} placeholder="5"
    onchange={(e) => set((x) => (x.reach = feet(e.currentTarget.value)))} /></label>
  <label title={t('s5.rangeTitle')}>{t('s5.rangeFt')}
    <span class="pair">
      <input type="number" min="0" value={a.range_normal ?? ''} aria-label={t('s5.normalRange')}
        onchange={(e) => set((x) => (x.range_normal = feet(e.currentTarget.value)))} />
      <input type="number" min="0" value={a.range_long ?? ''} aria-label={t('s5.longRange')}
        onchange={(e) => set((x) => (x.range_long = feet(e.currentTarget.value)))} />
    </span></label>
  <label>{t('s5.uses')} <select value={a.cost ?? 'action'} onchange={(e) => set((x) => (x.cost = e.currentTarget.value as ActionCost))}>
    <option value="action">{t('tracker.action')}</option><option value="bonus">{t('play.bonusAction')}</option>
    <option value="reaction">{t('tracker.reaction')}</option><option value="legendary">{t('s5.legendary')}</option></select></label>
  <label title={t('s5.rechargeTitle')}>{t('s5.recharge')} <select value={a.recharge ?? ''}
    onchange={(e) => set((x) => (x.recharge = e.currentTarget.value ? Number(e.currentTarget.value) : null))}>
    <option value="">—</option>{#each [6, 5, 4, 3, 2] as r (r)}<option value={r}>{r === 6 ? '6' : `${r}–6`}</option>{/each}</select></label>
  <label title={t('s5.extraDamageTitle')}>{t('card.extraDamage')}
    <span class="pair">
      <input value={a.extra_damage?.[0]?.formula ?? ''} maxlength="80" placeholder="1d8" aria-label={t('s5.extraDice')}
        onchange={(e) => set((x) => (x.extra_damage = extraPart(e.currentTarget.value, x.extra_damage?.[0]?.type ?? 'acid')))} />
      <select value={a.extra_damage?.[0]?.type ?? ''} aria-label={t('s5.extraType')}
        onchange={(e) => set((x) => (x.extra_damage = extraPart(x.extra_damage?.[0]?.formula ?? '', e.currentTarget.value)))}>
        <option value="">—</option>{#each DAMAGE_TYPES as dt (dt)}<option value={dt}>{damageType(dt)}</option>{/each}</select>
    </span></label>
  <label title={t('s5.areaTitle')}>{t('s5.area')}
    <span class="pair">
      <select value={a.area?.shape ?? ''} aria-label={t('s5.areaShape')}
        onchange={(e) => set((x) => (x.area = areaOf(e.currentTarget.value, x.area?.size_ft ?? 15)))}>
        <option value="">—</option>{#each AREAS as sh (sh)}<option value={sh}>{lookup(`shape.${sh}`) ?? sh}</option>{/each}</select>
      <input type="number" min="5" step="5" value={a.area?.size_ft ?? ''} aria-label={t('s5.areaSize')}
        onchange={(e) => set((x) => (x.area = areaOf(x.area?.shape ?? 'sphere', Number(e.currentTarget.value), x.area?.width_ft)))} />
      {#if a.area?.shape === 'line'}
        <input type="number" min="5" step="5" value={a.area.width_ft ?? 5} aria-label={t('s5.areaWidth')} title={t('s5.areaWidth')}
          onchange={(e) => set((x) => (x.area = areaOf('line', x.area?.size_ft ?? 15, Number(e.currentTarget.value))))} />
      {/if}
    </span></label>
  <label>{t('s5.rangeText')} <input value={a.range} maxlength="120" onchange={(e) => set((x) => (x.range = e.currentTarget.value))} /></label>
  <label class="wide">{t('atk.description')} <textarea rows="2" value={a.notes} maxlength="2000" onchange={(e) => set((x) => (x.notes = e.currentTarget.value))}></textarea></label>
  {#if onremove}<button class="btn small danger" onclick={onremove}>{t('common.remove')}</button>{/if}
{/if}
</div>

<style>
  .attack-edit {
    display: grid;
    grid-template-columns: repeat(auto-fill, minmax(140px, 1fr));
    gap: 6px;
    padding: 8px;
    border: 1px solid var(--border);
    border-radius: 8px;
    background: var(--surface-2);
    font-size: 0.75rem;
  }
  .pair {
    display: flex;
    gap: 4px;
  }
  .pair > * {
    min-width: 0;
    flex: 1;
  }
  label {
    display: flex;
    flex-direction: column;
    gap: 2px;
  }
  label.check {
    flex-direction: row;
    align-items: center;
  }
  .wide {
    grid-column: 1 / -1;
    margin: 0;
  }
  input,
  select,
  textarea {
    min-width: 0;
  }
  textarea {
    resize: vertical;
    font: inherit;
  }
</style>
