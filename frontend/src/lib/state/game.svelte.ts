import type {
  Aura,
  ConditionDef,
  Effect,
  Modifier,
  Zone,
  Area,
  Claimable,
  Shown,
  Handout,
  HandoutPatch,
  CheckMode,
  CheckRoll,
  Asset,
  Card,
  Character,
  Deck,
  DeckActionKind,
  RollableTable,
  TableItem,
  CompendiumEntry,
  CompendiumItem,
  CompendiumKind,
  CharacterPatch,
  ChatMessage,
  ClientMessage,
  GameOption,
  GameState,
  OptionValue,
  HistoryEvent,
  HpChange,
  JournalFolder,
  Macro,
  Layer,
  MapObject,
  Measurement,
  ObjectPatch,
  Page,
  Player,
  PlayerSettings,
  PreviewItem,
  Query,
  RollMode,
  Segment,
  ServerMessage,
  TurnAction,
  SheetRollKind,
  TurnEntry,
  ActAction,
  CardOption,
  CardRow,
  CombatCard,
  CombatPrompt,
  SheetAttack,
  SheetItem,
  Metamagic,
  Sheet,
  SheetSpell,
  SheetUse,
  EffectApply,
  BuildInput,
  BuildPreview,
  HomebrewEntry,
  DefKind,
  CompendiumCatalog,
} from '../net/protocol'
import { GameSocket, type ConnectionStatus } from '../net/socket'
import { DEFAULT_DRAW_COLOR } from '../theme'
import { saveIdentity, type Identity } from './identity'
import { devToken, OPEN_GAME_ID } from '../net/api'
import { abilityName, damageType, i18n, skillName, SKILLS, t } from '../i18n/index.svelte'
import { statusLabel } from '../util/statuses'
import { modifiersOf, speed as speedAfter } from '../util/conditions'
import { covered, place } from '../canvas/areas'
import { ui } from './ui.svelte'

const DAMAGE_TYPES = ['acid', 'bludgeoning', 'cold', 'fire', 'force', 'lightning', 'necrotic', 'piercing',
  'poison', 'psychic', 'radiant', 'slashing', 'thunder']

/** A chat message waiting for a target token or for answers to its queries. */
export interface PendingChat {
  text: string
  selectedId: string | null
  targetId: string | null
  queries: Query[]
}

export type Tool =
  | 'select'
  | 'ruler'
  | 'draw-free'
  | 'draw-line'
  | 'draw-rect'
  | 'draw-ellipse'
  | 'draw-polygon'
  | 'text'
  | 'template-circle'
  | 'template-cone'
  | 'template-line'
  | 'template-square'
  | 'fog-reveal'
  | 'fog-hide'
  | 'fog-reveal-poly'
  | 'fog-hide-poly'
  | 'eraser'
  | 'pin'

/** Target mode: an action waits for its targets to be clicked on the map. */
/** Mirror of Spell.max_targets in backend/app/rules5e/sheet.py (0 = no limit). */
export function maxTargets(sp: SheetSpell, slot: number, characterLevel: number): number {
  const base = sp.targets ?? 0
  if (!base) return 0
  if (sp.level === 0) {
    if (sp.cantrip_scaling !== 'targets') return base
    return base + [5, 11, 17].filter((lv) => characterLevel >= lv).length
  }
  return base + (sp.upcast_targets ?? 0) * Math.max(0, slot - sp.level)
}

export interface Targeting {
  actorId: string
  action: ActAction
  label: string
  /** Several targets: Shift-click to pick, Enter to confirm. Single: a click resolves. */
  multi: boolean
  mode: RollMode
  targets: string[]
  cover: Record<string, 0 | 2 | 5>
  /** Feet. Melee: reach; ranged: normal / long range. */
  range: { reach: number | null; normal: number | null; long: number | null }
  /** Enter with nothing picked still acts (spells with no target, self). */
  allowNone?: boolean
  /** Enter with nothing picked means the actor itself (items, features): never the last targets. */
  selfDefault?: boolean
  /** How many targets the spell allows (shown, never enforced: the GM decides). */
  max?: number
  /** Points of a pool spent (Lay on Hands). */
  amount?: number
  /** Picked for an effect that asks (Hex: an ability). */
  choice?: string
  /** Metamagic options picked for the spell (feature ids), the type Transmuted Spell picks. */
  metamagic?: string[]
  retype?: string
  /** Releases the action the token readied (with the reaction). */
  readied?: boolean
  /** Area spell or action. `fromCaster`: cones, lines and cubes start at the caster (range self
   * or touch); otherwise a cone or line is aimed from a point clicked first (`anchor`). */
  area?: Area & { fromCaster: boolean }
  /** Where the area was placed (see canvas/areas.ts), and the direction of a cone or line. */
  point?: { x: number; y: number }
  dir?: number
  anchor?: { x: number; y: number }
  /** Moving a zone (Moonbeam): its effect, where it is and how far it may go (feet). */
  zoneMove?: { effectId: string; from: { x: number; y: number }; ft: number }
}

/** An area flashed on the map for a moment (instantaneous area spell). */
/** An area shown for a moment (see canvas/areas.ts). */
export interface Flash {
  shape: { kind: 'circle' | 'square' | 'cone' | 'line'; x: number; y: number; size: number; dir: number; width: number }
  color: string
}

/** Another player's live measurement; segment null = they stopped measuring. */
export interface RemoteMeasure {
  player_id: string
  color?: string
  segment: Segment | null
}

export interface Ping {
  x: number
  y: number
  color: string
  pull: boolean
}

/** Events the canvas engine listens to (kept outside Svelte reactivity for speed). */
export interface EngineEvents {
  page: (page: Page, objects: MapObject[]) => void
  pageUpdated: (page: Page) => void
  upsert: (objects: MapObject[]) => void
  removed: (ids: string[]) => void
  preview: (items: PreviewItem[]) => void
  /** The turn order changed: whose turn it is may have changed. */
  turn: () => void
  ping: (ping: Ping) => void
  measure: (m: RemoteMeasure) => void
  selection: (ids: string[]) => void
  focus: (x: number, y: number) => void
  reveal: (x: number, y: number) => void
  /** Target mode started, changed or ended. */
  targeting: () => void
  flash: (f: Flash) => void
  /** The auras on the page changed. */
  auras: () => void
}

type Listeners = { [K in keyof EngineEvents]: Set<EngineEvents[K]> }

export type ToastKind = 'info' | 'success' | 'error'

export interface Toast {
  id: number
  text: string
  kind: ToastKind
  /** How many times the same message came in a row. */
  count: number
}

export interface DrawStyle {
  stroke: string
  fill: string | null
  strokeWidth: number
  fontSize: number
}

export class GameStore {
  status = $state<ConnectionStatus>('connecting')
  /** The game this tab is in; on the open table the identity is the tab's own choice. */
  gameId = OPEN_GAME_ID
  /** The game was deleted (or never existed) while we were connecting. */
  gone = $state(false)
  me = $state<Player | null>(null)
  game = $state<GameState | null>(null)
  players = $state<Player[]>([])
  pages = $state<Page[]>([])
  page = $state<Page | null>(null)
  chat = $state<ChatMessage[]>([])
  selection = $state<string[]>([])
  tool = $state<Tool>('select')
  layer = $state<Layer>('objects')
  toasts = $state<Toast[]>([])
  drawStyle = $state<DrawStyle>({ stroke: DEFAULT_DRAW_COLOR, fill: null, strokeWidth: 4, fontSize: 28 })
  /** Bumped on every object change so UI deriveds can re-read `objects`. */
  objectsVersion = $state(0)
  /** What Ctrl+Z / Ctrl+Y would do (server summary), null = nothing. */
  undoLabel = $state<string | null>(null)
  redoLabel = $state<string | null>(null)
  /** GM history, oldest first; null until requested. */
  history = $state<HistoryEvent[] | null>(null)
  /** Journal: all characters for the GM, only the ones I play for a player. */
  characters = $state<Character[]>([])
  folders = $state<JournalFolder[]>([])
  #openCharacterId = $state<string | null>(null)
  /** Bumped on every open: a minimized sheet opened again comes back as a window. */
  openNonce = $state(0)
  /** Character sheet open in the journal window, if any. */
  get openCharacterId(): string | null {
    return this.#openCharacterId
  }
  set openCharacterId(id: string | null) {
    this.#openCharacterId = id
    if (id) this.openNonce += 1
  }
  /** Journal: handouts (all for the GM, the shared ones for a player). */
  handouts = $state<Handout[]>([])
  /** Player characters I may claim (players without a character). */
  claimable = $state<Claimable[]>([])
  openHandoutId = $state<string | null>(null)
  /** What the GM shows now (players see it as an overlay, the GM as a pill). */
  showing = $state<Shown | null>(null)
  /** The GM paused the game: players cannot move tokens. */
  paused = $state(false)
  /** GM: tokens the Request roll dialog asks (null: closed). */
  rollRequestFor = $state<string[] | null>(null)
  /** GM: the Award dialog (null: closed), prefilled with characters and XP. */
  awardFor = $state<{ characterIds: string[]; xp: number } | null>(null)
  /** Token the sheet was opened from (its own HP and monster state show). */
  openTokenId = $state<string | null>(null)
  /** GM: journal character whose name the chat uses; null = my own name. */
  speakingAs = $state<string | null>(null)
  macros = $state<Macro[]>([])
  tables = $state<RollableTable[]>([])
  decks = $state<Deck[]>([])
  /** My art library. */
  assets = $state<Asset[]>([])
  /** Message waiting for my click on a target token (`@{target|…}`). */
  targetPick = $state<PendingChat | null>(null)
  /** Message waiting for my answers to its roll queries. */
  queryPrompt = $state<PendingChat | null>(null)
  /** 5e sheet rolls: mode, whisper to the GM, target token for attacks. */
  sheetMode = $state<RollMode>('normal')
  sheetGmOnly = $state(false)
  sheetTarget = $state<string | null>(null)
  /** Waiting for a click on the map to choose `sheetTarget`. */
  pickingSheetTarget = $state(false)
  /** Tokens the effect window is open for. */
  effectTargets = $state<string[] | null>(null)
  /** Compendium: last results and the entry being read. */
  compendiumResults = $state<CompendiumItem[]>([])
  compendiumEntry = $state<CompendiumEntry | null>(null)
  /** Results of the item picker (kept apart from the Compendium panel's). */
  itemResults = $state<CompendiumItem[]>([])
  /** Monster search of the encounter builder. */
  encounterResults = $state<CompendiumItem[]>([])
  /** GM: the encounter the next map click places (null: none). */
  placingEncounter = $state<{ id: string; layer: 'objects' | 'gm' } | null>(null)
  /** Rules texts by ref (features, traits, feats, items), fetched once. */
  ruleTexts = $state<Record<string, string>>({})
  private textsAsked = new Set<string>()
  /** The game's homebrew (the GM sees all of it). */
  homebrew = $state<HomebrewEntry[]>([])
  /** GM: the rules editor, open on a kind and maybe an entry. */
  rulesEditor = $state<{ kind: DefKind; key: string | null } | null>(null)
  /** The conditions as data (from the server). */
  conditions = $state<ConditionDef[]>([])
  /** Auras on the current page (not reactive: drawn by the engine). */
  auras: Aura[] = []
  /** Character wizard: open (null = closed; '' = a new character, else the one to rebuild). */
  wizardFor = $state<string | null>(null)
  /** The SRD catalog as fetched; `catalog` adds the game's own subclasses and origins. */
  baseCatalog = $state<CompendiumCatalog | null>(null)
  catalog = $derived(withHomebrew(this.baseCatalog, this.homebrew))
  catalogV = ''
  /** Version the server runs; set from welcome. */
  serverVersion = $state(__APP_VERSION__)
  buildPreview = $state<BuildPreview | null>(null)
  /** Answer to the wizard's Quick build: the build with every choice filled. */
  quickBuild = $state<BuildPreview | null>(null)
  rolledScores = $state<number[] | null>(null)
  private previewSeq = 0

