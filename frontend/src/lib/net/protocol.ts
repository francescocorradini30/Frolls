// Mirrors backend/app/game/protocol.py and serialize.py. Keep in sync.

export type Layer = 'map' | 'objects' | 'gm'
export type ObjectKind = 'token' | 'image' | 'path' | 'text' | 'template' | 'pin'
export type GridType = 'square' | 'hex_v' | 'hex_h' | 'none'
export type DiagonalRule = '5e' | 'pf' | 'euclid' | 'manhattan'
export type Measurement = 'metric' | 'imperial'

/** Personal preferences, only ever sent to the player itself. */
export interface PlayerSettings {
  wheel?: 'zoom' | 'pan'
  chat_timestamps?: boolean
  /** Select my token (and bring it into view) when my turn starts. */
  turn_autoselect?: boolean
  /** A soft chime when my turn starts. */
  turn_chime?: boolean
  /** Interface language; the server also writes its errors and notices in it. */
  locale?: 'en' | 'it'
  /** GM checklist flags, sent whole. */
  onboarding?: Partial<Record<'page_seen' | 'rules_seen' | 'combat_started' | 'hidden', boolean>>
}

export interface Player {
  id: string
  name: string
  color: string
  is_gm: boolean
  online: boolean
  settings?: PlayerSettings
}

export interface Page {
  id: string
  name: string
  sort_order: number
  archived: boolean
  width: number
  height: number
  grid_size: number
  grid_type: GridType
  grid_color: string
  grid_opacity: number
  snap: boolean
  scale_number: number
  scale_unit: string
  diagonal_rule: DiagonalRule
  background_color: string
  /** Manual fog of war: areas revealed or hidden, in order (the last one wins). */
  fog?: { enabled: boolean; ops: FogArea[] } | null
}

export interface FogArea {
  mode: 'reveal' | 'hide'
  shape: 'rect' | 'poly'
  /** Rectangle: two corners; polygon: its points. Page pixels, flattened. */
  points: number[]
}

export interface Bar {
  value: number | null
  max: number | null
  /** Monsters with hit points shown as a state only: "Bloodied"… (value/max are quarters). */
  state?: string
}

export type NpcHp = 'hidden' | 'status' | 'full'

/** Token stamp settings, see frontend/src/lib/util/stamp.ts (StoredStamp). */
export interface TokenStampProps {
  source: string
  border: 'none' | 'thin' | 'solid' | 'double' | 'bevel'
  borderColor: string
  background: string | null
  x: number
  y: number
  zoom: number
  rotation: number
}

export interface TokenProps {
  name?: string
  image?: string
  color?: string
  show_name?: boolean
  bar1?: Bar
  bar2?: Bar
  statuses?: string[]
  stamp?: TokenStampProps
  controlled_by?: string[]
  gm_notes?: string
  /** Journal character this token stands for (GM only). */
  represents?: string
}

export interface PathProps {
  shape: 'free' | 'rect' | 'ellipse' | 'polygon' | 'line'
  // Points relative to the object centre, flattened [x0, y0, x1, y1, ...]
  points?: number[]
  stroke: string
  stroke_width: number
  fill?: string | null
}

export interface TextProps {
  text: string
  color: string
  font_size: number
}

export interface TemplateProps {
  shape: 'circle' | 'cone' | 'line' | 'square'
  // Length/radius in page pixels; angle in degrees for cones.
  size: number
  angle?: number
  color: string
}

export interface MapObject {
  id: string
  page_id: string
  kind: ObjectKind
  layer: Layer
  x: number
  y: number
  width: number
  height: number
  rotation: number
  z: number
  owner_id: string | null
  props: Record<string, any>
}

export type TurnAction = 'action' | 'bonus_action' | 'reaction'

export interface TurnEntry {
  id: string
  object_id: string | null
  name: string
  value: string
  /** This turn: what was already used (and `<x>_extra` counts, `death_save`), and feet moved. */
  used?: (Partial<Record<TurnAction, boolean>> & Record<string, boolean | number>) | null
  moved?: number | null
  /** Attacks made this turn (Extra Attack). */
  attacks?: number | null
  /** Combat flow: side (side initiative), waiting for its initiative roll, surprised. */
  side?: 'party' | 'neutral' | 'hostile' | null
  awaiting?: boolean | null
  surprised?: boolean | null
  /** The Ready action: what is held until its trigger or the start of the next turn. */
  ready?: { kind: 'attack' | 'spell'; id: string; slot: number | null; name: string; trigger: string } | null
}

/** A game option the GM can change (catalog: backend/app/game/options.py). */
export interface GameOption {
  key: string
  section: string
  label: string
  help: string
  default: OptionValue
  kind: 'bool' | 'choice' | 'int'
  choices: [string, string][]
  min: number
  max: number
}
export type OptionValue = boolean | number | string

export interface GameState {
  name: string
  player_page_id: string | null
  player_page_overrides: Record<string, string>
  turn_order: TurnEntry[]
  settings: { round?: number; measurement?: Measurement; npc_hp?: NpcHp; [k: string]: unknown }
}

export interface Die {
  value: number
  kept: boolean
  exploded: boolean
  rerolled: boolean
  success: boolean
  failure: boolean
}

export interface RollTerm {
  notation: string
  /** 'T': items drawn from a rollable table (`table`, `items`), no dice. */
  sides: number | 'F' | 'T'
  total: number
  success_mode: boolean
  dice: Die[]
  table?: string
  items?: { name: string; image: string | null }[]
}

export interface Roll {
  expression: string
  total: number
  breakdown: string
  terms: RollTerm[]
  /** Names drawn from a table, shown instead of the total when they aren't numbers. */
  text?: string | null
}

export type ChatKind = 'text' | 'roll' | 'emote' | 'ooc' | 'whisper' | 'system' | 'desc' | 'turn'

/** One damage roll on a combat card row. */
export interface CardDamage {
  /** Index of the roll in the message's `inline` list. */
  roll?: number | null
  formula: string
  type: string
  total: number
  /** Added afterwards with "+ Damage" (Sneak Attack, Smite...). */
  extra?: boolean
  seq?: number
}

/** What happened to one target of a combat action. */
/** A prepared encounter (GM only, in the game settings). */
export interface Encounter {
  id: string
  name: string
  monsters: { key: string; count: number; name: string; cr: string | null }[]
}

export type Coin = 'cp' | 'sp' | 'ep' | 'gp' | 'pp'
export type CheckRoll = 'skill' | 'check' | 'save'
/** public: everyone sees the totals; gm: players see only their own; blind: only the GM sees the card. */
export type CheckMode = 'public' | 'gm' | 'blind'

export interface CardRow {
  token_id: string | null
  name: string
  monster: boolean
  outcome: 'hit' | 'critical hit' | 'miss' | 'critical miss' | 'rolled' | string
  d20?: number | null
  total?: number
  natural?: number | null
  ac?: number | null
  damage?: CardDamage[]
  taken?: number
  hp?: { current: number; max: number; temp: number }
  state?: string
  notes?: string[]
  added?: string[]
  conc?: 'kept' | 'lost'
  distance?: number
  /** Saving throw rows. */
  save?: AbilityKey
  dc?: number
  effect?: string
  /** Waiting to be applied (apply mode "confirm" / "manual"): the damage proposed. */
  proposed?: number
  pending_apply?: unknown
  /** Legendary Resistance uses left (GM only, on a failed save). */
  lr?: number
  /** Features usable on the row: on a failed save (Indomitable), on a hit by the target
   *  (`by`, Uncanny Dodge) or by the attacker (Stunning Strike). */
  // `slots`: a spell cast on the hit, with these slot levels (Divine Smite).
  // `on`: a reaction when hit ("hit_by": Shield) or damaged ("damaged": Hellish Rebuke, used at `at`).
  options?: CardOption[]
  /** Attack rows: the attack's tags (melee, finesse, unarmed…). */
  tags?: string[]
  /** Multiattack: which attack this row is. */
  attack?: string
  /** Healing rows. */
  healed?: number
  heal_kind?: 'healing' | 'temp'
  /** Check rows: the players who control the token. */
  players?: string[]
}

