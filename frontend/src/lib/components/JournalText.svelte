<script lang="ts">
  // Text with [Name] links to the characters and handouts of the journal the reader can see.
  import { store } from '../state/game.svelte'

  let { text, onOpen }: { text: string; onOpen?: () => void } = $props()

  const parts = $derived.by(() => {
    const out: { text: string; open?: () => void }[] = []
    let last = 0
    for (const m of text.matchAll(/\[([^[\]\n]{1,120})\]/g)) {
      const name = m[1].trim().toLowerCase()
      const character = store.characters.find((c) => c.name.toLowerCase() === name)
      const handout = character ? undefined : store.handouts.find((h) => h.name.toLowerCase() === name)
      if (!character && !handout) continue
      const open = character ? () => (store.openCharacterId = character.id) : () => (store.openHandoutId = handout!.id)
      out.push({ text: text.slice(last, m.index) }, { text: m[1], open })
      last = m.index + m[0].length
    }
    out.push({ text: text.slice(last) })
    return out
  })
</script>

{#each parts as part, i (i)}{#if part.open}<button class="link" onclick={() => (part.open!(), onOpen?.())}>{part.text}</button>{:else}{part.text}{/if}{/each}

<style>
  .link {
    border: none;
    background: none;
    padding: 0;
    color: var(--accent-3);
    font: inherit;
    text-decoration: underline;
    cursor: pointer;
  }
</style>
