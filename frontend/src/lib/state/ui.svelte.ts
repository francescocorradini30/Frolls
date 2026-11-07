// Client-only UI state shared by components: open dialogs and the confirm/ask prompts.

export interface Prompt {
  kind: 'confirm' | 'ask' | 'choose' | 'pick'
  text: string
  ok: string
  danger: boolean
  value: string
  /** kind "choose": the buttons to pick from. */
  options?: { value: string; label: string }[]
  /** kind "pick": the options ticked at first. */
  picked?: string[]
  resolve: (v: boolean | string | string[] | null) => void
}

export type Tab = 'chat' | 'journal' | 'compendium' | 'tools' | 'table' | 'settings'
export type ToolsSub = 'macros' | 'collections' | 'library'
export type SettingsSub = 'me' | 'rules' | 'players' | 'page' | 'history'

class UiState {
  /** Sidebar: the open tab, and the sub-view of the tabs that have them. */
  tab = $state<Tab>('chat')
  toolsSub = $state<ToolsSub>('macros')
  settingsSub = $state<SettingsSub>('me')
  trackerOpen = $state(false)
  /** The ? shortcuts list, the Ctrl+K palette and the credits. */
  shortcutsOpen = $state(false)
  paletteOpen = $state(false)
  creditsOpen = $state(false)
  private beforeTable: Tab = 'chat'

  /** Open a sidebar tab (and its sub-view). */
  openTab(tab: Tab, sub?: ToolsSub | SettingsSub): void {
    if (tab === 'tools' && sub) this.toolsSub = sub as ToolsSub
    if (tab === 'settings' && sub) this.settingsSub = sub as SettingsSub
    this.tab = tab
  }

  /** G: the GM's Table tab, or back to the tab open before. */
  toggleTable(): void {
    if (this.tab === 'table') this.tab = this.beforeTable
    else {
      this.beforeTable = this.tab
      this.tab = 'table'
    }
  }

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

  /** Pick one of `options`: its value, or null if cancelled. */
  choose(text: string, options: { value: string; label: string }[]): Promise<string | null> {
    return new Promise((resolve) => {
      this.prompt?.resolve(this.prompt.kind === 'confirm' ? false : null)
      this.prompt = { kind: 'choose', text, ok: '', danger: false, value: '', options, resolve: (v) => resolve(typeof v === 'string' ? v : null) }
    })
  }

  /** Tick any of `options`: the values ticked, or null if cancelled. */
  pick(text: string, options: { value: string; label: string }[], picked: string[] = [], ok = 'OK'): Promise<string[] | null> {
    return new Promise((resolve) => {
      this.prompt?.resolve(this.prompt.kind === 'confirm' ? false : null)
      this.prompt = { kind: 'pick', text, ok, danger: false, value: '', options, picked, resolve: (v) => resolve(Array.isArray(v) ? v : null) }
    })
  }

  answer(value: boolean | string | string[] | null): void {
    const p = this.prompt
    this.prompt = null
    p?.resolve(value)
  }
}

export const ui = new UiState()