/** Structured chat card of a combat action (backend/app/game/cards.py). */
export interface CombatCard {
  v: number
  kind: string
  author_id: string
  actor_id: string
  actor_name: string
  actor_monster: boolean
  action: string
  hidden: boolean
  seqs: number[]
  undone_seqs: number[]
  undone_by?: string | null
  turn: { round: number; entry: string } | null
  rows: CardRow[]
  reasons?: string[]
  warnings?: string[]
  /** What the GM resolves by hand (spell audit: partial and manual spells). */
  by_hand?: string
  notes?: string[]
  text?: string
  /** The notes written on a homebrew attack: shown under the damage. */
  note?: string
  duration?: string
  /** Save actions: what every target rolls against, and the damage rolled once. */
  save?: { ability: AbilityKey; dc: number; half: boolean; effects?: Effect[]; name: string; damage?: CardDamage[] }
  /** Roll requested by the GM (kind "check"). */
  check?: { roll: CheckRoll; key: string; dc: number | null; mode: CheckMode }
  /** Group result once every row is rolled (with a DC). */
  group?: { passed: number; total: number; success: boolean } | null
  /** Reactions to the whole card: Counterspell ("cast_near", by `by` at the caster `at`). */
  options?: CardOption[]
  /** Countered by a reaction; inactive once its `seq` is undone. */
  countered?: { by: string; seq: number; resisted?: number } | null
}

export interface CardOption {
  id: string
  name: string
  by?: string
  cost?: string
  slots?: number[]
  on?: 'hit_by' | 'damaged' | 'cast_near' | 'hit_near' | 'attacked_near' | 'ally_hit' | 'disengage' | 'follow_up'
  /** A critical hit from the dice: more AC (Shield, Parry) doesn't stop it. */
  no_stop?: boolean
  /** A Shield-like spell that stops the damage of the spell that hit. */
  ward?: boolean
  at?: string
}

export interface ChatMessage {
  id: number
  created_at: string
  player_id: string | null
  speaker: string
  color: string
  kind: ChatKind
  content: string
  roll: { main: Roll | null; inline: (Roll | null)[]; template?: RollTemplate | null; card?: CombatCard } | null
  recipients: string[] | null
  gm_only: boolean
}

export type ObjectPatch = { id: string } & Partial<Omit<MapObject, 'id' | 'owner_id' | 'kind'>>

export type PreviewItem = { id: string; x: number; y: number; rotation?: number }

/** A live measurement (ruler or token drag), in page pixels. */
export interface Segment {
  x1: number
  y1: number
  x2: number
  y2: number
  /** Waypoints between the two ends: flat [x, y, ...]. */
  via?: number[]
}

/** Macro of a character: `%{Name|ability}` runs it; token actions are buttons on the map. */
export interface Ability {
  name: string
  action: string
  token_action: boolean
}

/** My own macro, run with a click or with `#Name` in chat. */
export interface Macro {
  id: string
  name: string
  action: string
  in_bar: boolean
}

/** A rollable table: `1t[name]` in chat draws an item by weight. */
export interface RollableTable {
  id: string
  name: string
  items: TableItem[]
  /** Hidden tables are listed and rollable only by the GM. */
  show_players: boolean
}

export interface TableItem {
  id: string
  name: string
  weight: number
  image: string | null
}

export interface Card {
  id: string
  name: string
  image: string | null
}

export interface DeckSettings {
  show_players: boolean
  players_draw: boolean
}

/** What I know of a deck: everything for the GM; for a player, counts and my own hand. */
export interface Deck {
  id: string
  name: string
  back: string | null
  settings: DeckSettings
  size: number
  pile_count: number
  discard_count: number
  table_count: number
  /** player id -> number of cards in hand */
  hand_counts: Record<string, number>
  hand: Card[]
  /** GM only */
  cards?: Card[]
  hands?: Record<string, string[]>
  discard?: string[]
}

export type DeckActionKind = 'shuffle' | 'recall' | 'draw' | 'play' | 'discard' | 'take'

/** An image in my art library. */
export interface Asset {
  id: string
  name: string
  url: string
  thumb: string | null
  width: number
  height: number
  folder: string
  tags: string[]
}

/** A roll query the server asks before sending a message. */
export interface Query {
  prompt: string
  default: string
  /** [label, value]; two or more = a drop-down. */
  options: [string, string][]
}

export interface RollTemplate {
  name: string
  title: string
  fields: [string, string][]
}

// --- 5e sheet (mirror of backend/app/rules5e/sheet.py) -----------------------------

export type AbilityKey = 'str' | 'dex' | 'con' | 'int' | 'wis' | 'cha'
export type RollMode = 'normal' | 'advantage' | 'disadvantage'

export interface SheetAttack {
  id: string
  name: string
  /** The magic ammunition it shoots (inventory item id): one spent per attack. */
  ammo?: string
  /** The inventory item it comes from (a weapon), set by the server. */
  source?: string | null
  /** spell: a creature's action that casts a spell without a slot; other: the GM resolves its text. */
  kind: 'attack' | 'save' | 'spell' | 'other'
  /** kind "spell": compendium spell key and the level it is cast at. */
  spell?: string
  spell_level?: number | null
  ability: AbilityKey | 'spell' | 'none'
  proficient: boolean
  bonus: number
  to_hit: number | null
  damage: string
  damage_type: string
  add_modifier: boolean
  save: AbilityKey | null
  dc: number | null
  half_on_save: boolean
  range: string
  notes: string
  /** Feet. Melee: reach; ranged: normal / long range. */
  reach?: number | null
  range_normal?: number | null
  range_long?: number | null
  extra_damage?: DamagePart[]
  cost?: ActionCost
  legendary_cost?: number
  /** Can't be taken again until the start of the creature's next turn. */
  once?: boolean
  /** Recharge 5-6 = 5. */
  recharge?: number | null
  uses?: { max: number; reset: 'day' | 'short' | 'long' } | null
  area?: Area | null
  /** The weapon's mastery property, only when the wielder has mastered that kind of weapon. */
  mastery?: string | null
  /** Weapon properties, "unarmed", "monk" (Martial Arts applies), the mastery ("sap"…), "light_extra". */
  tags?: string[]
  /** Without add_modifier, a negative modifier still counts (Light extra attack, Cleave). */
  add_negative?: boolean
}

/** Changes kept on an attack from the inventory (rules5e/sheet.py AttackTweak). */
export type AttackTweak = Partial<Pick<SheetAttack, 'name' | 'bonus' | 'damage' | 'damage_type' | 'extra_damage' | 'notes'>>

/** "free": nothing (Nick: the Light extra attack as part of the Attack action). */
export type ActionCost = 'action' | 'bonus' | 'reaction' | 'legendary' | 'free'
export interface DamagePart {
  formula: string
  type: string
  /** Only against creatures of these types (Divine Smite: Fiends and Undead). */
  vs?: string[]
}
export interface Area {
  shape: 'sphere' | 'cylinder' | 'emanation' | 'cone' | 'cube' | 'line'
  /** Radius (sphere, cylinder, emanation), side (cube) or length (cone, line). */
  size_ft: number
  /** Lines only; null = 5 feet. */
  width_ft?: number | null
}