  /** GM: actions are hidden from the players (only their results show on the map). */
  hiddenActions = $state(false)

  /** Reactions offered by the server (opportunity attacks): never stored, they expire. */
  prompts = $state<CombatPrompt[]>([])

  /** Action waiting for its targets on the map. */
  targeting = $state<Targeting | null>(null)
  /** Last targets of each actor token: Enter in target mode reuses them. */
  private lastTargets = new Map<string, string[]>()

  /** Catalog of game options (from the server); values are in `game.settings`. */
  options = $state<GameOption[]>([])

  /** Objects of the viewed page. Plain Map: the engine reads it every frame. */
  readonly objects = new Map<string, MapObject>()

  private socket: GameSocket | null = null
  private identity: Identity | null = null
  /** Last event seq seen, and whether the loaded page is complete: then a reconnect resumes. */
  private lastSeq = 0
  private pageSynced = false
  private toastSeq = 0
  private chatSeq = 0
  /** Sent chat messages by request id, until the server takes them or asks for more. */
  private pendingChats = new Map<string, PendingChat>()
  private readonly listeners: Listeners = {
    page: new Set(),
    pageUpdated: new Set(),
    upsert: new Set(),
    removed: new Set(),
    preview: new Set(),
    turn: new Set(),
    ping: new Set(),
    measure: new Set(),
    selection: new Set(),
    focus: new Set(),
    reveal: new Set(),
    targeting: new Set(),
    flash: new Set(),
    auras: new Set(),
  }

  get isGm(): boolean {
    return this.me?.is_gm ?? false
  }

  /** Value of a game option, with its default. */
  option<T extends OptionValue = OptionValue>(key: string): T {
    const value = this.game?.settings[key]
    const def = this.options.find((o) => o.key === key)?.default
    return (value ?? def) as T
  }

  setOption(key: string, value: OptionValue): void {
    this.send({ type: 'game.options', patch: { [key]: value } })
  }

  /** My personal settings, with defaults. */
  get settings(): Required<Omit<PlayerSettings, 'locale'>> & Pick<PlayerSettings, 'locale'> {
    return { wheel: 'zoom', chat_timestamps: true, turn_autoselect: true, turn_chime: false, onboarding: {}, ...this.me?.settings }
  }

  /** The character I play: players speak in chat with its name. */
  get myCharacter(): Character | null {
    const me = this.me
    if (!me || me.is_gm) return null
    const mine = this.characters.filter((c) => c.player_id === me.id && !c.archived)
    return mine.sort((a, b) => a.name.localeCompare(b.name))[0] ?? null
  }

  character(id: string | null | undefined): Character | undefined {
    return id ? this.characters.find((c) => c.id === id) : undefined
  }

  /** A token's walking speed after its conditions and effects (undefined: no sheet). */
  speedOf(obj: MapObject | undefined): number | undefined {
    const sheet = this.character(obj?.props.represents)?.sheet
    if (!obj || !sheet) return undefined
    const mods = modifiersOf(obj.props.statuses ?? [], obj.props.effects ?? [], sheet.exhaustion ?? 0, this.conditions)
    return speedAfter(sheet.speed, [...mods, ...this.zoneModifiers(obj)])
  }

  /** Mirror of GameServer.disposition: party / neutral / hostile. */
  dispositionOf(o: MapObject): string {
    const set = o.props.disposition
    if (set === 'party' || set === 'neutral' || set === 'hostile') return set
    const pc = this.character(o.props.represents)?.sheet?.kind === 'pc'
    return (o.props.controlled_by ?? []).length || pc ? 'party' : 'hostile'
  }

  /** Every zone on a page, with the token whose effect it is. */
  zonesOn(pageId: string): { holder: MapObject; effect: Effect; zone: Zone }[] {
    const out: { holder: MapObject; effect: Effect; zone: Zone }[] = []
    for (const o of this.objects.values()) {
      if (o.page_id !== pageId || o.kind !== 'token') continue
      for (const e of (o.props.effects ?? []) as Effect[]) if (e.zone && e.zone.page_id === pageId) out.push({ holder: o, effect: e, zone: e.zone })
    }
    return out
  }

  /** Mirror of GameServer._zone_affects. */
  zoneAffects(holder: MapObject, zone: Zone, o: MapObject): boolean {
    if (o.kind !== 'token' || (o.props.statuses ?? []).includes('dead')) return false
    if (zone.affects === 'all') return true
    if (zone.affects === 'chosen') return !(zone.spared ?? []).includes(o.id)
    if (o.id === holder.id) return false
    return zone.affects === 'others' || this.dispositionOf(o) !== this.dispositionOf(holder)
  }

  /** Mirror of GameServer._zone_inside: what the zones a creature is in give it there. */
  zoneModifiers(obj: MapObject): Modifier[] {
    const cell = this.pages.find((p) => p.id === obj.page_id)?.grid_size ?? 70
    const out: Modifier[] = []
    for (const { holder, zone } of this.zonesOn(obj.page_id)) {
      if (!zone.inside?.length || !this.zoneAffects(holder, zone, obj)) continue
      const shape = place(zone, zone.follows ? holder : { x: zone.x, y: zone.y }, zone.dir, holder, cell)
      if (covered(obj, shape, cell)) out.push(...zone.inside)
    }
    return out
  }

  /** The zones this token's caster can move now (Moonbeam, Flaming Sphere). */
  movableZones(obj: MapObject | undefined): { effect: Effect; zone: Zone }[] {
    if (!obj) return []
    return ((obj.props.effects ?? []) as Effect[])
      .filter((e) => e.zone && e.zone.page_id === obj.page_id && (e.zone.move_ft ?? 0) > 0 && !e.zone.follows)
      .map((e) => ({ effect: e, zone: e.zone as Zone }))
  }

  /** The zones of this token whose spared creatures its caster chooses (Spirit Guardians). */
  sparingZones(obj: MapObject | undefined): { effect: Effect; zone: Zone }[] {
    if (!obj) return []
    return ((obj.props.effects ?? []) as Effect[])
      .filter((e) => e.zone && e.zone.page_id === obj.page_id && e.zone.affects === 'chosen')
      .map((e) => ({ effect: e, zone: e.zone as Zone }))
  }

  /** Tick the tokens on the page a zone leaves alone, then send them. */
  async spareZone(holderId: string, effect: Effect): Promise<void> {
    const holder = this.objects.get(holderId)
    const zone = effect.zone
    if (!holder || !zone) return
    const tokens = [...this.objects.values()].filter((o) => o.kind === 'token' && o.page_id === holder.page_id)
    const options = tokens.map((o) => ({ value: o.id, label: o.props.name || '…' }))
    const spared = await ui.pick(t('store.spareZone', { zone: zone.name }), options, zone.spared ?? [])
    if (spared === null) return
    this.send({ type: 'zone.spare', token_id: holderId, effect_id: effect.id, spared })
  }

  /** Aim where a zone goes: target mode with its area, from where it is now. */
  startZoneMove(holderId: string, effect: Effect): void {
    const zone = effect.zone
    if (!zone) return
    this.startTargeting({
      actorId: holderId,
      action: { kind: 'standard', id: 'zone' },
      label: t('store.moveZone', { zone: zone.name }),
      multi: true,
      allowNone: true,
      range: { reach: null, normal: null, long: null },
      area: { shape: zone.shape, size_ft: zone.size_ft, width_ft: zone.width_ft, fromCaster: false },
      zoneMove: { effectId: effect.id, from: { x: zone.x, y: zone.y }, ft: zone.move_ft ?? 0 },
    })
  }

  /** Mirror of PLAYER_CHARACTER_FIELDS on the server: the GM edits everything. */
  canEditCharacter(c: Character): boolean {
    return this.isGm || (!!this.me && c.player_id === this.me.id)
  }

  get measurement(): Measurement {
    return this.game?.settings.measurement ?? 'metric'
  }

  updateSettings(patch: PlayerSettings): void {
    if (!this.me) return
    this.me = { ...this.me, settings: { ...this.me.settings, ...patch } }
    this.send({ type: 'player.update', settings: patch })
  }

  updateProfile(patch: { name?: string; color?: string }): void {
    if (!this.identity) return
    // Keep the tab identity in sync, or a reconnect would send the old name back.
    this.identity = { ...this.identity, ...patch }
    if (this.gameId === OPEN_GAME_ID) saveIdentity(this.identity)
    this.send({ type: 'player.update', ...patch })
  }

  connect(identity: Identity, gameId = OPEN_GAME_ID): void {
    this.identity = identity
    this.gameId = gameId
    this.gone = false
    this.socket?.close()
    this.socket = new GameSocket(
      {
        onOpen: () => {
          if (!this.identity) return
          const token = devToken() ?? undefined
          this.send({ type: 'hello', player: this.identity, resume: this.resumeInfo(), token })
        },
        onStatus: (s) => (this.status = s),
        onMessage: (m) => this.receive(m),
        onGone: () => (this.gone = true),
      },
      gameId,
    )
  }

