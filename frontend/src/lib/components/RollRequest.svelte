<script lang="ts">
  // GM: ask tokens for a check or a save. Type to filter ("ste" → Stealth), Enter sends.
  import type { CheckMode, CheckRoll } from '../net/protocol'
  import { store } from '../state/game.svelte'

  let { tokenIds, onClose }: { tokenIds: string[]; onClose: () => void } = $props()

  interface Choice {
    roll: CheckRoll
    key: string
    label: string
  }
  const ABILITIES: [string, string][] = [
    ['str', 'Strength'], ['dex', 'Dexterity'], ['con', 'Constitution'],
    ['int', 'Intelligence'], ['wis', 'Wisdom'], ['cha', 'Charisma'],
  ]
  // Mirror of SKILL_LABELS in backend/app/game/server/base.py.
  const SKILLS: [string, string][] = [
    ['acrobatics', 'Acrobatics'], ['animal_handling', 'Animal Handling'], ['arcana', 'Arcana'],
    ['athletics', 'Athletics'], ['deception', 'Deception'], ['history', 'History'], ['insight', 'Insight'],
    ['intimidation', 'Intimidation'], ['investigation', 'Investigation'], ['medicine', 'Medicine'],
    ['nature', 'Nature'], ['perception', 'Perception'], ['performance', 'Performance'],
    ['persuasion', 'Persuasion'], ['religion', 'Religion'], ['sleight_of_hand', 'Sleight of Hand'],
    ['stealth', 'Stealth'], ['survival', 'Survival'],
  ]
  const CHOICES: Choice[] = [
    ...SKILLS.map(([key, label]) => ({ roll: 'skill' as const, key, label })),
    ...ABILITIES.map(([key, label]) => ({ roll: 'check' as const, key, label: `${label} check` })),
    ...ABILITIES.map(([key, label]) => ({ roll: 'save' as const, key, label: `${label} save` })),
  ]
  /** Skills the GM usually asks in secret. */
  const SECRET = new Set(['perception', 'insight'])
  const PASSIVE = new Set(['perception', 'insight', 'investigation'])
  const MODE_KEY = 'frolls.checkMode'

  let query = $state('')
  let chosen = $state.raw<Choice>(CHOICES.find((c) => c.key === 'perception')!)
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
    if (m.length && query.trim() && !m.includes(chosen)) pick(m[0])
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
    if (e.key === 'Escape') onClose()
    else if (e.key === 'Enter') {
      e.preventDefault()
      send()
    }
  }
</script>

<div class="backdrop" role="presentation" onclick={(e) => e.target === e.currentTarget && onClose()}>
  <div class="dialog panel" role="dialog" aria-label="Request roll" tabindex="-1" onkeydown={onKey}>
    <h3>Request roll <span class="muted">· {tokenIds.length} {tokenIds.length === 1 ? 'token' : 'tokens'}</span></h3>
    <input bind:this={input} bind:value={query} oninput={onInput} placeholder="Skill, ability or save (type to filter)" aria-label="Roll" />
    <div class="choices">
      {#each matches as c (c.roll + c.key)}
        <button class:active={c === chosen} onclick={() => pick(c)}>{c.label}</button>
      {/each}
    </div>
    <div class="line">
      <label>DC <input type="number" min="1" max="40" bind:value={dc} placeholder="—" aria-label="DC" /></label>
      <div class="modes" role="radiogroup" aria-label="Who sees the results">
        <button class:active={mode === 'public'} onclick={() => (mode = 'public')} title="Everyone sees every result">Public</button>
        <button class:active={mode === 'gm'} onclick={() => (mode = 'gm')} title="Players see only their own total">GM only</button>
        <button class:active={mode === 'blind'} onclick={() => (mode = 'blind')} title="Rolled at once: only you see the card">Blind</button>
      </div>
    </div>
    <div class="buttons">
      {#if chosen.roll !== 'save' && PASSIVE.has(chosen.key)}
        <button class="btn" onclick={() => send(true)} title="Use 10 + bonus, nobody rolls">Passive</button>
      {/if}
      <button class="btn" onclick={onClose}>Cancel</button>
      <button class="btn primary" onclick={() => send()}>🎲 Ask {chosen.label}</button>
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
    width: 380px;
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