/** Mirror of ZoneDef in backend/app/rules5e/zones.py: a spell that stays on the map. */
export interface ZoneDef {
  when: ('cast' | 'enter' | 'turn_start' | 'turn_end' | 'move')[]
  /** The area moves with the caster (emanations). */
  follows: boolean
  /** 'chosen': everyone but the creatures the caster designates (Spirit Guardians). */
  affects: 'all' | 'others' | 'enemies' | 'chosen'
  once_per_turn: boolean
  /** Its effects end when a creature leaves the area (Web). */
  leave_ends: boolean
  /** With 'move': damage for every this many feet moved in it (Spike Growth). */
  every_ft?: number
  /** What the creatures it affects have while inside (Spirit Guardians: Speed halved). */
  inside?: Modifier[]
  /** The caster can move it this far on its turns, for this (Moonbeam: 60, action). */
  move_ft?: number
  move_cost?: 'action' | 'bonus' | 'free'
  /** Moved into a creature, it stops there (Flaming Sphere). */
  rams?: boolean
  /** Moves this far from the caster at the start of the caster's turns (Cloudkill). */
  drift_ft?: number
}

/** Mirror of Zone: a zone cast, on an effect of its caster; drawn from the caster's token. */
export interface Zone extends ZoneDef, Area {
  name: string
  page_id: string
  /** Where it was placed (ignored when it follows the caster). */
  x: number
  y: number
  dir: number
  color: string
  /** With affects 'chosen': the tokens the caster designated, unaffected. */
  spared?: string[]
}

export interface SheetSpell {
  id: string
  name: string
  level: number
  school?: string
  prepared: boolean
  concentration: boolean
  ritual: boolean
  attack: boolean
  save: AbilityKey | null
  half_on_save: boolean
  damage: string
  damage_type: string
  upcast: string
  duration: string
  description: string
  /** Effects on its targets (on a hit or a failed save) or on the caster. */
  effects: EffectApply[]
  /** Sent alone to pick a preset: the server turns it into `effects`. */
  effect?: string | null
  /** How many creatures it targets (0 = any), and more per slot level above. */
  targets?: number
  upcast_targets?: number
  cantrip_scaling?: 'dice' | 'targets' | 'none'
  heal?: '' | 'healing' | 'temp' | 'stable' | 'revive'
  /** Ends spells (Dispel Magic) or curses (Remove Curse) on its targets. */
  dispels?: '' | 'spells' | 'curses'
  /** The caster regains this percentage of the damage dealt (Vampiric Touch). */
  drain?: number
  add_modifier?: boolean
  casting_time?: 'action' | 'bonus' | 'reaction' | 'long'
  /** Feet; 0 = self, 5 = touch. */
  range_ft?: number | null
  area?: Area | null
  extra_damage?: DamagePart[]
  /** "hit": cast right after a hit, from the combat card (smites); the others are reactions
   *  offered on cards ("cast_near": Counterspell). */
  on?: '' | 'hit' | 'hit_by' | 'damaged' | 'cast_near'
  /** It stays on the map in its area (Spirit Guardians, Moonbeam). */
  zone?: ZoneDef | null
  /** The caster picks the damage type among these (Sorcerous Burst). */
  damage_choice?: string[]
  /** How much Frolls resolves (spell audit); "" = not audited. */
  automation?: '' | 'full' | 'partial' | 'manual' | 'narrative'
  /** What the GM resolves by hand. */
  by_hand?: string
  ref?: string
  always_prepared?: boolean
  /** Where it comes from (class, lineage, feat key); "" = added by hand. */
  source?: string
  auto?: boolean
  /** A monster's spell: no slot, at will (0) or this many times a day (per token); null = slots. */
  per_day?: number | null
  /** The level it is cast at ("level 4 version"). */
  cast_level?: number | null
  /** What casting it costs the creature, if not its casting time. */
  cost?: 'action' | 'bonus' | 'reaction' | null
  /** Cast from an item (its id): its charges per casting, one more per level with upcast. */
  item?: string
  item_charges?: number
  item_upcast?: boolean
  /** Most charges one casting may spend (Wand of Fireballs: 3); 0 = no limit. */
  item_max?: number
  /** Read from a Spell Scroll (a check first if the reader can't cast its level yet). */
  item_scroll?: boolean
}

/** Mirror of Modifier in backend/app/rules5e/modifiers.py: one building block of a mechanic. */
export interface Modifier {
  kind:
    | 'roll_bonus'
    | 'roll_dice'
    | 'advantage'
    | 'disadvantage'
    | 'auto_fail'
    | 'ac_bonus'
    | 'ac_min'
    | 'ac_base'
    | 'resist'
    | 'immune'
    | 'vulnerable'
    | 'condition'
    | 'condition_immunity'
    | 'damage_bonus'
    | 'damage_dice'
    | 'crit_range'
    | 'auto_crit'
    | 'speed_set'
    | 'speed_bonus'
    | 'speed_mult'
    | 'cant'
    | 'evasion'
    | 'heal_bonus'
    | 'heal_max'
    | 'heal_self'
    | 'potent'
    | 'damage_twice'
    | 'zone_immunity'
    | 'any_scroll'
    | 'dc_bonus'
    | 'boost'
    | 'ward'
  /** Empty lists match any roll; every attack tag must match. */
  filter: {
    rolls: ('attack' | 'check' | 'save' | 'initiative' | 'damage' | 'heal')[]
    abilities: AbilityKey[]
    skills: string[]
    attacks: ('melee' | 'ranged' | 'weapon' | 'spell')[]
    /** The other creature is within 5 feet (near) or farther (far). */
    range?: '' | 'near' | 'far'
    /** The other creature is (or isn't) whoever gave this modifier. */
    other?: '' | 'source' | 'not_source'
    /** Only rolls of these spells (references), spell levels or schools. */
    spells?: string[]
    spell_levels?: number[]
    schools?: string[]
    /** Only saves to keep concentrating (Eldritch Mind). */
    concentration?: boolean
    /** Only spells or attacks dealing one of these damage types (Elemental Affinity). */
    damage_types?: string[]
    /** The other creature is of one of these types (Protection from Evil and Good). */
    creature_types?: string[]
  }
  value: number
  dice: string
  /** Damage types or conditions. */
  types: string[]
  /** Applies to rolls made against the bearer. */
  against: boolean
  /** Healing: + this much per slot level. */
  per_slot?: number
  /** Filled by the creator's choice (EffectDef.choose). */
  chosen?: boolean
}

/** Mirror of ConditionDef in backend/app/rules5e/conditions.py (sent in the welcome). */
export interface ConditionDef {
  key: string
  name: string
  /** Conditions it includes (Unconscious: Incapacitated and Prone). */
  implies: string[]
  modifiers: Modifier[]
  /** Blocks whose value is multiplied by the level (Exhaustion). */
  per_level: Modifier[]
}

/** Mirror of Trigger in backend/app/rules5e/modifiers.py. */
export interface Trigger {
  on: 'turn_start' | 'turn_end' | 'kill' | 'initiative'
  save: { ability: AbilityKey; dc: number | null } | null
  damage: string
  damage_type: string
  half: boolean
  heal: string
  temp?: string
  end_on_save: boolean
  end: boolean
  /** Fires only if the bearer did none of these since its last turn (Rage). */
  unless_did?: ('attack' | 'save')[]
  /** "initiative": a resource given back up to `up_to` uses left (Superior Inspiration). */
  regain?: string
  up_to?: number
}

/** Mirror of EffectDef in backend/app/rules5e/effects.py: what an effect will be once applied. */
export interface EffectDef {
  preset: string
  name: string
  duration: string
  rounds: number | null
  when: 'start' | 'end'
  concentration: boolean
  modifiers: Modifier[]
  triggers: Trigger[]
  vars: Record<string, LevelTable>
  /** The creator picks an ability (Hex) or a damage type (Fiendish Resilience). */
  choose?: { kind: 'ability' | 'damage_type' | 'skill' | 'condition'; options: string[] } | null
}