  disconnect(): void {
    this.socket?.close()
    this.socket = null
    this.me = null
    this.pageSynced = false
  }

  /** On reconnect, ask only for what changed since the last message, if the page is complete. */
  private resumeInfo() {
    if (!this.pageSynced || !this.page) return undefined
    return { seq: this.lastSeq, page_id: this.page.id, chat_id: this.chat.at(-1)?.id }
  }

  send(msg: ClientMessage): void {
    this.socket?.send(msg)
  }

  on<K extends keyof EngineEvents>(event: K, fn: EngineEvents[K]): () => void {
    this.listeners[event].add(fn)
    return () => this.listeners[event].delete(fn)
  }

  private emit<K extends keyof EngineEvents>(event: K, ...args: Parameters<EngineEvents[K]>): void {
    for (const fn of this.listeners[event]) (fn as (...a: unknown[]) => void)(...args)
  }

  /** A short message: errors stay longer; the same message again counts up instead of stacking. */
  toast(text: string, kind: ToastKind = 'info'): void {
    const same = this.toasts.find((t) => t.text === text && t.kind === kind)
    if (same) {
      same.count++
      return
    }
    const id = ++this.toastSeq
    this.toasts.push({ id, text, kind, count: 1 })
    setTimeout(() => this.dismissToast(id), kind === 'error' ? 6000 : 4000)
  }

  dismissToast(id: number): void {
    this.toasts = this.toasts.filter((t) => t.id !== id)
  }

  // --- Incoming ---------------------------------------------------------------

  private requests = new Map<string, { resolve: (m: ServerMessage) => void; reject: (e: Error) => void }>()
  private requestSeq = 0

  /** Send a message and wait for the server's answer with the same `rid` (an error rejects). */
  request<T extends ServerMessage['type']>(msg: ClientMessage, reply: T): Promise<Extract<ServerMessage, { type: T }>> {
    const rid = `req-${++this.requestSeq}`
    return new Promise((resolve, reject) => {
      this.requests.set(rid, {
        resolve: (m) => (m.type === reply ? resolve(m as Extract<ServerMessage, { type: T }>) : reject(new Error('unexpected reply'))),
        reject,
      })
      this.send({ ...msg, rid } as ClientMessage)
    })
  }

  private receive(msg: ServerMessage): void {
    if (msg.seq !== undefined) this.lastSeq = msg.seq
    const rid = 'rid' in msg ? msg.rid : undefined
    const waiting = rid ? this.requests.get(rid) : undefined
    if (waiting && rid) {
      this.requests.delete(rid)
      if (msg.type === 'error') {
        waiting.reject(new Error(msg.detail))
      } else {
        waiting.resolve(msg)
        return
      }
    }
    switch (msg.type) {
      case 'options':
        this.options = msg.options
        break
      case 'welcome':
        // The server may hand back an existing player with the same name.
        if (this.identity && this.identity.id !== msg.you.id) {
          this.identity = { ...this.identity, id: msg.you.id }
          if (this.gameId === OPEN_GAME_ID) saveIdentity(this.identity)
        }
        this.me = msg.you
        // The language follows the player across devices; a first visit tells the server.
        if (msg.you.settings?.locale) i18n.locale = msg.you.settings.locale
        else this.updateSettings({ locale: i18n.locale })
        this.options = msg.options
        this.catalogV = msg.catalog_v
        this.serverVersion = msg.version
        this.homebrew = msg.homebrew ?? []
        this.conditions = msg.conditions ?? []
        this.game = msg.game
        this.emit('turn')
        this.players = msg.players
        this.pages = sortPages(msg.pages)
        this.macros = msg.macros
        this.tables = msg.tables
        this.decks = msg.decks
        this.assets = msg.assets
        this.characters = msg.journal.characters
        this.handouts = msg.journal.handouts ?? []
        this.claimable = msg.journal.claimable ?? []
        this.folders = msg.journal.folders
        if (this.speakingAs && !this.character(this.speakingAs)) this.speakingAs = null
        if (msg.chat_mode === 'append') {
          // Missed messages, plus older cards that changed meanwhile: upsert by id.
          for (const m of msg.chat) {
            const i = this.chat.findIndex((c) => c.id === m.id)
            if (i >= 0) this.chat[i] = m
            else this.chat.push(m)
          }
        }
        else this.chat = msg.chat
        if (!msg.you.is_gm) this.layer = 'objects'
        // Until the page arrives the loaded one is not up to date.
        this.pageSynced = false
        if (this.history) this.send({ type: 'history.get' })
        break
      case 'page.snapshot':
        this.page = msg.page
        this.objects.clear()
        this.auras = []
        for (const o of msg.objects) this.objects.set(o.id, o)
        this.setSelection([])
        this.objectsVersion++
        this.pageSynced = true
        this.emit('page', msg.page, msg.objects)
        break
      case 'page.resume': {
        // Same page as before the disconnection: apply only the differences.
        this.page = msg.page
        for (const id of msg.removed) this.objects.delete(id)
        for (const o of msg.objects) this.objects.set(o.id, o)
        this.setSelection(this.selection.filter((id) => this.objects.has(id)))
        this.objectsVersion++
        this.pageSynced = true
        this.emit('pageUpdated', msg.page)
        this.emit('removed', msg.removed)
        this.emit('upsert', msg.objects)
        break
      }
      case 'page.updated':
        if (this.page?.id === msg.page.id) {
          this.page = msg.page
          this.emit('pageUpdated', msg.page)
        }
        break
      case 'pages':
        this.pages = sortPages(msg.pages)
        break
      case 'page.created':
        break
      case 'game':
        this.game = msg.game
        this.emit('turn')
        break
      case 'players':
        this.players = msg.players
        if (this.me) {
          const me = msg.players.find((p) => p.id === this.me!.id)
          // The public list has no settings: keep mine.
          if (me) this.me = { ...me, settings: this.me.settings }
        }
        break
      case 'obj.upsert': {
        const mine = msg.objects.filter((o) => o.page_id === this.page?.id)
        for (const o of mine) this.objects.set(o.id, o)
        this.objectsVersion++
        this.emit('upsert', mine)
        break
      }
      case 'obj.removed':
        for (const id of msg.ids) this.objects.delete(id)
        this.setSelection(this.selection.filter((id) => !msg.ids.includes(id)))
        this.objectsVersion++
        this.emit('removed', msg.ids)
        break
      case 'obj.preview':
        this.emit('preview', msg.items)
        break
      case 'chat.update': {
        const i = this.chat.findIndex((m) => m.id === msg.message.id)
        if (i >= 0) this.chat[i] = msg.message
        break
      }
      case 'chat':
        this.chat.push(msg.message)
        if (this.chat.length > 500) this.chat.splice(0, this.chat.length - 500)
        break
      case 'measure':
        if (msg.page_id === this.page?.id) this.emit('measure', msg)
        break
      case 'combat.prompt': {
        const p = msg.prompt
        this.prompts = [...this.prompts.filter((x) => x.target_id !== p.target_id || x.actor_id !== p.actor_id), p]
        setTimeout(() => (this.prompts = this.prompts.filter((x) => x.id !== p.id)), 15000)
        break
      }
      case 'combat.flash':
        if (msg.page_id === this.page?.id) this.emit('flash', msg)
        break
      case 'ping':
        if (msg.page_id === this.page?.id) this.emit('ping', msg)
        break
      case 'error':
        this.toast(msg.detail, 'error')
        break
      case 'notice':
        this.toast(msg.detail)
        break
      case 'undo.state':
        this.undoLabel = msg.undo
        this.redoLabel = msg.redo
        break
      case 'history':
        this.history = msg.events
        break
      case 'history.add':
        if (this.history) {
          this.history.push(msg.event)
          if (this.history.length > 200) this.history.splice(0, this.history.length - 200)
        }
        break
      case 'journal.claimable':
        this.claimable = msg.characters
        break
      case 'pause':
        this.paused = msg.paused
        break
      case 'show':
        this.showing = msg.show
        break
      case 'journal.upsert':
        for (const c of msg.characters ?? []) upsertById(this.characters, c)
        for (const f of msg.folders ?? []) upsertById(this.folders, f)
        for (const h of msg.handouts ?? []) upsertById(this.handouts, h)
        break
      case 'compendium.results':
        if (msg.rid === 'items') this.itemResults = msg.items
        else if (msg.rid === 'encounter') this.encounterResults = msg.items
        else this.compendiumResults = msg.items
        break
      case 'char.build_preview.result':
        // Only the answer to the latest preview counts; Quick build has its own channel.
        if (msg.rid === 'quick') this.quickBuild = msg
        else if (msg.rid === String(this.previewSeq)) this.buildPreview = msg
        break
      case 'char.roll_abilities.result':
        this.rolledScores = msg.values
        break
      case 'homebrew.list':
        this.homebrew = msg.entries
        break
      case 'auras':
        this.auras = msg.page_id === this.page?.id ? msg.auras : []
        this.emit('auras')
        break
      case 'conditions':
        // The GM edited a condition: speeds and what creatures can do follow it.
        this.conditions = msg.conditions
        break
      case 'homebrew.saved':
        this.toast(t('store.savedHomebrew'), 'success')
        break
      case 'char.built':
        this.wizardFor = null
        this.buildPreview = null
        this.openCharacterId = msg.character_id
        break
      case 'compendium.texts.result':
        this.ruleTexts = { ...this.ruleTexts, ...msg.texts }
        break
      case 'compendium.entry':
        this.compendiumEntry = msg.entry
        break
      case 'compendium.added':
        this.openCharacterId = msg.character_id
        break
      case 'macro.upsert':
        for (const m of msg.macros) upsertById(this.macros, m)
        break
      case 'table.upsert':
        for (const t of msg.tables) upsertById(this.tables, t)
        break
      case 'table.removed':
        this.tables = this.tables.filter((t) => !msg.ids.includes(t.id))
        break
      case 'deck.upsert':
        for (const d of msg.decks) upsertById(this.decks, d)
        break
      case 'deck.removed':
        this.decks = this.decks.filter((d) => !msg.ids.includes(d.id))
        break
      case 'asset.upsert':
        for (const a of msg.assets) upsertById(this.assets, a)
        break
      case 'asset.removed':
        this.assets = this.assets.filter((a) => !msg.ids.includes(a.id))
        break
      case 'macro.removed':
        this.macros = this.macros.filter((m) => !msg.ids.includes(m.id))
        break
      case 'chat.needs': {
        const pending = msg.rid ? this.pendingChats.get(msg.rid) : undefined
        if (msg.rid) this.pendingChats.delete(msg.rid)
        if (!pending) break
        if (msg.target) {
          // The mode banner explains what to do.
          this.targetPick = pending
        } else {
          this.queryPrompt = { ...pending, queries: msg.queries }
        }
        break
      }
      case 'journal.removed': {
        const chars = new Set(msg.character_ids ?? [])
        const folders = new Set(msg.folder_ids ?? [])
        if (chars.size) this.characters = this.characters.filter((c) => !chars.has(c.id))
        if (folders.size) this.folders = this.folders.filter((f) => !folders.has(f.id))
        if (this.openCharacterId && chars.has(this.openCharacterId)) this.openCharacterId = null
        const papers = new Set(msg.handout_ids ?? [])
        if (papers.size) this.handouts = this.handouts.filter((h) => !papers.has(h.id))
        if (this.openHandoutId && papers.has(this.openHandoutId)) this.openHandoutId = null
        if (this.speakingAs && chars.has(this.speakingAs)) this.speakingAs = null
        break
      }
      case 'history.update': {
        const e = this.history?.find((h) => h.seq === msg.event_seq)
        if (e) e.reverted = msg.reverted
        break
      }
    }
  }

