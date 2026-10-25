<script lang="ts">
  // GM: ask tokens for a check or a save. Type to filter ("ste" → Stealth), Enter sends.
  import type { CheckMode, CheckRoll } from '../net/protocol'
  import { store } from '../state/game.svelte'
  import Dialog from './ui/Dialog.svelte'
  import { abilityName, SKILLS, skillName, t } from '../i18n/index.svelte'

  let { tokenIds, onClose }: { tokenIds: string[]; onClose: () => void } = $props()

  interface Choice {
    roll: CheckRoll
    key: string
    label: string
  }
  const ABILITIES = ['str', 'dex', 'con', 'int', 'wis', 'cha']
  const CHOICES = $derived<Choice[]>([
    ...SKILLS.map((key) => ({ roll: 'skill' as const, key, label: skillName(key) })),
    ...ABILITIES.map((key) => ({ roll: 'check' as const, key, label: t('rr.check', { ability: abilityName(key) }) })),
    ...ABILITIES.map((key) => ({ roll: 'save' as const, key, label: t('rr.save', { ability: abilityName(key) }) })),
  ])
  const same = (a: Choice, b: Choice) => a.roll === b.roll && a.key === b.key
  /** Skills the GM usually asks in secret. */
  const SECRET = new Set(['perception', 'insight'])
  const PASSIVE = new Set(['perception', 'insight', 'investigation'])
  const MODE_KEY = 'frolls.checkMode'

  let query = $state('')
  let chosen = $state.raw<Choice>({ roll: 'skill', key: 'perception', label: skillName('perception') })
  let dc = $state<number | null>(null)
  let mode = $state<CheckMode>(SECRET.has('perception') ? 'blind' : 'public')
  let input: HTMLInputElement | undefined = $state()

  const matches = $derived(filter(query))

  function filter(text: string): Choice[] {
    const q = text.trim().toLowerCase()
    if (!q) return CHOICES.slice(0, 18)
    return CHOICES.filter((c) => c.label.toLowerCase().includes(q)).sort(
      (a, b) => Number(!a.label.toLowerCase().startsWith(q)) - Number(!b.label.toLowerCase().startsWith(q)),
    )
  }

  function pick(c: Choice) {
    chosen = c
    if (c.roll === 'skill' && SECRET.has(c.key)) mode = 'blind'
    else {
      try {
        const saved = localStorage.getItem(MODE_KEY)
        mode = saved === 'gm' || saved === 'blind' ? saved : 'public'
      } catch {
        mode = 'public'
      }
    }
  }

  /** Typing picks the best match unless the chosen one still matches. */
  function onInput() {
    const m = filter(query)
    if (m.length && query.trim() && !m.some((c) => same(c, chosen))) pick(m[0])
  }
  $effect(() => input?.focus())

  function send(passive = false) {
    if (!tokenIds.length) return
    if (!(chosen.roll === 'skill' && SECRET.has(chosen.key))) {
      try {
        localStorage.setItem(MODE_KEY, mode)
      } catch {
        /* not remembered */
      }
    }
    store.requestCheck(tokenIds, chosen.roll, chosen.key, dc, mode, passive)
    onClose()
  }

  function onKey(e: KeyboardEvent) {
    if (e.key === 'Enter' && !(e.target as HTMLElement).closest('button')) {
      e.preventDefault()
      send()
    }
  }
</script>

<Dialog title={t('gm.request')} size="sm" {onClose}>
  {#snippet header()}
    <h3>{t('gm.request')} <span class="muted">· {t('rr.tokens', { n: tokenIds.length })}</span></h3>
  {/snippet}
  <div class="form" role="presentation" onkeydown={onKey}>
    <input bind:this={input} bind:value={query} oninput={onInput} placeholder={t('rr.placeholder')} aria-label={t('prompt.roll')} />
    <div class="choices">
      {#each matches as c (c.roll + c.key)}
        <button class:active={same(c, chosen)} onclick={() => pick(c)}>{c.label}</button>
      {/each}
    </div>
    <div class="line">
      <label>{t('rr.dc')} <input type="number" min="1" max="40" bind:value={dc} placeholder="—" aria-label={t('rr.dc')} /></label>
      <div class="modes" role="radiogroup" aria-label={t('rr.who')}>
        <button class:active={mode === 'public'} onclick={() => (mode = 'public')} title={t('rr.publicTitle')}>{t('rr.public')}</button>
        <button class:active={mode === 'gm'} onclick={() => (mode = 'gm')} title={t('rr.gmTitle')}>{t('rr.gm')}</button>
        <button class:active={mode === 'blind'} onclick={() => (mode = 'blind')} title={t('rr.blindTitle')}>{t('rr.blind')}</button>
      </div>
    </div>
    <div class="buttons">
      {#if chosen.roll !== 'save' && PASSIVE.has(chosen.key)}
        <button class="btn" onclick={() => send(true)} title={t('rr.passiveTitle')}>{t('rr.passive')}</button>
      {/if}
      <button class="btn" onclick={onClose}>{t('common.cancel')}</button>
      <button class="btn primary" onclick={() => send()}>🎲 {t('rr.ask', { what: chosen.label })}</button>
    </div>
  </div>
</Dialog>

<style>
  .form {
    display: flex;
    flex-direction: column;
    gap: 10px;
  }
  h3 {
    margin: 0;
    font-size: 1rem;
  }
  .muted {
    color: var(--text-muted);
    font-weight: 400;
    font-size: 0.85rem;
  }
  .choices {
    display: flex;
    flex-wrap: wrap;
    gap: 4px;
    max-height: 150px;
    overflow-y: auto;
  }
  .choices button,
  .modes button {
    padding: 3px 8px;
    border-radius: 999px;
    border: 1px solid var(--border);
    background: var(--surface-2);
    color: var(--text-muted);
    font-size: 0.8rem;
  }
  .choices button.active,
  .modes button.active {
    border-color: var(--accent);
    color: var(--text);
    background: var(--surface-3);
  }
  .line {
    display: flex;
    align-items: center;
    gap: 10px;
  }
  .line label {
    display: flex;
    align-items: center;
    gap: 6px;
    font-size: 0.85rem;
  }
  .line input {
    width: 56px;
  }
  .modes {
    display: flex;
    gap: 4px;
    margin-left: auto;
  }
  .buttons {
    display: flex;
    justify-content: flex-end;
    gap: 6px;
  }
</style>