/** Mirror of LevelTable in backend/app/rules5e/effects.py. */
export interface LevelTable {
  of: string
  steps: Record<string, number>
  min?: number | null
  gate?: Record<string, number>
}

/** Mirror of Apply in backend/app/rules5e/sheet.py. */
export interface EffectApply {
  to: 'targets' | 'self'
  effect: EffectDef
}

/** Mirror of Effect in backend/app/rules5e/effects.py; lives in a token's `props.effects`. */
/** An aura drawn around a token (sent by the server, never saved): harm = a monster's aura
 * (Fire Aura), help = one that works on allies (Aura of Protection). */
export interface Aura {
  id: string
  token_id: string
  name: string
  size_ft: number
  kind: 'harm' | 'help'
}

export interface Effect {
  id: string
  name: string
  /** Token that created it (the grappler, the caster). */
  source?: string | null
  concentration_of: string | null
  ending: { when: 'start' | 'end'; of: string; rounds: number } | null
  duration: string
  modifiers: Modifier[]
  triggers: Trigger[]
  /** A spell that stays on the map, as long as this effect on its caster. */
  zone?: Zone | null
  /** Given by that zone (its effect id): ends when the bearer leaves the area. */
  zone_of?: string | null
  /** A grapple the bearer escapes with an action: Athletics or Acrobatics against this DC. */
  escape_dc?: number | null
  /** The only skill that escapes it (Web: Athletics); '' = the better of the two. */
  escape_with?: '' | 'athletics' | 'acrobatics'
  /** Works only while the bearer is Bloodied. */
  bloodied?: boolean
  /** Immune to a creature's aura (Stench), key "token id:effect id". */
  zone_immune?: string | null
}

export interface SheetResource {
  id: string
  name: string
  max: number
  used: number
  reset: 'short' | 'long' | 'none'
  /** Key of the class rule it comes from ("sorcery_points"); "" for hand-made ones. */
  source?: string
}

export interface Sheet {
  kind: 'pc' | 'npc'
  level: number
  classes: string
  species: string
  background: string
  cr: string
  creature_type: string
  size: 'tiny' | 'small' | 'medium' | 'large' | 'huge' | 'gargantuan'
  abilities: Record<AbilityKey, number>
  save_proficiencies: AbilityKey[]
  /** Skill -> 1 proficient, 2 expertise. */
  skills: Record<string, 1 | 2>
  /** Half the proficiency bonus on skill checks without proficiency (Jack of All Trades). */
  half_proficiency?: boolean
  ac: number
  /** Feet. */
  speed: number
  initiative_bonus: number
  hp: { current: number; max: number; temp: number }
  hit_dice: { die: 6 | 8 | 10 | 12; spent: number }
  death_saves: { successes: number; failures: number }
  exhaustion: number
  attacks: SheetAttack[]
  extra_attack?: number
  crit_range?: number
  /** Kinds of weapons (base keys) whose mastery property the character uses. */
  masteries?: string[]
  multiattack?: { attack_id: string; count: number }[]
  multiattack_note?: string
  legendary_uses?: number
  legendary_resistance?: number
  /** In its lair ("3/Day, or 4/Day in Lair"); 0 = the same. */
  legendary_resistance_lair?: number
  spellcasting: {
    ability: AbilityKey | null
    /** As written in a monster stat block; null = computed. */
    dc?: number | null
    attack?: number | null
    slots: Record<string, { max: number; used: number }>
    /** Warlock Pact Magic: all slots of one level, back on a short rest. */
    pact?: { level: number; max: number; used: number } | null
  }
  spells: SheetSpell[]
  resources: SheetResource[]
  resistances: string[]
  immunities: string[]
  vulnerabilities: string[]
  condition_immunities: string[]
  features: SheetFeature[]
  /** Features the GM gave (homebrew `hb-…` or SRD keys); players can't change it. */
  granted?: string[]
  /** Free text (the old "features"). */
  notes: string
  build: SheetBuild
  overrides: {
    ac: number | null
    speed: number | null
    hp_max_bonus: number
    /** Attack id -> what the player changed on an attack the sheet makes (a weapon's). */
    attacks?: Record<string, AttackTweak>
  }
  inventory: SheetItem[]
  currency: { cp: number; sp: number; ep: number; gp: number; pp: number }
  heroic_inspiration: boolean
  xp: number
  /** Levels the GM granted (milestone advancement), used up by Level up. */
  levels_granted?: number
  alignment: string
  senses: string
  languages: string
  proficiencies: string
  /** Wild Shape: the creature it turned into. */
  form?: SheetForm | null
}

/** What using a consumable or a feature does. */
export interface SheetUse {
  /** grant: more actions this turn (Action Surge); reroll: a failed save again (Indomitable);
   *  attacks: `formula` attacks with the attack tagged `with_tag` (Flurry of Blows); standard:
   *  standard `actions` at once (Patient Defense); halve / reduce: the damage of a hit;
   *  spell: the sheet's `spell` without a slot (Favored Enemy); cure: end `types` conditions;
   *  recover: spell slots back (Arcane Recovery) or uses of `resource`; boost: + `formula` to a
   *  failed save or attack roll; convert: a spell slot into uses of `resource`, or (`into`
   *  "slot") uses into a spell slot (Font of Magic); metamagic: picked when casting a spell;
   *  shape: turn into a creature `forms` allows (Wild Shape); unshape: back to your own form. */
  kind:
    | 'heal'
    | 'temp'
    | 'damage'
    | 'save'
    | 'effect'
    | 'grant'
    | 'reroll'
    | 'attacks'
    | 'standard'
    | 'halve'
    | 'reduce'
    | 'spell'
    | 'cure'
    | 'recover'
    | 'boost'
    | 'convert'
    | 'metamagic'
    | 'shape'
    | 'unshape'
    | 'ac'
    | 'disadvantage'
    | 'strike'
    | 'succeed'
    | 'push'
    | 'follow_up'
  formula: string
  /** Numbers by level for `{name}` in the formula. */
  vars?: Record<string, LevelTable>
  damage_type: string
  save: AbilityKey | null
  dc: number | null
  effects: EffectApply[]
  cost: 'action' | 'bonus' | 'reaction' | 'other'
  target: 'self' | 'creature'
  consume: boolean
  /** Uses of its resource spent. */
  amount: number
  /** Offered on a combat card instead of the action bar: save_failed (Indomitable), miss
   *  (Peerless Skill), hit_by (Uncanny Dodge), hit (Stunning Strike), hit_near (Cutting
   *  Words); cast: picked when casting a spell (Metamagic). */
  on?: '' | 'save_failed' | 'miss' | 'hit_by' | 'hit' | 'hit_near' | 'cast' | 'damaged' | 'attacked_near' | 'ally_hit' | 'disengage'
  range_ft?: number | null
  grants?: Partial<Record<'action' | 'bonus_action' | 'reaction', number>>
  dc_ability?: AbilityKey | 'attack' | null
  with_tag?: string
  actions?: ('dash' | 'disengage' | 'dodge')[]
  types?: string[]
  once?: '' | 'turn'
  spell?: string
  /** The player picks how many points of the resource to spend (Lay on Hands). */
  pool?: boolean
  slots?: '' | 'pact' | 'spell'
  max_level?: number
  /** Only creatures of these types (Turn Undead). */
  creature_types?: string[]
  half_on_save?: boolean
  /** Healing shared among the targets, up to half their maximum (Preserve Life). */
  split?: boolean
  up_to_half?: boolean
  into?: 'resource' | 'slot'
  /** Resource key of the class rules ("sorcery_points"). */
  resource?: string
  /** Slot level -> uses it costs (into "slot"). */
  costs?: Record<string, number>
  metamagic?: Metamagic | null
  /** One use of this resource (key) is spent too: once per rest. */
  limit?: string
  /** Only when the resource it fills has no uses left (Wild Resurgence). */
  if_empty?: boolean
  /** On a hit or a miss: done at once, nothing to click (Sap, Graze). */
  auto?: boolean
  /** Only creatures of this size or smaller (Push). */
  max_size?: string | null
}