  // --- Selection --------------------------------------------------------------

  setSelection(ids: string[]): void {
    const same = ids.length === this.selection.length && ids.every((id, i) => this.selection[i] === id)
    if (same) return
    this.selection = ids
    this.emit('selection', ids)
  }

  focus(x: number, y: number): void {
    this.emit('focus', x, y)
  }

  /** Bring a point into view only if it is off screen. */
  reveal(x: number, y: number): void {
    this.emit('reveal', x, y)
  }

  // --- Permissions (mirror of backend/app/game/permissions.py) ----------------

  controls(obj: MapObject): boolean {
    const me = this.me
    if (!me) return false
    if (me.is_gm) return true
    if (obj.layer !== 'objects') return false
    const by: string[] = obj.props.controlled_by ?? []
    if (by.includes('all') || by.includes(me.id)) return true
    return ['path', 'text', 'template'].includes(obj.kind) && obj.owner_id === me.id
  }

  canDelete(obj: MapObject): boolean {
    const me = this.me
    if (!me) return false
    return me.is_gm || (['path', 'text', 'template'].includes(obj.kind) && obj.owner_id === me.id)
  }

  // --- Outgoing (optimistic) --------------------------------------------------

  createObjects(objects: Omit<MapObject, 'owner_id' | 'z'>[]): void {
    this.send({ type: 'obj.create', objects })
  }

  updateObjects(patches: ObjectPatch[], via?: Record<string, number[]>): void {
    if (!patches.length) return
    const changed: MapObject[] = []
    for (const patch of patches) {
      const obj = this.objects.get(patch.id)
      if (!obj) continue
      const { props, ...rest } = patch
      const next: MapObject = { ...obj, ...rest }
      if (props) {
        const merged: Record<string, unknown> = { ...obj.props, ...props }
        for (const k of Object.keys(merged)) if (merged[k] === null) delete merged[k]
        next.props = merged
      }
      this.objects.set(next.id, next)
      changed.push(next)
    }
    this.objectsVersion++
    this.emit('upsert', changed)
    this.send({ type: 'obj.update', patches, ...(via && { via }) })
  }

  updateProps(id: string, props: Record<string, unknown>): void {
    this.updateObjects([{ id, props }])
  }

  deleteObjects(ids: string[]): void {
    const allowed = ids.filter((id) => {
      const o = this.objects.get(id)
      return o && this.canDelete(o)
    })
    if (allowed.length) this.send({ type: 'obj.delete', ids: allowed })
  }

  preview(items: PreviewItem[]): void {
    // Dragging only locked objects moves nothing: nothing to send.
    if (items.length) this.send({ type: 'obj.preview', items })
  }

  /** Show my ruler / drag distance to the other viewers; null hides it. */
  shareMeasure(segment: Segment | null, objectId?: string): void {
    if (this.page) this.send({ type: 'measure', page_id: this.page.id, segment, object_id: objectId })
  }

  /** Middle of the map view in page pixels: set by the map once it is mounted. */
  viewCenter: () => { x: number; y: number } = () => ({ x: 0, y: 0 })

  // --- GM tools -------------------------------------------------------------

  createTable(name: string): void {
    this.send({ type: 'table.create', id: crypto.randomUUID(), name })
  }

  updateTable(id: string, patch: { name?: string; show_players?: boolean; items?: TableItem[] }): void {
    this.send({ type: 'table.update', id, ...patch })
  }

  deleteTable(id: string): void {
    this.send({ type: 'table.delete', id })
  }

  /** Show side `side` of multi-sided tokens; null = a random side, picked by the server. */
  tokenSide(ids: string[], side: number | null): void {
    this.send({ type: 'token.side', ids, side })
  }

  createDeck(name: string): void {
    this.send({ type: 'deck.create', id: crypto.randomUUID(), name })
  }

  updateDeck(
    id: string,
    patch: { name?: string; back?: string | null; cards?: Card[]; settings?: Partial<Deck['settings']> },
  ): void {
    this.send({ type: 'deck.update', id, ...patch })
  }

  deleteDeck(id: string): void {
    this.send({ type: 'deck.delete', id })
  }

  deckAction(
    deckId: string,
    action: DeckActionKind,
    extra: {
      count?: number
      player_id?: string | null
      card_ids?: string[]
      object_ids?: string[]
      x?: number
      y?: number
      face_down?: boolean
    } = {},
  ): void {
    const onPage = action === 'play' ? { page_id: this.page?.id ?? null } : {}
    this.send({ type: 'deck.action', deck_id: deckId, action, ...onPage, ...extra })
  }

  addAsset(asset: Omit<Asset, 'id' | 'folder' | 'tags'> & { folder?: string; tags?: string[] }): void {
    this.send({ type: 'asset.create', id: crypto.randomUUID(), ...asset })
  }

  updateAsset(id: string, patch: { name?: string; folder?: string; tags?: string[] }): void {
    this.send({ type: 'asset.update', id, ...patch })
  }

  deleteAssets(ids: string[]): void {
    if (ids.length) this.send({ type: 'asset.delete', ids })
  }

  /** Send chat text; macros, @{selected|…} and queries are expanded by the server.
   *  `selectedId`: the token for @{selected|…}, by default the only selected one. */
  sendChat(text: string, selectedId: string | null = this.selection.length === 1 ? this.selection[0] : null): void {
    this.sendPending({ text, selectedId, targetId: null, queries: [] })
  }

  private sendPending(p: PendingChat, answers?: string[]): void {
    const rid = `chat-${++this.chatSeq}`
    this.pendingChats.set(rid, p)
    if (this.pendingChats.size > 50) this.pendingChats.delete(this.pendingChats.keys().next().value!)
    this.send({
      type: 'chat.send',
      rid,
      text: p.text,
      as_character: this.isGm ? this.speakingAs : null,
      selected_id: p.selectedId,
      target_id: p.targetId,
      answers,
    })
  }

  /** The token clicked as target: for the sheet, or to send the waiting message again. */
  pickTarget(id: string): void {
    if (this.pickingSheetTarget) {
      this.pickingSheetTarget = false
      this.sheetTarget = id
      return
    }
    const p = this.targetPick
    this.targetPick = null
    if (p) this.sendPending({ ...p, targetId: id })
  }

  cancelTarget(): void {
    this.targetPick = null
    this.pickingSheetTarget = false
  }

  /** The token acting for a character: the selected one if it represents it, else one on this page. */
  tokenFor(characterId: string): string | null {
    for (const id of this.selection) if (this.objects.get(id)?.props.represents === characterId) return id
    for (const o of this.objects.values()) if (o.kind === 'token' && o.props.represents === characterId) return o.id
    return null
  }

  /** Roll from a 5e sheet; the server computes the formula from the sheet and the conditions. */
  sheetRoll(
    characterId: string,
    roll: SheetRollKind,
    key: string | null = null,
    opts: { crit?: boolean; tokenId?: string | null; targetId?: string | null } = {},
  ): void {
    const targetId = opts.targetId !== undefined ? opts.targetId : this.sheetTarget
    const actor = opts.tokenId !== undefined ? opts.tokenId : this.tokenFor(characterId)
    if (roll === 'attack' && key && actor) {
      // With a token on the map an attack is a combat action: resolved and applied.
      const targets =
        targetId && this.objects.has(targetId)
          ? [targetId]
          : this.selection.filter((id) => id !== actor && this.objects.get(id)?.kind === 'token')
      this.act(actor, { kind: 'attack', id: key }, targets, {
        mode: this.sheetMode,
        hidden: this.sheetGmOnly && this.isGm,
      })
      return
    }
    this.send({
      type: 'sheet.roll',
      character_id: characterId,
      roll,
      key,
      mode: this.sheetMode,
      crit: opts.crit ?? false,
      token_id: opts.tokenId !== undefined ? opts.tokenId : this.tokenFor(characterId),
      target_id: targetId && this.objects.has(targetId) ? targetId : null,
      gm_only: this.sheetGmOnly,
    })
  }

  answerQueries(answers: string[] | null): void {
    const p = this.queryPrompt
    this.queryPrompt = null
    if (p && answers) this.sendPending(p, answers)
  }

  /** Run a chat button: `~Character|Ability`, `#Macro` or a game action `!name args…`. */
  runButton(target: string): void {
    if (target.startsWith('!')) {
      const [name, ...args] = target.slice(1).trim().split(/\s+/)
      const arg = (i: number) => (args[i] && args[i] !== '-' ? args[i] : null)
      if (name === 'damage') {
        this.sheetRoll(args[0], 'damage', args[1], { crit: args[2] === '1', tokenId: arg(3), targetId: arg(4) })
      } else if (name === 'saves') {
        // !saves <character> <spell> <slot> <caster token|-> <target,ids>
        this.send({
          type: 'spell.saves',
          character_id: args[0],
          spell_id: args[1],
          slot: Number(args[2]),
          token_id: arg(3),
          target_ids: (args[4] ?? '').split(',').filter(Boolean),
        })
      } else if (name === 'award') {
        // !award <xp> <character,ids>
        if (!this.isGm) this.toast(t('store.onlyGmAwards'), 'error')
        else this.awardFor = { xp: Number(args[0]) || 0, characterIds: (args[1] ?? '').split(',').filter(Boolean) }
      } else if (name === 'deathsave') {
        this.sheetRoll(args[0], 'death_save')
      } else if (name === 'apply') {
        // !apply damage <amount> <type|-> <token id|sel> [half]
        const ids = args[3] === 'sel' ? [...this.selection] : [args[3]]
        if (!ids.length) this.toast(t('store.selectFirst'))
        else this.applyHp(ids, args[0] as HpChange, Number(args[1]), arg(2), args[4] === 'half')
      }
      return
    }
    this.sendChat(target.startsWith('~') ? `%{${target.slice(1)}}` : target)
  }

