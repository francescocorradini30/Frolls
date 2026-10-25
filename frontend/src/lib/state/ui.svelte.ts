// Client-only UI state shared by components: open dialogs and the confirm/ask prompts.

export interface Prompt {
  kind: 'confirm' | 'ask'
  text: string
  ok: string
  danger: boolean
  value: string
  resolve: (v: boolean | string | null) => void
}

class UiState {
  /** Open dialogs, top last; only the top one reacts to Escape. */
  dialogs = $state<number[]>([])
  prompt = $state<Prompt | null>(null)
  private next = 1

  openDialog(): number {
    const id = this.next++
    this.dialogs = [...this.dialogs, id]
    return id
  }

  closeDialog(id: number): void {
    this.dialogs = this.dialogs.filter((d) => d !== id)
  }

  isTop(id: number): boolean {
    return this.dialogs.at(-1) === id
  }

  depth(id: number): number {
    return this.dialogs.indexOf(id)
  }

  /** A styled, non-blocking replacement for window.confirm. */
  confirm(text: string, opts: { ok?: string; danger?: boolean } = {}): Promise<boolean> {
    return new Promise((resolve) => {
      this.prompt?.resolve(this.prompt.kind === 'confirm' ? false : null)
      this.prompt = { kind: 'confirm', text, ok: opts.ok ?? 'OK', danger: !!opts.danger, value: '', resolve: (v) => resolve(v === true) }
    })
  }

  /** A styled, non-blocking replacement for window.prompt: the text, or null if cancelled. */
  ask(text: string, initial = '', ok = 'OK'): Promise<string | null> {
    return new Promise((resolve) => {
      this.prompt?.resolve(this.prompt.kind === 'confirm' ? false : null)
      this.prompt = { kind: 'ask', text, ok, danger: false, value: initial, resolve: (v) => resolve(typeof v === 'string' ? v : null) }
    })
  }

  answer(value: boolean | string | null): void {
    const p = this.prompt
    this.prompt = null
    p?.resolve(value)
  }
}

export const ui = new UiState()