/** A creature a shape-shifting feature allows (derived.forms). */
export interface FormOption {
  key: string
  name: string
  cr: string
  size: string
  speed: number
  speeds: Record<string, number>
}

/** Mirror of Form in backend/app/rules5e/sheet.py: the creature a character turned into. */
export interface SheetForm {
  ref: string
  name: string
  cr: string
  size: string
  ac: number
  speed: number
  speeds: Record<string, number>
}

/** Mirror of Metamagic in backend/app/rules5e/sheet.py. */
export interface Metamagic {
  needs: ('save' | 'attack' | 'action' | 'damage' | 'duration' | 'more_targets')[]
  cast_as: '' | 'bonus'
  level_bonus: number
  save_disadvantage: boolean
  protect: boolean
  reroll_damage: boolean
  duration_mult: number
  concentration_advantage: boolean
  range_mult: number
  /** Damage of one of these types can become another of them (Transmuted Spell). */
  retype: string[]
  combines: boolean
}

export interface SheetItem {
  id: string
  ref: string
  name: string
  kind: 'weapon' | 'armor' | 'shield' | 'consumable' | 'gear' | 'tool' | 'focus' | 'ammo' | 'wondrous'
  qty: number
  weight: number
  equipped: boolean
  attuned: boolean
  requires_attunement: boolean
  rarity: string
  proficient: boolean | null
  weapon: {
    category: 'simple' | 'martial'
    melee: boolean
    damage: string
    damage_type: string
    versatile: string
    properties: string[]
    range_normal: number | null
    range_long: number | null
    mastery: string
    /** Kind of weapon (base compendium key) for Weapon Mastery; "" = its own key or name. */
    base?: string
  } | null
  armor: { category: 'light' | 'medium' | 'heavy' | 'shield'; base: number; dex_cap: number | null; str_req: number | null; stealth_dis: boolean } | null
  bonus_hit: number
  bonus_dmg: number
  bonus_ac: number
  bonus_save: number
  charges: {
    max: number
    used: number
    reset: 'dawn' | 'long' | 'short' | 'none'
    regain: string
    /** The last charge spent: a d20 at most this destroys the item; a 20 gives `lucky` back. */
    destroy_on?: number
    lucky?: string
  } | null
  use: SheetUse | null
  /** What it always does while active (item audit, stage 11); `choose` = an option to pick. */
  passive?: { name: string; choose?: { kind: 'ability' | 'damage_type' | 'skill' | 'condition'; options: string[] } | null } | null
  /** The option picked for the passive (Armor of Resistance: the damage type). */
  choice?: string
  /** Spells it casts with its charges (stage 11b). */
  spells?: { spell: string; level: number | null; charges: number; upcast: boolean; dc: number | null; attack: number | null; cost: string | null; max_charges?: number }[]
  /** Its passive works only without armor and shield (Bracers of Defense). */
  unarmored?: boolean
  /** Used up by casting its spells, one of the stack each time (stage 11c). */
  consumed?: boolean
  /** A Spell Scroll: its spell picked in the item details, DC and attack by level. */
  scroll?: boolean
  /** How much Frolls resolves, and what the GM does by hand. */
  automation?: '' | 'full' | 'partial' | 'manual' | 'narrative'
  by_hand?: string
  notes: string
}

export interface SheetFeature {
  id: string
  ref: string
  name: string
  source: 'class' | 'subclass' | 'species' | 'background' | 'feat' | 'custom' | 'monster' | 'granted' | 'item'
  level: number
  text: string
  cost: 'action' | 'bonus' | 'reaction' | 'other' | 'passive'
  resource_id: string | null
  use: SheetUse | null
  /** Always on while the feature is on the sheet (Danger Sense). */
  passive?: EffectDef | null
  auto: boolean
}

export interface SheetBuild {
  classes: { key: string; subclass: string; level: number }[]
  background: string
  species: string
  lineage: string
  base_scores: Record<AbilityKey, number> | null
  method: 'array' | 'buy' | 'roll' | 'manual'
  bg_increase: Partial<Record<AbilityKey, 1 | 2>>
  ability_bonus?: Partial<Record<AbilityKey, number>>
  ability_override?: Partial<Record<AbilityKey, number>>
  hp_rolls: number[]
  choices: Record<string, string[]>
}

/** Values computed by the server from the sheet: never stored. */
export interface SheetDerived {
  proficiency: number
  modifiers: Record<AbilityKey, number>
  saves: Record<AbilityKey, number>
  skills: Record<string, number>
  passive_perception: number
  passive_insight: number
  passive_investigation: number
  /** XP needed for the next level (null at level 20 and for NPCs). */
  xp_next: number | null
  initiative: number
  spell_dc: number | null
  spell_attack: number | null
  xp: number | null
  attacks: Record<string, { to_hit: number | null; dc: number | null; damage: string; parts?: [string, string][] }>
  hit_dice_total: number
  /** Feature id -> its formula as it is now ("" = nothing at this level). */
  uses?: Record<string, string>
  /** How the AC is made (null: typed by hand). */
  ac_formula: string | null
  /** [weight carried, capacity] in lb. */
  carrying: [number, number]
  attuned: number
  pending: number
  /** Feature id -> creatures its shape-shifting allows now (Wild Shape). */
  forms?: Record<string, FormOption[]>
}

/** Subclasses, species, backgrounds and feats a game adds to the SRD's (wizard and level up). */
export type OriginKind = 'subclass' | 'species' | 'background' | 'feat'
export type HomebrewKind = 'item' | 'spell' | 'monster' | 'effect' | 'feature' | 'condition' | OriginKind
/** What the rules editor edits. */
export type DefKind = 'item' | 'spell' | 'effect' | 'feature' | 'condition' | OriginKind

/** A homebrew entry of the game (players get only the visible ones). `override`: the game's
 * version of an SRD entry (same key). Effects say what the effect dialog needs. */
export interface HomebrewEntry {
  key: string
  kind: HomebrewKind
  name: string
  visible: boolean
  override?: boolean
  concentration?: boolean
  save?: boolean
  /** Subclasses, species, backgrounds and feats: the entry in the wizard catalog's shape
   * (a subclass names its `class`). */
  entry?: Record<string, unknown> & { key: string; name: string; class?: string }
}

/** A row of the rules editor's list. */
export interface DefRow {
  key: string
  name: string
  sub: string
  edited?: boolean
  homebrew?: boolean
}

/** A definition opened in the rules editor: the game's data and the SRD's (null for new). */
export interface DefEntry {
  kind: DefKind
  key: string
  name: string
  data: Record<string, unknown>
  srd: Record<string, unknown> | null
  edited: boolean
  homebrew: boolean
  visible: boolean
  /** What it does, in readable sentences (`depth` indents what a line contains). */
  preview: PreviewLine[]
}

/** A line of a definition's readable summary. */
export interface PreviewLine {
  t: string
  d: number
}

/** A validation error of a definition: where (field path) and what. */
export interface DefError {
  loc: (string | number)[]
  msg: string
}