  /** Damage, healing or temporary hit points; the server applies resistances and death rules. */
  applyHp(tokenIds: string[], kind: HpChange, amount: number, damageType: string | null = null, half = false): void {
    if (!Number.isFinite(amount) || amount < 0) return
    this.send({ type: 'combat.apply', token_ids: tokenIds, kind, amount: Math.round(amount), damage_type: damageType, half })
  }

  /** One combat action: the server rolls, compares, applies and posts the card. */
  act(
    actorId: string,
    action: ActAction,
    targets: string[],
    opts: {
      mode?: RollMode
      cover?: Record<string, 0 | 2 | 5>
      hidden?: boolean
      reaction?: boolean
      point?: { x: number; y: number }
      dir?: number
      amount?: number
      choice?: string
      metamagic?: string[]
      retype?: string
      ready?: ActAction
      trigger?: string
      readied?: boolean
    } = {},
  ): void {
    this.send({
      type: 'combat.act',
      actor_id: actorId,
      action,
      targets: targets.map((id) => ({ id, cover: opts.cover?.[id] ?? 0 })),
      point: opts.point ?? null,
      dir: opts.dir ?? null,
      mode: opts.mode ?? 'normal',
      hidden: opts.hidden ?? (this.isGm && this.hiddenActions),
      reaction: opts.reaction ?? false,
      amount: opts.amount,
      choice: opts.choice ?? null,
      metamagic: opts.metamagic ?? [],
      retype: opts.retype ?? null,
      ...(opts.ready ? { ready: opts.ready, trigger: opts.trigger ?? '' } : {}),
      ...(opts.readied ? { readied: true } : {}),
    })
  }

  /** The Ready action: pick the attack or spell to hold (and its slot), then say what
   *  triggers it. The action is spent now; the held one is released with the reaction. */
  async startReady(actorId: string): Promise<void> {
    const sheet = this.character(this.objects.get(actorId)?.props.represents)?.sheet
    if (!sheet) return
    const choices = [
      ...sheet.attacks.filter((a) => a.cost !== 'legendary').map((a) => ({ value: `attack:${a.id}`, label: `⚔ ${a.name}` })),
      ...sheet.spells
        .filter((sp) => (sp.prepared || sp.level === 0) && !sp.on && (sp.casting_time ?? 'action') === 'action')
        .map((sp) => ({ value: `spell:${sp.id}`, label: `✦ ${sp.name}` })),
    ]
    const picked = await ui.choose(t('store.readyWhat'), choices)
    if (!picked) return
    const [kind, id] = picked.split(':') as ['attack' | 'spell', string]
    let slot: number | null = null
    const spell = kind === 'spell' ? sheet.spells.find((sp) => sp.id === id) : undefined
    if (spell && spell.level > 0) {
      const left = new Map<number, number>()
      for (const [lv, s] of Object.entries(sheet.spellcasting.slots)) {
        if (Number(lv) >= spell.level && s.used < s.max) left.set(Number(lv), s.max - s.used)
      }
      const pact = sheet.spellcasting.pact
      if (pact && pact.level >= spell.level && pact.used < pact.max) left.set(pact.level, (left.get(pact.level) ?? 0) + pact.max - pact.used)
      const levels = [...left.keys()].sort((a, b) => a - b)
      if (!levels.length) {
        this.toast(t('play.noSlots', { name: spell.name }), 'error')
        return
      }
      if (levels.length > 1) {
        const lv = await ui.choose(t('store.readySlot', { name: spell.name }), levels.map((n) => ({ value: String(n), label: t('store.slotLevel', { n, left: left.get(n) ?? 0 }) })))
        if (!lv) return
        slot = Number(lv)
      } else slot = levels[0]
    }
    const trigger = await ui.ask(t('store.readyTrigger'), '', t('store.readyOk'))
    if (!trigger?.trim()) return
    this.act(actorId, { kind: 'standard', id: 'ready' }, [], { ready: { kind, id, slot }, trigger: trigger.trim() })
  }

  /** Release what the token readied: pick the targets as for the attack or the spell. */
  releaseReady(actorId: string): void {
    const sheet = this.character(this.objects.get(actorId)?.props.represents)?.sheet
    const ready = this.game?.turn_order.find((e) => e.object_id === actorId)?.ready
    if (!sheet || !ready) return
    if (ready.kind === 'attack') {
      const a = sheet.attacks.find((x) => x.id === ready.id)
      if (a) this.startAttack(actorId, a, true)
    } else {
      const sp = sheet.spells.find((x) => x.id === ready.id)
      if (sp) this.startSpell(actorId, sp, ready.slot, undefined, { ids: [] }, true)
    }
  }

  /** Metamagic for a spell (Sorcerer): undefined when the caster has none that fits or no
   *  points, null if the player cancels. */
  async pickMetamagic(sheet: Sheet | null | undefined, sp: SheetSpell): Promise<{ ids: string[]; retype?: string } | null | undefined> {
    const meta = await this.pickMetaOptions(sheet, sp)
    if (meta === null || meta?.retype || !sp.damage_choice?.length) return meta
    // A spell whose damage type the caster picks (Sorcerous Burst).
    const kind = await ui.choose(
      t('store.pickDamageType', { name: sp.name }),
      sp.damage_choice.map((k) => ({ value: k, label: damageType(k) })),
    )
    if (kind === null) return null
    return { ids: meta?.ids ?? [], retype: kind }
  }

  private async pickMetaOptions(sheet: Sheet | null | undefined, sp: SheetSpell): Promise<{ ids: string[]; retype?: string } | null | undefined> {
    if (!sheet) return undefined
    const left = (id: string | null | undefined): number => {
      const r = sheet.resources.find((x) => x.id === id)
      return r ? r.max - r.used : Infinity
    }
    const fits = (m: Metamagic): boolean => {
      const duration = (sp.duration ?? '').toLowerCase()
      const ok: Record<string, boolean> = {
        save: !!sp.save,
        attack: !!sp.attack,
        action: (sp.casting_time ?? 'action') === 'action',
        damage: !!sp.damage || (sp.extra_damage ?? []).some((x) => x.formula),
        duration: !!duration && !duration.includes('instant') && !duration.includes('round'),
        more_targets: (sp.upcast_targets ?? 0) > 0,
      }
      return m.needs.every((n) => ok[n])
    }
    const options = sheet.features.filter((f) => f.use?.kind === 'metamagic' && f.use.metamagic && fits(f.use.metamagic) && f.use.amount <= left(f.resource_id))
    if (!options.length) return undefined
    const picked = await ui.choose(t('store.metamagicFor', { name: sp.name }), [
      { value: '', label: t('store.noMetamagic') },
      ...options.map((f) => ({ value: f.id, label: t('store.metamagicOption', { name: f.name, n: f.use?.amount ?? 1 }) })),
    ])
    if (picked === null) return null
    if (!picked) return { ids: [] }
    const retype = options.find((f) => f.id === picked)?.use?.metamagic?.retype ?? []
    if (retype.length && retype.includes((sp.damage_type ?? '').toLowerCase())) {
      const kind = await ui.choose(
        t('store.pickDamageType', { name: sp.name }),
        retype.map((k) => ({ value: k, label: damageType(k) })),
      )
      if (kind === null) return null
      return { ids: [picked], retype: kind }
    }
    return { ids: [picked] }
  }

  /** A spell slot level for a feature that converts slots (Font of Magic): null if none. */
  async pickSlot(sheet: Sheet | null | undefined, use: SheetUse, label: string): Promise<number | null> {
    if (!sheet) return null
    const slots = sheet.spellcasting.slots
    const res = sheet.resources
    let levels: { n: number; left: number }[]
    if (use.into === 'slot') {
      // Sorcery Points into a slot: a spent slot whose cost the points still cover.
      const points = sheet.features.find((f) => f.use === use)?.resource_id
      const pool = res.find((r) => r.id === points)
      const free = pool ? pool.max - pool.used : 0
      levels = Object.entries(use.costs ?? {})
        .filter(([lv, cost]) => cost <= free && (slots[lv]?.used ?? 0) > 0)
        .map(([lv]) => ({ n: Number(lv), left: (slots[lv]?.max ?? 0) - (slots[lv]?.used ?? 0) }))
    } else {
      levels = Object.entries(slots)
        .filter(([, sl]) => sl.max - sl.used > 0)
        .map(([lv, sl]) => ({ n: Number(lv), left: sl.max - sl.used }))
    }
    if (!levels.length) {
      this.toast(t('store.noSlotFor', { name: label }), 'error')
      return null
    }
    const v = await ui.choose(t('store.pickSlot', { name: label }), levels.map((l) => ({ value: String(l.n), label: t('store.slotLevel', l) })))
    return v ? Number(v) : null
  }

  /** What to pick for effects that ask (Hex: an ability): undefined when none asks, null if
   *  the player cancels. */
  async pickChoice(effects: EffectApply[] | undefined, label: string): Promise<string | null | undefined> {
    const choose = (effects ?? []).map((a) => a.effect.choose).find((c) => c)
    if (!choose) return undefined
    const all = choose.kind === 'ability' ? ['str', 'dex', 'con', 'int', 'wis', 'cha'] : choose.kind === 'skill' ? SKILLS : choose.kind === 'condition' ? [] : DAMAGE_TYPES
    const keys = choose.options.length ? choose.options : all
    const name = (k: string) =>
      choose.kind === 'ability' ? abilityName(k) : choose.kind === 'skill' ? skillName(k) : choose.kind === 'condition' ? statusLabel(k) : damageType(k)
    const options = keys.map((k) => ({ value: k, label: name(k) }))
    const ask = { ability: 'store.pickAbility', skill: 'store.pickSkill', damage_type: 'store.pickDamageType', condition: 'store.pickCondition' } as const
    return ui.choose(t(ask[choose.kind], { name: label }), options)
  }