/** A JSON schema as pydantic writes it (the parts the editor reads). */
export interface JsonSchema {
  type?: string | string[]
  title?: string
  description?: string
  properties?: Record<string, JsonSchema>
  required?: string[]
  items?: JsonSchema
  additionalProperties?: JsonSchema | boolean
  propertyNames?: JsonSchema
  enum?: (string | number | boolean | null)[]
  const?: string | number | boolean | null
  anyOf?: JsonSchema[]
  $ref?: string
  $defs?: Record<string, JsonSchema>
  default?: unknown
  minimum?: number
  maximum?: number
  maxLength?: number
  maxItems?: number
  /** Labels of the `enum` values (or of `const`), in the reader's language. */
  'x-labels'?: string[]
}

/** What the creation wizard chose (mirror of BuildInput in backend/app/game/protocol.py). */
export interface BuildInput {
  classes: { key: string; subclass: string; level: number }[]
  background: string
  species: string
  lineage: string
  base_scores: Record<AbilityKey, number> | null
  method: 'array' | 'buy' | 'roll' | 'manual'
  bg_increase: Partial<Record<AbilityKey, 1 | 2>>
  /** Customization (GM, or a game with typed scores): a bonus added last, a score that replaces all. */
  ability_bonus: Partial<Record<AbilityKey, number>>
  ability_override: Partial<Record<AbilityKey, number>>
  choices: Record<string, string[]>
  equipment: { class?: 'A' | 'B'; background?: 'A' | 'B' }
  size: 'small' | 'medium' | null
}

/** One choice of a build (rules5e/build.py Choice). */
export interface BuildChoice {
  id: string
  kind: 'pick' | 'abilities' | 'asi_or_feat'
  label: string
  level: number
  count: number
  options: { key: string; name: string; hint: string }[]
  picked: string[]
}

export interface BuildPreview {
  rid?: string
  build: SheetBuild
  sheet: Sheet
  derived: SheetDerived
  pending: BuildChoice[]
  choices: BuildChoice[]
  errors: { choice_id: string; message: string }[]
  /** Each score and where it comes from (rules5e/build.py ability_parts); null = no scores yet. */
  abilities: Record<AbilityKey, AbilityParts> | null
}

export interface AbilityParts {
  base: number
  background: number
  asi: number
  feats: number
  items: number
  /** Score an item sets (Gauntlets of Ogre Power), when it is higher. */
  set: number | null
  misc: number
  override: number | null
  total: number
}

/** GET /api/compendium/catalog: what the wizard shows, without long texts. */
export interface CompendiumCatalog {
  classes: {
    key: string
    name: string
    hit_die: number
    caster: 'full' | 'half' | 'pact' | 'none'
    spell_ability: AbilityKey | null
    saves: AbilityKey[]
    primary: string
    skills: { count: number; options: string[] }
    armor: string[]
    weapons: string
    tools: string
    equipment: { A: [string, number][]; A_gp: number; B_gp: number }
    features: { key: string; name: string; level: number; levels: number[] }[]
    subclasses: { key: string; name: string; homebrew?: boolean; features?: { key: string; name: string; level: number }[] }[]
  }[]
  species: {
    key: string
    name: string
    homebrew?: boolean
    sizes: ('small' | 'medium')[]
    speed: number
    traits: { key: string; name: string }[]
    /** `spells`: what the lineage gives, by character level. */
    lineages: { key: string; name: string; notes: string; spells?: { level: number; name: string }[] }[]
  }[]
  backgrounds: {
    key: string
    name: string
    homebrew?: boolean
    abilities: AbilityKey[]
    feat: string
    feat_option: string
    skills: string[]
    tool: string
    equipment: { A: [string, number][]; A_gp: number; B_gp: number }
  }[]
  feats: { key: string; name: string; category: string; prerequisite: string; homebrew?: boolean }[]
  recommended: Record<string, { abilities: AbilityKey[]; background: string; skills: string[]; cantrips: string[]; spells: string[] }>
  xp: number[]
  item_names: Record<string, string>
}

export type CompendiumKind = 'monster' | 'spell' | 'item' | 'class' | 'species' | 'background' | 'feat'

/** A compendium search result. */
export interface CompendiumItem {
  key: string
  name: string
  cr?: string
  type?: string
  size?: string
  level?: number
  school?: string
  /** Spells: how much Frolls resolves (spell audit). */
  automation?: SheetSpell['automation']
  /** Items. */
  kind?: SheetItem['kind']
  rarity?: string | null
  attunement?: boolean
  /** A game's own entry (homebrew), not from the SRD. */
  homebrew?: boolean
  /** Base item keys of a variant to choose from (a +1 Weapon); null = none to choose. */
  bases?: string[] | null
}

/** A whole compendium entry: a monster's NPC sheet, or a spell for a sheet. */
export interface CompendiumEntry extends CompendiumItem {
  sheet?: Sheet
  spell?: SheetSpell
  classes?: string[]
}

export interface CharacterAttribute {
  name: string
  current: string
  max: string
}

/** Journal character. Players receive only the ones they play, without `gm_notes`. */
export interface Character {
  id: string
  name: string
  avatar: string | null
  bio: string
  gm_notes?: string
  attributes: CharacterAttribute[]
  abilities: Ability[]
  sheet: Sheet | null
  derived: SheetDerived | null
  folder_id: string | null
  /** Player who plays it: sees it, edits it, speaks with its name. */
  player_id: string | null
  archived: boolean
}

/** A picture and/or text the GM shares with players (players get no notes or share list). */
export interface Handout {
  id: string
  name: string
  image: string | null
  text: string
  gm_notes?: string
  folder_id: string | null
  /** Player ids, or "all". */
  shared_with?: string[]
  archived: boolean
}

/** What the GM shows the players now (a picture, or a handout's picture and text). */
export interface Shown {
  id: string
  /** Player ids; null = every player. */
  to: string[] | null
  title: string
  image?: string | null
  text?: string
  handout_id?: string
}

/** A player character nobody plays yet, offered to players without one. */
export interface Claimable {
  id: string
  name: string
  avatar: string | null
}

export type HandoutPatch = Partial<Omit<Handout, 'id'>>

export interface JournalFolder {
  id: string
  name: string
  parent_id: string | null
}

export type CharacterPatch = Partial<Omit<Character, 'id' | 'derived'>>

/** One entry of the event log, as the GM history shows it. */
export interface HistoryEvent {
  seq: number
  player_id: string | null
  kind: string
  summary: string
  /** Map-object change: the GM can revert it. */
  revertible: boolean
  reverted: boolean
  created_at: string
}

/** Sent on reconnect when the page is still loaded: the server sends back only what changed. */
export interface Resume {
  seq: number
  page_id: string
  chat_id?: number
}

export type ClientMessage = { rid?: string } & (
  | { type: 'hello'; player: Omit<Player, 'online' | 'settings'>; resume?: Resume; token?: string }
  | { type: 'player.update'; name?: string; color?: string; settings?: PlayerSettings }
  | { type: 'game.settings'; measurement?: Measurement; npc_hp?: NpcHp }
  | { type: 'game.options'; patch: Record<string, OptionValue> }
  | { type: 'combat.undo'; seq?: number; card_id?: number }
  | { type: 'combat.redo'; card_id: number }
  | {
      type: 'combat.act'
      actor_id: string
      action: ActAction
      targets: { id: string; cover?: 0 | 2 | 5 }[]
      point?: { x: number; y: number } | null
      dir?: number | null
      mode?: RollMode
      hidden?: boolean
      reaction?: boolean
      amount?: number
      /** Picked for an effect that asks (Hex: an ability). */
      choice?: string | null
      /** Spell: Metamagic options (feature ids), the damage type Transmuted Spell picks. */
      metamagic?: string[]
      retype?: string | null
      /** The Ready action (standard "ready"): the attack or spell held and its trigger. */
      ready?: ActAction | null
      trigger?: string | null
      /** Release the readied action now, with the reaction. */
      readied?: boolean
    }
  | { type: 'combat.add_damage'; card_id: number; target_id: string; formula: string; damage_type: string | null }
  | { type: 'combat.roll'; card_id: number; token_id: string; mode: RollMode }
  | { type: 'combat.roll_rest'; card_id: number }
  | { type: 'zone.move'; token_id: string; effect_id: string; x: number; y: number }
  | { type: 'zone.spare'; token_id: string; effect_id: string; spared: string[] }
  | { type: 'encounter.save'; id: string; name: string; monsters: [string, number][] }
  | { type: 'encounter.delete'; id: string }
  | { type: 'handout.create'; id: string; handout: HandoutPatch }
  | { type: 'handout.update'; id: string; patch: HandoutPatch }
  | { type: 'handout.delete'; id: string }
  | { type: 'char.claim'; id: string }
  | { type: 'show.set'; image?: string | null; handout_id?: string | null; title?: string; to?: string[] | null }
  | { type: 'show.clear' }
  | { type: 'game.pause'; paused: boolean }
  | { type: 'encounter.place'; id: string; page_id: string; x: number; y: number; layer: 'objects' | 'gm' }
  | { type: 'encounter.reveal'; id: string }
  | {
      type: 'party.award'
      character_ids: string[]
      xp: number
      xp_each: boolean
      levels: number
      coins: Partial<Record<Coin, number>>
      items: { character_id: string; ref?: string | null; item?: SheetItem | null; qty: number }[]
      reason: string
    }
  | {
      type: 'check.request'
      token_ids: string[]
      roll: CheckRoll
      key: string
      dc?: number | null
      mode: CheckMode
      passive?: boolean
    }
  | { type: 'combat.legendary_resistance'; card_id: number; target_id: string }
  | { type: 'combat.option'; card_id: number; target_id: string; feature_id: string; row?: number; slot?: number }
  | { type: 'combat.start'; token_ids: string[] }
  | { type: 'combat.apply_row'; card_id: number; target_id: string | null }
  | { type: 'combat.override'; card_id: number; target_id: string; damage?: number | null; flip?: boolean }
  | { type: 'combat.begin' }
  | { type: 'combat.end' }
  | { type: 'combat.initiative_roll'; token_id: string; mode: RollMode }
  | { type: 'page.view'; page_id: string }
  | { type: 'page.create'; page?: Partial<Page> }
  | { type: 'page.update'; id: string; patch: Partial<Page> }
  | { type: 'page.delete'; id: string }
  | { type: 'page.duplicate'; id: string }
  | { type: 'game.player_page'; page_id: string; player_id?: string | null }
  | { type: 'obj.create'; objects: Omit<MapObject, 'owner_id' | 'z'>[] }
  /** via: waypoints of a move per object id, flat [x, y, ...]; combat movement follows them. */
  | { type: 'obj.update'; patches: ObjectPatch[]; via?: Record<string, number[]> }
  | { type: 'obj.preview'; items: PreviewItem[] }
  | { type: 'measure'; page_id: string; segment: Segment | null; object_id?: string }
  | { type: 'obj.delete'; ids: string[] }
  | { type: 'obj.order'; ids: string[]; to: 'front' | 'back' }
  | {
      type: 'chat.send'
      text: string
      as_character?: string | null
      selected_id?: string | null
      target_id?: string | null
      answers?: string[]
    }
  | { type: 'ping'; page_id: string; x: number; y: number; pull?: boolean }
  | { type: 'turn.set'; order: TurnEntry[]; round?: number }
  | { type: 'turn.add'; entry: TurnEntry }
  | { type: 'turn.update'; id: string; value?: string; name?: string }
  | { type: 'turn.remove'; id: string }
  | { type: 'turn.next' }
  | { type: 'turn.back' }
  | { type: 'turn.sort'; descending?: boolean }
  | { type: 'undo' }
  | { type: 'redo' }
  | { type: 'history.get' }
  | { type: 'event.revert'; seq: number }
  | { type: 'char.create'; id: string; character: CharacterPatch }
  | { type: 'char.update'; id: string; patch: CharacterPatch }
  | { type: 'char.delete'; id: string }
  | { type: 'folder.create'; id: string; name: string; parent_id?: string | null }
  | { type: 'folder.update'; id: string; name?: string; parent_id?: string | null }
  | { type: 'folder.delete'; id: string }
  | { type: 'macro.create'; id: string; name: string; action: string; in_bar: boolean }
  | { type: 'macro.update'; id: string; name?: string; action?: string; in_bar?: boolean }
  | { type: 'macro.delete'; id: string }
  | { type: 'table.create'; id: string; name: string }
  | { type: 'table.update'; id: string; name?: string; show_players?: boolean; items?: TableItem[] }
  | { type: 'table.delete'; id: string }
  /** side: index, or null for a random one */
  | { type: 'token.side'; ids: string[]; side: number | null }
  | { type: 'deck.create'; id: string; name: string }
  | {
      type: 'deck.update'
      id: string
      name?: string
      back?: string | null
      cards?: Card[]
      settings?: Partial<DeckSettings>
    }
  | { type: 'deck.delete'; id: string }
  | {
      type: 'deck.action'
      deck_id: string
      action: DeckActionKind
      count?: number
      player_id?: string | null
      card_ids?: string[]
      object_ids?: string[]
      page_id?: string | null
      x?: number
      y?: number
      face_down?: boolean
    }
  | {
      type: 'asset.create'
      id: string
      name: string
      url: string
      thumb: string | null
      width: number
      height: number
      folder?: string
      tags?: string[]
    }
  | { type: 'asset.update'; id: string; name?: string; folder?: string; tags?: string[] }
  | { type: 'asset.delete'; ids: string[] }
  | {
      type: 'sheet.roll'
      character_id: string
      roll: SheetRollKind
      key?: string | null
      mode?: RollMode
      crit?: boolean
      token_id?: string | null
      target_id?: string | null
      gm_only?: boolean
    }
  | { type: 'sheet.rest'; character_id: string; kind: 'short' | 'long' | 'hit_die'; hit_dice?: number }
  | { type: 'combat.initiative'; token_ids: string[]; group?: boolean }
  | { type: 'turn.use'; id: string; what: TurnAction; used: boolean }
  | {
      type: 'effect.apply'
      token_ids: string[]
      preset?: string | null
      effect?: Partial<Effect> & { name: string }
      source_id?: string | null
      concentrate?: boolean
      dc?: number | null
    }
  | { type: 'effect.remove'; token_id: string; effect_id: string }
  | { type: 'effect.end_concentration'; token_id: string }
  | {
      type: 'sheet.cast'
      character_id: string
      spell_id: string
      slot?: number | null
      ritual?: boolean
      token_id?: string | null
      target_ids?: string[]
      choice?: string | null
      metamagic?: string[]
      retype?: string | null
    }
  | { type: 'fog.set'; page_id: string; enabled: boolean }
  | ({ type: 'fog.op'; page_id: string } & FogArea)
  | { type: 'fog.reset'; page_id: string; mode: 'reveal' | 'hide' }
  | { type: 'compendium.search'; rid?: string; kind: CompendiumKind; query?: string; cr?: string | null; level?: number | null; category?: string | null; rarity?: string | null; limit?: number }
  | { type: 'compendium.texts'; rid?: string; refs: string[] }
  | { type: 'homebrew.save'; rid?: string; kind: HomebrewKind; key?: string | null; name: string; data?: Record<string, unknown> | null; visible?: boolean; update_sheets?: boolean }
  | { type: 'defs.schemas'; rid?: string }
  | { type: 'defs.list'; rid?: string; kind: DefKind; query?: string; limit?: number }
  | { type: 'defs.get'; rid?: string; kind: DefKind; key: string }
  | { type: 'defs.check'; rid?: string; kind: DefKind; key?: string; data: Record<string, unknown> }
  | { type: 'homebrew.remove'; rid?: string; key: string }
  | { type: 'item.add'; character_id?: string | null; token_id?: string | null; ref?: string | null; base?: string | null; item?: SheetItem | null; qty?: number }
  | { type: 'item.give'; from_character_id: string; item_id: string; qty: number; to_token_id?: string | null; to_character_id?: string | null }
  | { type: 'char.build'; rid?: string; id?: string | null; character_id?: string | null; name?: string | null; avatar?: string | null; build: BuildInput; place?: { page_id: string; x: number; y: number } | null }
  | { type: 'char.build_preview'; rid?: string; character_id?: string | null; build: BuildInput; quick_class?: string | null; quick_level?: number }
  | { type: 'char.roll_abilities'; rid?: string }
  | { type: 'char.level_up'; rid?: string; character_id: string; class_key: string; hp: 'average' | 'roll'; choices: Record<string, string[]> }
  | { type: 'compendium.get'; kind: CompendiumKind; key: string }
  | { type: 'compendium.add_monster'; key: string }
  | { type: 'compendium.place'; key: string; page_id: string; x: number; y: number; layer?: 'objects' | 'gm' }
  | { type: 'compendium.add_spell'; key: string; character_id: string }
  | {
      type: 'spell.saves'
      character_id: string
      spell_id: string
      slot: number
      token_id?: string | null
      target_ids: string[]
    }
  | {
      type: 'combat.apply'
      token_ids: string[]
      kind: HpChange
      amount: number
      damage_type?: string | null
      half?: boolean
      critical?: boolean
    }
)