  // --- Target mode ---------------------------------------------------------------

  startTargeting(t: Omit<Targeting, 'mode' | 'targets' | 'cover'> & { mode?: RollMode }): void {
    this.targetPick = null
    this.pickingSheetTarget = false
    // The sheet window would cover the map: close it while targets are picked.
    this.openCharacterId = null
    this.targeting = { ...t, mode: t.mode ?? 'normal', targets: [], cover: {} }
    this.emit('targeting')
  }

  /** Last targets of an actor that are still on the page. */
  lastTargetsOf(actorId: string): string[] {
    return (this.lastTargets.get(actorId) ?? []).filter((id) => this.objects.has(id))
  }

  clickTarget(id: string, additive: boolean): void {
    const t = this.targeting
    if (!t) return
    if (!t.multi && !additive) {
      t.targets = [id]
      this.confirmTargeting()
      return
    }
    t.targets = t.targets.includes(id) ? t.targets.filter((x) => x !== id) : [...t.targets, id]
    this.emit('targeting')
  }

  setTargetMode(mode: RollMode): void {
    if (!this.targeting) return
    this.targeting.mode = this.targeting.mode === mode ? 'normal' : mode
    this.emit('targeting')
  }

  cycleCover(id: string): void {
    const t = this.targeting
    if (!t) return
    const next = { 0: 2, 2: 5, 5: 0 } as const
    t.cover = { ...t.cover, [id]: next[t.cover[id] ?? 0] }
    this.emit('targeting')
  }

  confirmTargeting(): void {
    const tg = this.targeting
    if (!tg) return
    if (tg.zoneMove) {
      if (!tg.point) {
        this.toast(t('store.clickZonePoint'))
        return
      }
      this.targeting = null
      this.emit('targeting')
      this.send({ type: 'zone.move', token_id: tg.actorId, effect_id: tg.zoneMove.effectId, x: tg.point.x, y: tg.point.y })
      return
    }
    const targets = tg.targets.length || tg.selfDefault ? tg.targets : this.lastTargetsOf(tg.actorId)
    if (!targets.length && !tg.allowNone) {
      this.toast(t('store.clickTarget'))
      return
    }
    this.targeting = null
    this.emit('targeting')
    if (targets.length && !tg.area) this.lastTargets.set(tg.actorId, targets)
    this.act(tg.actorId, tg.action, targets, { mode: tg.mode, cover: tg.cover, point: tg.point, dir: tg.dir, amount: tg.amount, choice: tg.choice, metamagic: tg.metamagic, retype: tg.retype, readied: tg.readied })
  }

  /** Area placed (or moved): the tokens under it become the targets, to adjust by clicking. */
  placeArea(point: { x: number; y: number }, dir: number, covered: string[]): void {
    const t = this.targeting
    if (!t) return
    t.point = point
    t.dir = dir
    t.anchor = undefined
    t.targets = covered
    this.emit('targeting')
    // A zone moved goes there at once.
    if (t.zoneMove) this.confirmTargeting()
  }

  /** Entries acting now: the first one, or the whole side with side initiative. */
  get activeEntries(): TurnEntry[] {
    const g = this.game
    if (!g || (g.settings.round ?? 0) < 1 || !g.turn_order.length) return []
    const order = g.turn_order
    if (this.option('initiative_mode') !== 'sides' || !order[0].side) return [order[0]]
    const out: TurnEntry[] = []
    for (const e of order) {
      if (e.side !== order[0].side) break
      out.push(e)
    }
    return out
  }

  /** My tokens waiting for their initiative roll. */
  get pendingInitiative(): TurnEntry[] {
    const g = this.game
    if (!g) return []
    return g.turn_order.filter((e) => {
      const o = e.awaiting && e.object_id ? this.objects.get(e.object_id) : undefined
      return !!o && !this.isGm && this.controls(o)
    })
  }

  /** My character at 0 HP whose turn it is and who hasn't rolled the death save yet. */
  get pendingDeathSave(): { entry: TurnEntry; characterId: string } | null {
    for (const e of this.activeEntries) {
      const o = e.object_id ? this.objects.get(e.object_id) : undefined
      const c = o ? this.character(o.props.represents) : undefined
      if (!o || !c?.sheet || c.sheet.kind !== 'pc' || (!this.controls(o) && !(this.isGm && !c.player_id))) continue
      if (this.isGm && c.player_id) continue
      const dead = (o.props.statuses ?? []).includes('dead')
      if (c.sheet.hp.current === 0 && !dead && c.sheet.death_saves.successes < 3 && !e.used?.death_save) {
        return { entry: e, characterId: c.id }
      }
    }
    return null
  }

  acceptPrompt(p: CombatPrompt): void {
    this.prompts = this.prompts.filter((x) => x.id !== p.id)
    this.act(p.actor_id, { kind: 'attack', id: p.attack_id }, [p.target_id], { reaction: true })
  }

  dismissPrompt(p: CombatPrompt): void {
    this.prompts = this.prompts.filter((x) => x.id !== p.id)
  }

  /** Reactions dismissed with "Let it go" (`card:row:option`), this tab only. */
  dismissedReactions = $state<string[]>([])

  /** Reactions my tokens can take on the latest combat cards (Shield, Uncanny Dodge,
   *  Hellish Rebuke…): the options of other creatures than the card's actor that cost a
   *  reaction. During combat only this turn's cards. GMs get those of tokens no player
   *  controls. Derived from the cards, so they survive a reload. Reactions to the whole card
   *  (Counterspell) have no row (`index` -1). */
  get pendingReactions(): { msg: ChatMessage; row: CardRow | null; index: number; option: CardOption }[] {
    const g = this.game
    const round = g?.settings.round ?? 0
    const entry = g?.turn_order[0]?.id
    const out: { msg: ChatMessage; row: CardRow | null; index: number; option: CardOption }[] = []
    for (const msg of this.chat.slice(-12)) {
      const card = msg.roll?.card
      if (!card || card.undone_by || this.isCountered(card)) continue
      if (round > 0 && (card.turn?.round !== round || card.turn?.entry !== entry)) continue
      const all: [CardRow | null, number, CardOption][] = [
        ...(card.options ?? []).map((o): [null, number, CardOption] => [null, -1, o]),
        ...card.rows.flatMap((row, index) => (row.options ?? []).map((o): [CardRow, number, CardOption] => [row, index, o])),
      ]
      for (const [row, index, option] of all) {
        if (option.cost !== 'reaction' || !option.by || option.by === card.actor_id) continue
        if (this.dismissedReactions.includes(`${msg.id}:${index}:${option.id}`)) continue
        const o = this.objects.get(option.by)
        if (!o) continue
        const mine = this.isGm ? !(o.props.controlled_by ?? []).length : this.controls(o)
        if (mine) out.push({ msg, row, index, option })
      }
    }
    return out
  }

  /** Countered by a reaction (Counterspell) that wasn't undone since. */
  isCountered(card: CombatCard): boolean {
    const c = card.countered
    if (!c || card.undone_seqs.includes(c.seq)) return false
    // Legendary Resistance against it, unless that was undone.
    return !c.resisted || card.undone_seqs.includes(c.resisted)
  }

  useReaction(cardId: number, row: CardRow | null, index: number, option: CardOption, slot?: number): void {
    const target = row ? row.token_id : option.at
    if (!target) return
    this.send({ type: 'combat.option', card_id: cardId, target_id: target, feature_id: option.id, ...(row ? { row: index } : {}), ...(slot ? { slot } : {}) })
  }

  dismissReaction(cardId: number, index: number, optionId: string): void {
    this.dismissedReactions = [...this.dismissedReactions, `${cardId}:${index}:${optionId}`]
  }

  rollInitiativeFor(tokenId: string, mode: RollMode = 'normal'): void {
    this.send({ type: 'combat.initiative_roll', token_id: tokenId, mode })
  }

  /** My tokens with a saving throw waiting on a combat card: [card message, row]. */
  get pendingSaves(): { msg: ChatMessage; row: CardRow }[] {
    const out: { msg: ChatMessage; row: CardRow }[] = []
    for (const msg of this.chat) {
      const card = msg.roll?.card
      if (!card || card.undone_by || this.isCountered(card)) continue
      for (const row of card.rows) {
        if (row.outcome !== 'pending' || !row.token_id) continue
        const o = this.objects.get(row.token_id)
        if (o && (this.isGm || this.controls(o))) out.push({ msg, row })
      }
    }
    return out
  }

  rollPending(cardId: number, tokenId: string, mode: RollMode = 'normal'): void {
    this.send({ type: 'combat.roll', card_id: cardId, token_id: tokenId, mode })
  }

  rollRest(cardId: number): void {
    this.send({ type: 'combat.roll_rest', card_id: cardId })
  }

  cancelTargeting(): void {
    if (!this.targeting) return
    this.targeting = null
    this.emit('targeting')
  }

  undoCard(cardId: number): void {
    this.send({ type: 'combat.undo', card_id: cardId })
  }

  redoCard(cardId: number): void {
    this.send({ type: 'combat.redo', card_id: cardId })
  }

  addDamage(cardId: number, targetId: string, formula: string, damageType: string | null): void {
    this.send({ type: 'combat.add_damage', card_id: cardId, target_id: targetId, formula, damage_type: damageType })
  }

  /** GM: roll initiative for tokens (monsters of the same kind share a roll) and sort the tracker. */
  rollInitiative(tokenIds: string[], group = true): void {
    if (tokenIds.length) this.send({ type: 'combat.initiative', token_ids: tokenIds, group })
  }

  turnUse(entryId: string, what: TurnAction, used: boolean): void {
    this.send({ type: 'turn.use', id: entryId, what, used })
  }