export interface CombatPrompt {
  id: string
  kind: 'oa'
  actor_id: string
  actor_name: string
  target_id: string
  target_name: string
  attack_id: string
  attack_name: string
}

export interface ActAction {
  kind: 'attack' | 'spell' | 'multiattack' | 'standard' | 'legendary' | 'item' | 'feature'
  id: string
  slot?: number | null
}

export type SheetRollKind = 'check' | 'save' | 'skill' | 'initiative' | 'attack' | 'damage' | 'death_save'
export type HpChange = 'damage' | 'healing' | 'temp'

/** Every server message carries `seq`: the last committed event when it was sent. */
export type ServerMessage = { seq?: number } & (
  | { type: 'options'; options: GameOption[] }
  | {
      type: 'welcome'
      /** Server version: differs from the client's after a publish until the page reloads. */
      version: string
      you: Player
      game: GameState
      players: Player[]
      pages: Page[]
      journal: { characters: Character[]; handouts: Handout[]; claimable?: Claimable[]; folders: JournalFolder[] }
      macros: Macro[]
      tables: RollableTable[]
      decks: Deck[]
      assets: Asset[]
      chat: ChatMessage[]
      /** append: `chat` holds only the messages missed while disconnected. */
      chat_mode: 'replace' | 'append'
      resumed: boolean
      options: GameOption[]
      /** Version of GET /api/compendium/catalog (cache key). */
      catalog_v: string
      homebrew: HomebrewEntry[]
      /** The conditions as data (speed, what a creature can still do). */
      conditions: ConditionDef[]
    }
  | { type: 'page.snapshot'; page: Page; objects: MapObject[] }
  /** Answer to a resume: only the objects changed since, and the ids gone. */
  | { type: 'page.resume'; page: Page; objects: MapObject[]; removed: string[] }
  | { type: 'page.updated'; page: Page }
  | { type: 'page.created'; rid?: string; id: string }
  | { type: 'pages'; pages: Page[] }
  | { type: 'game'; game: GameState }
  | { type: 'players'; players: Player[] }
  | { type: 'obj.upsert'; objects: MapObject[] }
  | { type: 'obj.removed'; ids: string[] }
  | { type: 'obj.preview'; items: PreviewItem[] }
  | { type: 'measure'; page_id: string; player_id: string; color?: string; segment: Segment | null }
  | { type: 'chat'; message: ChatMessage }
  /** A combat card changed (undone, extra damage): replace it by id. */
  | { type: 'chat.update'; message: ChatMessage }
  /** An opportunity to react (not stored): accept with combat.act reaction=true. */
  | { type: 'combat.prompt'; prompt: CombatPrompt }
  /** An area spell flashed on the page for a moment. */
  | {
      type: 'combat.flash'
      page_id: string
      shape: { kind: 'circle' | 'square' | 'cone' | 'line'; x: number; y: number; size: number; dir: number; width: number }
      color: string
    }
  | {
      type: 'ping'
      page_id: string
      x: number
      y: number
      color: string
      player_id: string
      pull: boolean
    }
  | { type: 'error'; rid?: string; detail: string }
  | { type: 'notice'; detail: string }
  /** What my Ctrl+Z / Ctrl+Y would do; null = nothing. */
  | { type: 'undo.state'; undo: string | null; redo: string | null }
  | { type: 'history'; events: HistoryEvent[] }
  | { type: 'history.add'; event: HistoryEvent }
  | { type: 'history.update'; event_seq: number; reverted: boolean }
  | { type: 'journal.upsert'; characters?: Character[]; handouts?: Handout[]; folders?: JournalFolder[] }
  | { type: 'journal.removed'; character_ids?: string[]; handout_ids?: string[]; folder_ids?: string[] }
  | { type: 'show'; show: Shown | null }
  | { type: 'journal.claimable'; characters: Claimable[] }
  | { type: 'pause'; paused: boolean }
  | { type: 'macro.upsert'; macros: Macro[] }
  | { type: 'macro.removed'; ids: string[] }
  | { type: 'table.upsert'; tables: RollableTable[] }
  | { type: 'table.removed'; ids: string[] }
  | { type: 'deck.upsert'; decks: Deck[] }
  | { type: 'deck.removed'; ids: string[] }
  | { type: 'asset.upsert'; assets: Asset[] }
  | { type: 'asset.removed'; ids: string[] }
  | { type: 'compendium.results'; rid?: string; kind: CompendiumKind; items: CompendiumItem[] }
  | { type: 'compendium.entry'; kind: CompendiumKind; entry: CompendiumEntry }
  | { type: 'compendium.added'; rid?: string; character_id: string }
  | { type: 'compendium.texts.result'; rid?: string; texts: Record<string, string> }
  | ({ type: 'char.build_preview.result' } & BuildPreview)
  | { type: 'char.roll_abilities.result'; rid?: string; values: number[] }
  | { type: 'char.built'; rid?: string; character_id: string }
  /** Level up done (to the sender): the hit die rolled (`roll`, null = average) and the HP gained. */
  | { type: 'char.leveled'; rid?: string; character_id: string; level: number; die: number; roll: number | null; hp_die: number; con: number; gained: number; hp_max: number }
  | { type: 'homebrew.list'; entries: HomebrewEntry[] }
  | { type: 'conditions'; conditions: ConditionDef[] }
  /** The auras on the page, sent again whenever they change. */
  | { type: 'auras'; page_id: string; auras: Aura[] }
  | { type: 'homebrew.saved'; rid?: string; key: string }
  | { type: 'homebrew.removed'; rid?: string; key: string }
  | { type: 'defs.schemas'; rid?: string; schemas: Record<DefKind, JsonSchema> }
  | { type: 'defs.list'; rid?: string; kind: DefKind; items: DefRow[]; total: number }
  | ({ type: 'defs.entry'; rid?: string } & DefEntry)
  | { type: 'defs.checked'; rid?: string; errors: DefError[]; data?: Record<string, unknown>; preview: PreviewLine[] }
  /** The message needs a target token, or answers to roll queries, before it can go out. */
  | { type: 'chat.needs'; rid?: string; target: boolean; queries: Query[] }
)