  /** Cast a spell from a sheet; targets: the sheet target, else the selected tokens. */
  cast(characterId: string, spellId: string, slot: number | null, ritual = false, chosen?: string[], choice?: string, meta?: { ids: string[]; retype?: string }): void {
    const sheet = this.character(characterId)?.sheet
    const spell = sheet?.spells?.find((x) => x.id === spellId)
    if (spell && choice === undefined) {
      void this.pickChoice(spell.effects, spell.name).then((c) => {
        if (c !== null) this.cast(characterId, spellId, slot, ritual, chosen, c ?? '')
      })
      return
    }
    if (spell && meta === undefined) {
      void this.pickMetamagic(sheet, spell).then((m) => {
        if (m !== null) this.cast(characterId, spellId, slot, ritual, chosen, choice, m ?? { ids: [] })
      })
      return
    }
    const caster = this.tokenFor(characterId)
    const targets = chosen
      ? chosen
      : this.sheetTarget && this.objects.has(this.sheetTarget)
        ? [this.sheetTarget]
        : this.selection.filter((id) => id !== caster && this.objects.get(id)?.kind === 'token')
    this.send({ type: 'sheet.cast', character_id: characterId, spell_id: spellId, slot, ritual, token_id: caster, target_ids: targets, choice: choice || null, metamagic: meta?.ids ?? [], retype: meta?.retype ?? null })
  }

  applyEffect(tokenIds: string[], preset: string, sourceId: string | null, dc: number | null, concentrate = true): void {
    this.send({ type: 'effect.apply', token_ids: tokenIds, preset, source_id: sourceId, dc, concentrate })
  }

  removeEffect(tokenId: string, effectId: string): void {
    this.send({ type: 'effect.remove', token_id: tokenId, effect_id: effectId })
  }

  endConcentration(tokenId: string): void {
    this.send({ type: 'effect.end_concentration', token_id: tokenId })
  }

  searchEncounterMonsters(query: string, cr: string | null): void {
    this.send({ type: 'compendium.search', rid: 'encounter', kind: 'monster', query, cr, limit: 60 })
  }

  /** Place the encounter chosen for placing around a map point. */
  placeEncounterAt(x: number, y: number): void {
    const p = this.placingEncounter
    if (!p || !this.page) return
    this.send({ type: 'encounter.place', id: p.id, page_id: this.page.id, x, y, layer: p.layer })
    this.placingEncounter = null
  }

  searchCompendium(kind: CompendiumKind, query: string, cr: string | null, level: number | null): void {
    this.send({ type: 'compendium.search', kind, query, cr, level, limit: 80 })
  }

  openCompendium(kind: CompendiumKind, key: string): void {
    this.send({ type: 'compendium.get', kind, key })
  }

  /** The wizard catalog, fetched once per version (the browser caches it). */
  async loadCatalog(): Promise<void> {
    if (this.baseCatalog) return
    try {
      const res = await fetch(`/api/compendium/catalog?v=${encodeURIComponent(this.catalogV)}`)
      if (res.ok) this.baseCatalog = (await res.json()) as CompendiumCatalog
    } catch {
      this.toast(t('store.catalogFailed'), 'error')
    }
  }

  previewBuild(build: BuildInput, characterId: string | null, quick?: { cls: string; level: number }): void {
    if (!quick) this.previewSeq += 1
    this.send({
      type: 'char.build_preview',
      rid: quick ? 'quick' : String(this.previewSeq),
      character_id: characterId,
      build,
      quick_class: quick?.cls ?? null,
      quick_level: quick?.level ?? 1,
    })
  }

  build(build: BuildInput, opts: { characterId: string | null; name: string; avatar: string | null; place: boolean }): void {
    const at = this.viewCenter()
    this.send({
      type: 'char.build',
      id: opts.characterId ? null : crypto.randomUUID(),
      character_id: opts.characterId,
      name: opts.name,
      avatar: opts.avatar,
      build,
      place: opts.place && this.page && !opts.characterId ? { page_id: this.page.id, x: at.x, y: at.y } : null,
    })
  }

  saveHomebrew(kind: HomebrewEntry['kind'], name: string, data: Record<string, unknown> | null, opts: { key?: string; visible?: boolean } = {}): void {
    this.send({ type: 'homebrew.save', kind, name, data, key: opts.key ?? null, visible: opts.visible ?? false })
  }

  /** GM: open the rules editor on an entry (or on a kind's list). */
  editRules(kind: DefKind, key: string | null = null): void {
    this.rulesEditor = { kind, key }
  }

  /** One more level; the answer says what the hit die gave. */
  levelUp(characterId: string, classKey: string, hp: 'average' | 'roll', choices: Record<string, string[]>) {
    return this.request({ type: 'char.level_up', character_id: characterId, class_key: classKey, hp, choices }, 'char.leveled')
  }

  /** A Spell Scroll's spell: search the compendium, then pick one of the results. */
  async pickScrollSpell(): Promise<{ key: string; name: string } | null> {
    const query = await ui.ask(t('inv.scrollSearch'))
    if (query === null) return null
    const res = await this.request({ type: 'compendium.search', kind: 'spell', query, cr: null, level: null, limit: 40 }, 'compendium.results')
    if (!res.items.length) {
      this.toast(t('inv.none'), 'info')
      return null
    }
    const key = await ui.choose(t('inv.scrollChoose'), res.items.map((i) => ({
      value: i.key, label: i.level ? `${i.name} (${t('play.lv', { n: i.level })})` : i.name })))
    const hit = res.items.find((i) => i.key === key)
    return hit ? { key: hit.key, name: hit.name } : null
  }

  searchItems(query: string, category: string | null, rarity: string | null): void {
    this.send({ type: 'compendium.search', rid: 'items', kind: 'item', query, category, rarity, limit: 120 })
  }

  /** Ask once for the rules texts of these refs (they arrive in `ruleTexts`). */
  loadTexts(refs: string[]): void {
    const missing = refs.filter((r) => r && !this.textsAsked.has(r)).slice(0, 50)
    if (!missing.length) return
    for (const r of missing) this.textsAsked.add(r)
    this.send({ type: 'compendium.texts', refs: missing })
  }

  addItem(characterId: string, from: { ref?: string; base?: string; item?: SheetItem }, qty = 1): void {
    this.send({ type: 'item.add', character_id: characterId, ref: from.ref ?? null, base: from.base ?? null, item: from.item ?? null, qty })
  }

  /** Give an item to the character a token represents, or (GM) straight to a character. */
  giveItem(fromCharacterId: string, itemId: string, qty: number, to: { token: string } | { character: string }): void {
    this.send({
      type: 'item.give', from_character_id: fromCharacterId, item_id: itemId, qty,
      to_token_id: 'token' in to ? to.token : null, to_character_id: 'character' in to ? to.character : null,
    })
  }

  /** Target mode for an attack (melee reach, ranged range, area of a save action). */
  startAttack(actorId: string, a: SheetAttack, readied = false): void {
    if (a.kind === 'other' && !readied) {
      // Resolved by the GM from its text: no target to pick.
      this.act(actorId, { kind: 'attack', id: a.id }, [])
      return
    }
    this.startTargeting({
      actorId,
      action: { kind: 'attack', id: a.id },
      label: a.name,
      multi: a.kind === 'save' || a.kind === 'spell' || !!a.area,
      allowNone: a.kind === 'spell' || undefined,
      range: { reach: a.range_normal == null ? (a.reach ?? 5) : (a.reach ?? null), normal: a.range_normal ?? null, long: a.range_long ?? null },
      area: a.area ? { ...a.area, fromCaster: a.range_normal == null } : undefined,
      readied: readied || undefined,
    })
  }

  /** Target mode for a spell: its area follows the cursor, an emanation sits on the caster. */
  /** Charges left on the item a spell is cast from (null: not from an item, or no charges). */
  itemCharges(sheet: Sheet | null | undefined, sp: SheetSpell): number | null {
    const it = sp.item ? sheet?.inventory.find((i) => i.id === sp.item) : undefined
    return it?.charges ? it.charges.max - it.charges.used : null
  }

  startSpell(actorId: string, sp: SheetSpell, slot: number | null = null, choice?: string, meta?: { ids: string[]; retype?: string }, readied = false): void {
    const sheet = this.character(this.objects.get(actorId)?.props.represents)?.sheet
    if (sp.item && sp.item_upcast && slot === null) {
      // Eyes of Charming, Necklace of Fireballs: each extra charge one level higher.
      const base = sp.cast_level ?? sp.level
      const left = this.itemCharges(sheet, sp) ?? 0
      const cost = sp.item_charges ?? 1
      if (left < cost) return this.toast(t('store.noCharges', { name: sp.name }), 'error')
      // Wand of Fireballs: no more than `item_max` charges at a time.
      const spend = sp.item_max ? Math.min(left, sp.item_max) : left
      const levels = Array.from({ length: Math.min(9, base + spend - cost) - base + 1 }, (_, i) => base + i)
      if (levels.length > 1) {
        void ui.choose(t('store.pickSlot', { name: sp.name }), levels.map((n) => ({
          value: String(n), label: t('store.chargeLevel', { n, charges: cost + n - base }) }))).then((v) => {
          if (v) this.startSpell(actorId, sp, Number(v), choice, meta, readied)
        })
        return
      }
      slot = base
    }
    if (choice === undefined) {
      void this.pickChoice(sp.effects, sp.name).then((c) => {
        if (c !== null) this.startSpell(actorId, sp, slot, c ?? '', meta, readied)
      })
      return
    }
    if (meta === undefined) {
      void this.pickMetamagic(sheet, sp).then((m) => {
        if (m !== null) this.startSpell(actorId, sp, slot, choice, m ?? { ids: [] }, readied)
      })
      return
    }
    const feet = sp.range_ft ?? null
    const max = maxTargets(sp, slot ?? sp.cast_level ?? sp.level, sheet?.kind === 'pc' ? sheet.level : 0)
    this.startTargeting({
      actorId,
      action: { kind: 'spell', id: sp.id, slot },
      label: sp.name,
      // One target, attack or not (Guiding Bolt, Healing Word): a click resolves.
      multi: !!sp.area || max > 1 || (!sp.attack && !max),
      max: max || undefined,
      range: { reach: feet != null && feet <= 5 ? 5 : null, normal: feet && feet > 5 ? feet : null, long: null },
      allowNone: !sp.attack,
      area: sp.area ? { ...sp.area, fromCaster: feet == null || feet <= 5 } : undefined,
      choice: choice || undefined,
      metamagic: meta.ids.length ? meta.ids : undefined,
      retype: meta.retype,
      readied: readied || undefined,
    })
  }

  /** Use an item or a feature: on yourself at once, otherwise pick the creature (Enter = yourself). */
  startUse(actorId: string, kind: 'item' | 'feature', id: string, use: SheetUse, label: string, amount?: number, choice?: string): void {
    if (use.pool && amount === undefined) {
      // Lay on Hands: how many points first.
      void ui.ask(t('store.howMany', { name: label })).then((v) => {
        const n = Math.round(Number(v))
        if (v !== null && n > 0) this.startUse(actorId, kind, id, use, label, n, choice)
      })
      return
    }
    if (choice === undefined) {
      // Fiendish Resilience: a damage type first.
      void this.pickChoice(use.effects, label).then((c) => {
        if (c !== null) this.startUse(actorId, kind, id, use, label, amount, c ?? '')
      })
      return
    }
    if (use.kind === 'shape' && !choice) {
      // Wild Shape: the creature first, among those the Druid level allows.
      const forms = this.character(this.objects.get(actorId)?.props.represents)?.derived?.forms?.[id] ?? []
      if (!forms.length) {
        this.toast(t('store.noForms', { name: label }), 'error')
        return
      }
      const options = forms.map((f) => ({ value: f.key, label: t('store.formOption', { name: f.name, cr: f.cr }) }))
      void ui.choose(t('store.pickForm', { name: label }), options).then((key) => {
        if (key) this.startUse(actorId, kind, id, use, label, amount, key)
      })
      return
    }
    if (use.kind === 'convert' && amount === undefined) {
      // Font of Magic: the spell slot level first.
      const sheet = this.character(this.objects.get(actorId)?.props.represents)?.sheet
      void this.pickSlot(sheet, use, label).then((lv) => {
        if (lv !== null) this.startUse(actorId, kind, id, use, label, lv, choice)
      })
      return
    }
    const self = use.target === 'self' || ['standard', 'recover', 'grant', 'convert', 'shape', 'unshape'].includes(use.kind)
    if (self) return this.act(actorId, { kind, id }, [], { amount, choice: choice || undefined })
    const sheet = this.character(this.objects.get(actorId)?.props.represents)?.sheet
    const sp = use.kind === 'spell' ? sheet?.spells.find((s) => use.spell && [s.ref, s.id].includes(use.spell)) : undefined
    if (sp) {
      // Magic Initiate's free Bane, Favored Enemy: the spell's own targets and area.
      const max = maxTargets(sp, sp.cast_level ?? sp.level, sheet?.kind === 'pc' ? sheet.level : 0)
      const feet = sp.range_ft ?? null
      this.startTargeting({
        actorId,
        action: { kind, id },
        label: t('store.useOn', { name: label }),
        multi: !!sp.area || max > 1 || (!sp.attack && !max),
        max: max || undefined,
        range: { reach: feet != null && feet <= 5 ? 5 : null, normal: feet && feet > 5 ? feet : null, long: null },
        allowNone: !sp.attack,
        area: sp.area ? { ...sp.area, fromCaster: feet == null || feet <= 5 } : undefined,
        choice: choice || undefined,
      })
      return
    }
    this.startTargeting({
      actorId,
      action: { kind, id },
      label: t('store.useOn', { name: label }),
      multi: use.kind === 'save' || (use.kind === 'attacks' && Number(use.formula) > 1),
      range: use.kind === 'spell'
        ? { reach: null, normal: null, long: null }
        : use.range_ft && use.range_ft > 5
          ? { reach: null, normal: use.range_ft, long: null }
          : { reach: 5, normal: null, long: null },
      allowNone: true,
      selfDefault: true,
      amount,
      choice: choice || undefined,
    })
  }

  /** GM: a compendium monster on the map (journal NPC + numbered token). */
  placeMonster(key: string, x: number, y: number): void {
    if (!this.page) return
    this.send({ type: 'compendium.place', key, page_id: this.page.id, x, y, layer: this.layer === 'gm' ? 'gm' : 'objects' })
  }

  /** GM: reveal or hide an area of the fog on the current page. */
  fogArea(mode: 'reveal' | 'hide', shape: 'rect' | 'poly', points: number[]): void {
    if (this.page) this.send({ type: 'fog.op', page_id: this.page.id, mode, shape, points: points.map((v) => Math.round(v)) })
  }

  setFog(enabled: boolean): void {
    if (this.page) this.send({ type: 'fog.set', page_id: this.page.id, enabled })
  }

  resetFog(mode: 'reveal' | 'hide'): void {
    if (this.page) this.send({ type: 'fog.reset', page_id: this.page.id, mode })
  }

  /** GM: ask tokens for a check or a save (one card; players roll from the prompt tray). */
  requestCheck(tokenIds: string[], roll: CheckRoll, key: string, dc: number | null, mode: CheckMode, passive = false): void {
    this.send({ type: 'check.request', token_ids: tokenIds, roll, key, dc, mode, passive })
  }

  sheetRest(characterId: string, kind: 'short' | 'long' | 'hit_die', hitDice = 0): void {
    this.send({ type: 'sheet.rest', character_id: characterId, kind, hit_dice: hitDice })
  }

  /** A short rest, first asking how many Hit Point Dice to spend (if any would help). */
  async shortRest(characterId: string): Promise<void> {
    const sheet = this.character(characterId)?.sheet
    const left = sheet && sheet.kind === 'pc' ? sheet.level - sheet.hit_dice.spent : 0
    let dice = 0
    if (sheet && left > 0 && sheet.hp.current < sheet.hp.max) {
      const options = Array.from({ length: left + 1 }, (_, n) => ({
        value: String(n), label: t('store.hitDice', { n, die: sheet.hit_dice.die }) }))
      const v = await ui.choose(t('store.shortRestDice', { name: this.character(characterId)?.name ?? '' }), options)
      if (v === null) return
      dice = Number(v)
    }
    this.sheetRest(characterId, 'short', dice)
  }

  // --- Macros -----------------------------------------------------------------

  createMacro(fields: Omit<Macro, 'id'>): string {
    const id = crypto.randomUUID()
    this.send({ type: 'macro.create', id, ...fields })
    return id
  }

  updateMacro(id: string, patch: Partial<Omit<Macro, 'id'>>): void {
    this.send({ type: 'macro.update', id, ...patch })
  }

  deleteMacro(id: string): void {
    this.send({ type: 'macro.delete', id })
  }

  // --- Journal ----------------------------------------------------------------

  createCharacter(fields: CharacterPatch = {}): string {
    const id = crypto.randomUUID()
    this.send({ type: 'char.create', id, character: { name: t('wiz.new'), ...fields } })
    return id
  }

  /** GM: show a picture or a handout to the players (`to`: player ids; null = all). */
  showToPlayers(what: { image?: string; handoutId?: string; title?: string }, to: string[] | null = null): void {
    this.send({ type: 'show.set', image: what.image ?? null, handout_id: what.handoutId ?? null, title: what.title ?? '', to })
  }

  createHandout(fields: HandoutPatch = {}): string {
    const id = crypto.randomUUID()
    this.send({ type: 'handout.create', id, handout: { name: t('store.newHandout'), ...fields } })
    return id
  }

  updateHandout(id: string, patch: HandoutPatch): void {
    this.send({ type: 'handout.update', id, patch })
  }

  deleteHandout(id: string): void {
    this.send({ type: 'handout.delete', id })
  }

  updateCharacter(id: string, patch: CharacterPatch): void {
    this.send({ type: 'char.update', id, patch })
  }

  deleteCharacter(id: string): void {
    this.send({ type: 'char.delete', id })
  }

  createFolder(name: string, parentId: string | null = null): void {
    this.send({ type: 'folder.create', id: crypto.randomUUID(), name, parent_id: parentId })
  }

  updateFolder(id: string, patch: { name?: string; parent_id?: string | null }): void {
    this.send({ type: 'folder.update', id, ...patch })
  }

  deleteFolder(id: string): void {
    this.send({ type: 'folder.delete', id })
  }

  ping(x: number, y: number, pull: boolean): void {
    if (this.page) this.send({ type: 'ping', page_id: this.page.id, x, y, pull })
  }

  undo(): void {
    this.send({ type: 'undo' })
  }

  redo(): void {
    this.send({ type: 'redo' })
  }

  /** GM: load the history; it then stays up to date. */
  requestHistory(): void {
    this.send({ type: 'history.get' })
  }

  /** GM: undo one change from the history, whoever made it. */
  revert(seq: number): void {
    this.send({ type: 'event.revert', seq })
  }

  viewPage(pageId: string): void {
    this.send({ type: 'page.view', page_id: pageId })
  }

  // --- Turn order -------------------------------------------------------------

  addToTurnOrder(objectIds: string[]): void {
    const existing = new Set(this.game?.turn_order.map((e) => e.object_id))
    for (const id of objectIds) {
      const obj = this.objects.get(id)
      if (!obj || obj.kind !== 'token' || existing.has(id)) continue
      const entry: TurnEntry = {
        id: crypto.randomUUID(),
        object_id: id,
        name: obj.props.name ?? '',
        value: '0',
      }
      this.send({ type: 'turn.add', entry })
    }
  }

  playerName(id: string): string {
    return this.players.find((p) => p.id === id)?.name ?? '?'
  }

  get identityValue(): Identity | null {
    return this.identity
  }
}

function upsertById<T extends { id: string }>(list: T[], item: T): void {
  const i = list.findIndex((x) => x.id === item.id)
  if (i >= 0) list[i] = item
  else list.push(item)
}

function sortPages(pages: Page[]): Page[] {
  return [...pages].sort((a, b) => a.sort_order - b.sort_order)
}

export const store = new GameStore()

/** The wizard catalog with the game's own subclasses (after their class's SRD ones),
 * species, backgrounds and feats, from the homebrew list. */
function withHomebrew(base: CompendiumCatalog | null, homebrew: HomebrewEntry[]): CompendiumCatalog | null {
  if (!base) return base
  const own = (kind: HomebrewEntry['kind']) =>
    homebrew.filter((h) => h.kind === kind && h.entry).map((h) => ({ ...h.entry, homebrew: true }))
  const subclasses = own('subclass')
  if (!homebrew.some((h) => h.entry)) return base
  return {
    ...base,
    classes: base.classes.map((c) => ({
      ...c,
      subclasses: [...c.subclasses, ...(subclasses.filter((s) => s.class === c.key) as unknown as CompendiumCatalog['classes'][number]['subclasses'])],
    })),
    species: [...base.species, ...(own('species') as unknown as CompendiumCatalog['species'])],
    backgrounds: [...base.backgrounds, ...(own('background') as unknown as CompendiumCatalog['backgrounds'])],
    feats: [...base.feats, ...(own('feat') as unknown as CompendiumCatalog['feats'])],
  }
}
