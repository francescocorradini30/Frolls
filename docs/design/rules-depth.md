# Rules depth: 5e mechanics, data-driven and GM-editable

Plan started 2026-11-04. Goal: cover as many SRD 5.2 mechanics as possible, automatically and
correctly, while every mechanic stays **data**, editable by the GM and usable for homebrew.

## Principles

1. **Building blocks in code, cases in data.** The code knows generic blocks (a resistance, a
   bonus to a roll, extra damage on a hit, a trigger at the start of a turn, a zone…). Rage,
   Bless, Hex, Spirit Guardians are *instances*: records made of blocks. No `is_rage` flags.
2. **Everything editable.** Any SRD spell, feature, effect or condition can be overridden per
   game by the GM, cloned, or created from scratch, with the same fields the SRD data uses.
   Overrides live in `homebrew` (same key = override of the SRD entry for that game).
3. **Never block the table.** Each automation has a manual fallback; the GM can edit, skip or
   undo every step (existing override / `apply_row` / undo by merge).
4. **Pure rules.** Resolution stays in `rules5e/` as pure functions with unit tests; the server
   only gathers state, calls them and commits one event per intent.
5. **Each stage = implement, test (pytest + e2e), bump, dev log, commit, stop.**

## Model (target)

- `Modifier` (one block): `kind` (resist, immune, vulnerable, condition_immunity, roll_bonus,
  roll_dice, advantage, disadvantage, ac_bonus, ac_set, speed, damage_bonus, damage_dice,
  crit_range, min_roll, auto_fail, temp_hp…), a `filter` (roll kind, ability, skill, attack
  type melee/ranged/weapon/spell, damage type, ability used) and a value. Effects become a list
  of modifiers plus duration, ending, concentration, repeat save and triggers.
- `Trigger`: `on` (turn_start, turn_end, hit, hit_by, damaged, enter_zone, save_failed…), `once`
  (per turn / round / rest), `cost` (resource, reaction), `do` (damage, heal, save, apply effect,
  end effect, prompt).
- `SpellDef` / `FeatureDef`: casting time, range, components, targets (count, area shape and
  size), attack or save (ability, half on save), damage/heal per slot level, effects applied to
  targets and caster, duration, concentration, ritual, upcast rules, resource cost.
- Migration: current `Effect` fields (`resist`, `melee_damage`, `str_advantage`, `dice`,
  `bonus`, `ac`…) map to modifiers; old saved effects upgrade on load.

## Done

- **Stage 1 (v0.4.0)**: `rules5e/modifiers.py` (`Modifier` with `Filter` on rolls, abilities,
  skills and attack tags; `Trigger` on turn start/end with save, damage, half, heal, end).
  Kinds so far: roll_bonus, roll_dice, advantage, disadvantage, auto_fail, ac_bonus, ac_min
  (instead of ac_set: "AC can't be lower than", Barkskin), resist, immune, vulnerable,
  condition, condition_immunity, damage_bonus, damage_dice, crit_range. Deferred to the class
  stages: speed, min_roll, temp_hp; trigger `once`/`cost` and events other than turns go with
  stages 7–8. `Effect` = name, duration, ending, concentration + `modifiers` + `triggers`;
  old fields upgraded by a `model_validator`. Presets rewritten as modifiers. Server: rolls
  pass a `Roll(kind, ability, skill, attack tags)`, `_health` reads resist/immune/vulnerable
  from effects, `_fire_triggers` in `combat.py` replaces the repeated-save code. Rage now
  follows 2024: advantage on Strength skill checks, damage bonus on any Strength attack.

- **Stage 2a (v0.4.1)**: areas. `rules5e/geometry.py` `Shape` (circle, square, cone, line in
  page pixels), `place()` from an `Area` (+ `width_ft` for lines), `contains`/`covered` (cell
  centre inside; cone width = distance; lines half-open across, so 10 ft = two rows),
  `edge_point()`; mirror `frontend/src/lib/canvas/areas.ts`. Toolbar ◎ flyout: circle, cone,
  line, square (template objects, direction = `rotation`). Target mode aims every shape:
  cones/lines/cubes with range self or touch start at the caster (cube next to its nearest
  side), otherwise at a point (cone/line: origin click, then direction); `combat.act.dir`;
  `combat.flash` sends the shape. Importer reads line length and width from the text.

- **Stage 2b (v0.5.0)**: definitions. `EffectDef` in `rules5e/effects.py` (name, duration,
  rounds, when, concentration, modifiers, triggers, `vars` = `LevelTable`s by class level,
  character level or slot; `{var}` placeholders in name, duration, dice and trigger formulas,
  `Modifier.scale` takes a modifier's value from a variable) and `instantiate()`; `PRESETS`
  are definitions (Rage damage and the Bardic Inspiration die are variables now, no code for
  them). `SpellDef` (the spell's definition; `Spell` = definition + sheet fields) with
  `effects: [Apply{to: targets|self, effect}]`, `targets`, `upcast_targets`,
  `cantrip_scaling` (dice / targets / none) and `max_targets()`; `Use` (feature and item
  definition) with `effects` and `amount` (resource uses spent). Old `effect` preset keys
  upgrade on load. Server: target effects land on a hit (attack), a failed save (cards keep
  the made effects) or at once; self effects on the caster; too many targets = a card
  warning, never a block. Importer: each SRD spell carries its own copy of its effect, target
  counts and per-slot targets read from the text. Client: banner shows "n/max picked".
  Not yet: homebrew overrides of SRD keys (stage 6), feature definitions from data files for
  every class feature (stages 4–5).

- **Stage 3 (v0.6.0)**: conditions as data. `rules5e/conditions.py`: `ConditionDef` (key,
  name, `implies`, `modifiers`, `per_level` for Exhaustion) for the 15 SRD 5.2 conditions
  plus Dead; `expand()` (included conditions, minus condition immunities: Petrified →
  Poisoned), `sourced()` names an included condition's blocks after the status on the token
  (a stunned creature can't act because it is "stunned"), `sources_of(effects)` (who gave a
  condition: the grappler, the charmer; `Effect.source`). New modifier kinds `auto_crit`,
  `speed_set`, `speed_bonus`, `cant` (actions, bonus actions, reactions, concentrate,
  attack); `Filter.range` near/far (Prone) and `Filter.other` source/not_source (Grappled,
  Charmed); roll kind `initiative` (check filters match it). `rolls.d20_test` reads the
  conditions from data; reasons are whole localized sentences. Server: `_cant()` (players
  can't act while they can't take actions; concentration ends on anything that can't
  concentrate; no reactions → no threat or flanking); Petrified resists all damage. Auto
  cover (option `auto_cover`, on): another creature crossing the line between the two
  centres gives Half Cover, better manual cover wins (`geometry.creature_cover` ↔
  `canvas/rules.ts creatureCover`, shown in the target tag). The table goes to clients in
  the welcome (`conditions`): speed in the action bar and tracker comes from it
  (`util/conditions.ts`, `store.speedOf`). Charmed attacking the charmer is a card
  warning, not a block. Not automatic: sight and hearing (Blinded/Deafened checks,
  Frightened's line of sight), crawling, walls as cover.

- **Stage 4a (v0.6.1)**: class feature blocks, Barbarian and Fighter. `Feature.passive`
  (an `EffectDef` always on while the feature is on the sheet, filled by class levels:
  `sheet.passive_effects`); the server reads every creature through `_modded()` = token
  effects + passives, minus effects whose `unless` conditions it has (Danger Sense:
  Incapacitated). `EffectDef/Effect.ends_if` (ends when the bearer gets a condition: Rage and
  Incapacitated), `Trigger.unless_did` (fires only if the bearer did not attack / force a save
  since its last turn; tracker entry `did`, "began" for an effect started on its own turn),
  modifier `cant` "cast" (Rage: no spells, players blocked). `Use.kind` "grant" with `grants`
  (Action Surge: `used.granted_action`, the pip shows ×2; `_spend` counts one Attack action
  per `extra_attack` attacks) and "reroll" with `on: save_failed` (Indomitable): card rows of
  failed saves list `options`, `combat.option` spends the use and rolls again with the bonus;
  a success turns the row around with the same code as Legendary Resistance (`_turn_save`).
  Reckless Attack is an effect preset. Features with a use are in the action bar's ⚑ menu.
  Data in `class_rules.FEATURE_USES` / `FEATURE_PASSIVES`.

- **Stage 4b (v0.7.0)**: Rogue and Monk; stage 4 closed. Attacks carry `tags` (finesse,
  light, thrown, `unarmed`, `monk`); every built character has an Unarmed Strike (not a
  weapon attack), Martial Arts gives Monk weapons and Unarmed Strikes Dexterity and its die
  (no armor, no shield). Filter `any_attacks` (at least one tag) and `needs` (Advantage, or an
  ally next to the target and no Disadvantage: known once the d20 is rolled, `Roll.edge` /
  `ally_near`); `Modifier.once` "turn" (tracker entry `once`, by source name, any creature's
  turn). Sneak Attack is a passive with `{dice}d6` by Rogue level. Modifier kind `evasion`
  (Rogue, Monk; off while Incapacitated), also when a failed save is turned around. `Use.kind`
  `attacks` (`formula` attacks with the attack tagged `with_tag`: Martial Arts' bonus strike,
  Flurry of Blows), `standard` (`actions` at once: Patient Defense, Step of the Wind),
  `halve`/`reduce` with `on: hit_by` (Uncanny Dodge, Deflect Attacks with damage `types`),
  `save` with `on: hit` (Stunning Strike: `dc_ability`, `once`, `attack` filter, effects on
  `targets` or `saved`). Card options on hit rows name who uses them (`by`); the target's
  reaction is spent, the hit is dealt again from the hit points before it (or the proposed
  damage changes in GM-approval mode). `FEATURE_EXTRAS`: one feature, several uses (Monk's
  Focus). `@dex` in formulas. Importer fix: Stunning Strike at level 5 and the missing Deflect
  Attacks (Open5e rows). Not yet: Cunning Strike, Steady Aim, Reliable Talent, Deflect's
  redirect, Uncanny Metabolism, Heightened Focus (three strikes), Stunning Strike's half Speed,
  bonus Dash/Disengage only with Cunning Action (anyone can pick "as bonus action").

- **Stage 5a (v0.7.1)**: Paladin and Ranger. Spells cast on a hit: `SpellDef.on` "hit" +
  `on_attack` filter (Divine Smite, Searing Smite, Shining Smite, Ensnaring Strike); the card
  row of a hit offers them with the slot levels left (`options[].slots`, `combat.option.slot`),
  the bonus action is spent, the damage joins the hit (dice doubled on a critical) and the
  hit is dealt again from the hit points before it (`_deal_again`, shared with Uncanny Dodge),
  then the save and the effects on the creature hit. `DamagePart.vs` (Divine Smite +1d8 against
  Fiends and Undead, read from `creature_type`). Marks: modifiers with `against` and
  `filter.other: source` add damage to their source's hits only (`effects5e.toward`, Hunter's
  Mark, Hex). Auras: `EffectDef/Effect.aura` (radius, from a variable) on passives work on allies
  within the radius (`_auras` in `_modded`): Aura of Protection (+Cha to saves, min 1, 30 ft at
  18), Aura of Courage, Aura of Devotion; condition immunities from effects, passives and auras
  keep effect conditions off (`_with_effects`). `LevelTable` of an ability ("cha"), without
  steps, with `min`; a step at 0 counts for creators without that class. `Use.kind` "spell"
  (Favored Enemy: Hunter's Mark without a slot; on a hit: Paladin's Smite), "cure" (Lay on
  Hands: Poisoned for 5 points), `Use.pool` (Lay on Hands: the player picks the points,
  `combat.act.amount`). `ALWAYS_SPELLS` (Divine Smite, Hunter's Mark, Oath of Devotion).
  Radiant Strikes, Abjure Foes, Tireless. Slots: `_spend_slot` also spends the Pact Magic slot.
  Importer `SPELL_FIXES` (smites, marks, Divine Favor as an effect on the caster). Not yet:
  Hex's chosen ability, moving a mark, Relentless Hunter, Precise Hunter, Restoring Touch,
  Sacred Weapon, Hunter's Prey, one Aura of Protection at a time (two paladins add up).

- **Stage 5b (v0.7.2)**: Warlock, Cleric, Wizard. Spell context in rolls: `Roll.spell`,
  `spell_level`, `school` (`SpellDef.school`, filled from the compendium for old sheets) and
  `Filter.spells` / `spell_levels` / `schools`; roll kinds "damage" (a spell's damage without
  an attack roll: the caster's damage modifiers now reach save and automatic spells) and
  "heal". Spell attacks are tagged "spell" (they no longer count as weapon attacks) and offer
  hit options too. Modifier kinds `heal_bonus` / `heal_self` (+ `per_slot`, Disciple of Life,
  Blessed Healer), `heal_max` (Supreme Healing), `potent` (Potent Cantrip: half damage on a
  miss or a save); `Filter.concentration` (Eldritch Mind). Choices: `EffectDef.choose`
  (ability or damage type, `Modifier.chosen`), `combat.act.choice` / `sheet.cast.choice`, the
  client asks with `ui.choose` (Hex, Fiendish Resilience); the same effect from the same
  creature replaces the old one. `Use.vars` (+ `LevelTable.gate`: Sear Undead from Cleric 5),
  `Use.kind` "recover" (Magical Cunning, Arcane Recovery: highest slots first) and "boost"
  (Dark One's Own Luck: + 1d10 to a failed save), `creature_types` (Turn Undead),
  `half_on_save`, `split` + `up_to_half` (Preserve Life); saves forced on a hit deal damage
  (Hurl Through Hell). `Trigger.on` "kill" + `temp` (Dark One's Blessing; `Capture.dealer`).
  Class choices as data (`class_rules.CLASS_CHOICES`): Divine Order (Protector: Martial
  weapons; Thaumaturge: one more cantrip, + Wisdom to Arcana/Religion), Blessed Strikes
  (Divine Strike, Potent Spellcasting), Eldritch Invocations from the class's option list
  (importer `options()`: invocations and Metamagic in classes.json), Scholar. Invocations
  automated: Agonizing Blast, Eldritch Mind, the free-casting ones (Armor of Shadows, Fiendish
  Vigor, Mask of Many Faces…); the others are text. Empowered Evocation, Divine Spark, Life
  Domain and Fiend spells always prepared. Client bug fixed: `act()` never sent `amount` (Lay
  on Hands from the bar). Not yet: Divine Intervention, Sculpt Spells, Overchannel, Spell
  Mastery, Signature Spells, Mystic Arcanum, Eldritch Smite, Lifedrinker, Pact of the Blade
  weapon, Eldritch Spear's range, Repelling Blast's push, Divine Strike's Necrotic choice,
  Dark One's Own Luck on checks, Hurl Through Hell against Fiends, Improved Blessed Strikes'
  temporary hit points, Thaumaturge's Arcana, Protector's Heavy armor (armor training isn't
  enforced).

- **Stage 5c (v0.7.3)**: Sorcerer and Bard (Druid moved to 5d). Modifier kinds `dc_bonus`
  (Innate Sorcery: +1 spell save DC, with Advantage on spell attacks) and `boost` (a die the
  bearer adds to a failed d20 test from the card; using it ends the effect: Bardic
  Inspiration); `Filter.damage_types` / `Roll.damage_types` (Elemental Affinity: Resistance
  and + Charisma to spells of the chosen type, a class choice of the Draconic subclass).
  `Use.kind` "convert" (a spell slot into `formula` uses of `resource`, `{slot}` = its level:
  Font of Magic, Font of Inspiration; or `into` "slot" by `costs`: Creating Spell Slots, only
  a spent slot comes back) and "metamagic" (`on` "cast", `Metamagic` block: `needs`,
  `cast_as`, `level_bonus`, `save_disadvantage`, `protect`, `reroll_damage`,
  `duration_mult`, `concentration_advantage`, `range_mult`, `retype`, `combines`); recover
  with `resource` (Sorcerous Restoration). `combat.act` / `sheet.cast` carry `metamagic`
  (feature ids) and `retype`; the client asks with `ui.choose` before aiming (only options
  that fit the spell and that the points cover). Quickened (bonus action), Twinned (one more
  target), Heightened (Disadvantage for the first target), Careful (allies succeed, no
  damage), Empowered (lowest dice rolled again, `rolls.empower`), Extended (durations × 2,
  Advantage on concentration saves while concentrating), Transmuted, Distant and Subtle
  (notes). Card options on a missed attack (`on` "miss": Seeking Spell rolls the d20 again,
  Peerless Skill adds the die; effects with `boost`): a hit then rolls the damage the attack
  would have dealt (`AttackResult.hit_parts`, `row.on_hit`, spell effects). `on` "hit_near"
  + `range_ft`: reactions of an enemy of the attacker within range (Cutting Words reduces the
  damage). `Trigger.on` "initiative" + `regain` / `up_to` (Superior Inspiration). Jack of
  All Trades: `Sheet.half_proficiency` from the class rules. Class choices with `counts` by
  level (Metamagic 2/4/6), `subclass`, `proficiency` (College of Lore: three skills).
  Quick build in two passes (subclass choices). Words of Creation spells always prepared.
  Importer: Subtle Spell lost its heading in the source (split off the option before).
  Not yet: Sorcery Incarnate's two options, Arcane Apotheosis, Careful/Heightened target
  choice (first target / allies), Distant's range in targeting, Countercharm, Magical
  Discoveries, Peerless Skill kept on a failure, Bardic Inspiration on ability checks from
  check cards, Font of Magic's created slots beyond the maximum.

- **Stage 5d (v0.8.0)**: Druid; stage 5 closed. Wild Shape, simplified: `Use.kind` "shape"
  with a `FormRule` (`forms`: creature types, highest Challenge Rating by Druid level 1/4,
  1/2, 1; Fly Speed from 8; `monsters.json` entries now carry `speeds`) and "unshape". The
  form lives on the sheet (`Sheet.form`: `rules5e/forms.py` `eligible` / `make` / `lay` /
  `restore` / `leave`); `normalize()` puts the character's own statistics back first
  (`Form.saved`: Strength, Dexterity, Constitution, size, AC, Speed, attacks, Multiattack)
  and lays the form over again last, so rebuilds keep it and hand-made sheets lose nothing.
  `derived.forms` lists the creatures allowed (feature id -> summaries); the client picks one
  with `ui.choose` (`combat.act.choice` up to 80 characters). Temporary hit points = Druid
  level; tokens take the form's size. An effect marked `form` on the token (`EffectDef.form`,
  `ends_if` incapacitated, `cant` cast) ends the shape whenever it ends (`_drop_effects` ->
  `_leave_form`, new mixin `server/shapes.py`). Modifiers with a `scale` variable of 0 whose
  kind only switches on or off (`effects.GATED`: cant, resist, condition immunity…) are left
  out: Beast Spells lifts "can't cast" at 18, Nature's Ward starts at 10. Primal Order
  (Magician: one more cantrip, + Wisdom to Arcana/Nature; Warden: Martial weapons), Elemental
  Fury (Potent Spellcasting or Primal Strike, one option per damage type, 2d8 at 15),
  Wild Companion (Find Familiar always prepared, free for a Wild Shape use), Wild
  Resurgence (`Use.if_empty` + `once` "turn": a slot into a use; a use into a level 1 slot,
  `Use.limit` = a once-per-Long-Rest resource), Archdruid (Evergreen Wild Shape: Initiative
  trigger; Nature Magician: uses into a slot). Circle of the Land: land as a class choice
  (`ALWAYS_SPELLS` keyed by the picked option too), Land's Aid (Constitution save, a Wild
  Shape use), Natural Recovery (slots like Arcane Recovery, once per Long Rest), Nature's
  Ward. Quick build tops up cantrips an option adds. Importer: Nature's Ward and Nature's
  Sanctuary texts were shifted in the source (`FEATURE_TEXTS`, subclass features fixed too).
  Not yet: known forms (any eligible beast), the beast's skills and senses, Land's Aid's
  healing, Natural Recovery's free Circle spell, Nature's Sanctuary, Improved Elemental
  Fury's Potent range, Wild Companion's Fey familiar, choosing Primal Strike's type per hit.

- **Stage 6a (v0.8.1)**: rules editor. Homebrew kinds `effect` and `feature` join item, spell
  and monster; a row keyed by an SRD key (spell, item, feature, preset effect) is the game's
  version of that entry, `hb-…` keys are new entries. `rules5e/defs.py`: the game's
  definitions in a `ContextVar` (`Defs`, `using`, `replace`), set by `GameServer.handle`
  around every message (`_refresh_defs` after each homebrew change). `FeatureDef` (name,
  text, use, resource, passive, extras) in `sheet.py`; `build.srd_feature` /
  `feature_def` / `spell_entry` read the class rules and the compendium through it;
  `effects.preset(key)` for `effect.apply`, old preset keys and cards. Saving or removing an
  override updates the sheets (`_refresh_sheets`: spells by `ref`, keeping id / prepared /
  source; built sheets with the feature rebuilt). Compendium search and get show the game's
  version (`_edited_results`, `edited`); spells added from the compendium keep `ref`.
  Messages `defs.schemas` (pydantic JSON schemas), `defs.list`, `defs.get` (data + SRD
  data), `defs.check` (errors by `loc`), `homebrew.save.update_sheets`, `homebrew.removed`.
  Client: `store.request()` (rid promise), `util/schema.ts` + recursive `SchemaField.svelte`
  (enums, numbers, texts, lists, maps, nested objects, optional fields, JSON fallback),
  `RulesEditor.svelte` (kinds, search, form, live check, JSON view, Save / Save as a copy /
  Back to the SRD / Delete), from the Homebrew tab and a spell's page; the effect dialog lists
  the game's effects. Not yet: readable preview, field labels and help (Italian too),
  homebrew features given to characters, conditions, existing inventory items.

- **Stage 6b (v0.8.2)**: readable summary and field help. `rules5e/describe.py`: a
  definition (spell, effect, feature, item) as whole sentences with named values (`L(...)`,
  lines with a `depth` for what a line contains: a spell's effects, a feature's passive),
  every modifier kind, trigger, use kind and level table; sent in the reader's language with
  `defs.entry.preview` and `defs.checked.preview` (live while editing). `rules5e/editor_docs.py`:
  field labels (`LABELS`), help texts (`HELP`, by `Model.field` or field) and value labels
  (`VALUES`, `field:value` when a value means something else in that field), written into the
  schemas by `annotate` (`title`, `description`, `x-labels`) for the reader's language;
  Italian in `i18n/it_editor.py`. Client: labels and ⓘ help from the schema, value labels in
  selects and chips, a "What it does" column in the rules editor. `FeatureDef.text` up to
  8000 characters (Wizard's Spellcasting). Tests: every SRD definition has a summary, every
  editor text has its Italian.

- **Stage 6c (v0.9.0)**: features given to characters, conditions edited; stage 6 closed.
  `Sheet.granted` (feature keys, homebrew `hb-…` or SRD) = the features the GM gave:
  `normalize()` makes their cards (source `granted`, a new feature's text on the card) on
  every sheet, built, hand-made or NPC; a player's sheet save keeps the GM's list.
  `FeatureDef.uses`/`uses_reset`: a feature's own uses without a class resource (resource
  with source `feature:<key>`, uses spent kept through rebuilds). `_refresh_sheets` also
  updates the sheets that were given the feature. Conditions: homebrew kind `condition`
  (SRD keys only, key and name fixed), `defs.conditions`, `conditions.current()` (the game's
  table, cached by the GM's data) used by every rule that read `CONDITIONS`; saving or
  removing one sends `conditions` to everyone (client speeds follow). Editor: Conditions
  tab, `defs.check.key`, summary `describe.condition`. Client: "＋ Give a feature" search and
  ✕ in the sheet's Features tab (GM), group "Given by the GM".

- **Stage 7a (v0.9.1)**: reactions on combat cards. `SpellDef.on` "hit_by" (Shield: cast
  when an attack hits the caster; its effects on the caster count against that attack) and
  "damaged" (Hellish Rebuke: cast at the creature within range that damaged the caster);
  `Use.on` "damaged", `Use.kind` "ac" (+ `formula` AC against the hit: a monster's Parry,
  `attack` filter melee). `_can_react` (alive, can take reactions, reaction free this
  round), `_damaged_options` added by `_hurt` (the dealer is `Capture.dealer`, now also set
  for pending saves and rows applied later), `_recheck_hit` (a hit whose total no longer
  reaches the raised AC becomes a miss, damage given back from `before`; a critical hit
  still hits), `_ward_spell`, `_damaged_option` (runs `combat.act` with the reaction inside
  the same action: a card of its own, one undo step). Importer: Parry reactions of 8 SRD
  monsters became features (`reaction_feature`), Shield and Hellish Rebuke data. Client: card
  buttons for reactions (⟲ for damage), `store.pendingReactions` derived from this turn's
  cards (survive a reload) in the prompt tray of the reacting token's player (GM: tokens no
  player controls), "Let it go" per tab. Not yet: Shield against Magic Missile, a reaction
  that removes effects a hit added.

- **Stage 7b (v0.9.2)**: Counterspell and Ready. `SpellDef.on` "cast_near": a spell card
  (not hidden) gets card-level `options` for the creatures hostile to the caster within the
  spell's range, alive, with the reaction free, able to cast and with a slot
  (`_cast_near_options`); `card.cast.cost` = what the casting spent. Used
  (`combat.option` routed by the card's options, `_counter_option` in the new mixin
  `server/reactions.py`): the caster makes the counter spell's save (Con) against the
  counterspeller's DC (+ `dc_bonus`), rolled at once; on a failure every event of the first
  card is merged out inside the counterspell's own action (damage, effects, concentration,
  the slot come back), then the action is spent again. The counterspeller's slot and
  reaction are spent, a card of its own shows the save; the first card gets `countered`
  {by, seq} and a note, and its seqs the counter event, so undoing either card works
  (undoing the counterspell puts the spell back: `countered` is inactive once its seq is
  undone). `_check_live`: a countered or undone card refuses saves, options, extra damage.
  Ready: standard action "ready" with `combat.act.ready` (attack or spell, slot) and
  `trigger`; the action is spent, the tracker entry gets `ready`; a readied spell (casting
  time action only) spends its slot and holds concentration. `combat.act.readied` releases
  it with the reaction (`_act_readied`: the attack, or the spell cast free; a lost
  concentration refuses it; a non-concentration spell lets the hold go); `_lapse_ready` in
  `_on_turn_start` drops it (a held spell's concentration ends). Importer: Counterspell
  `on` "cast_near". Client: card options in `pendingReactions` (index -1, "X casts Y"),
  card-level ⟲ buttons and "Countered by" in `CombatCard`, `store.startReady` (⚑ menu
  "Ready": `ui.choose` the attack or spell, the slot, `ui.ask` the trigger),
  `store.releaseReady` ("⏳ Use readied" in the action bar, targeting with `readied`).
- **Stage 7c (v0.10.0)**: reactions to other creatures' actions; stage 7 closed. `Use.on`
  "attacked_near" with `Use.kind` "disadvantage" (Protection-like: an enemy hits a creature
  other than the bearer within `range_ft`, 5 ft by default, of the bearer; the attack roll
  is made again with Disadvantage and the lower die counts, an attack rolled with Advantage
  becomes a straight roll (its first die), one already at Disadvantage does not change; a
  hit that now misses gives its damage back, a critical hit that no longer is one deals its
  damage rolled again from the plain parts: attack rows of critical hits keep `plain`,
  `crit_on`, `auto_crit`, from `AttackResult.crit_on/auto_crit` and `hit_parts`). `Use.kind`
  "strike" with `on` "ally_hit" (an enemy within `range_ft`, the bearer's reach by default,
  hits someone else: offered on that hit's row with `at`) or "disengage" (an enemy within
  that distance takes Disengage: card-level option on its Disengage card,
  `_disengage_options`): `_reaction_attack` in `server/reactions.py` makes the bearer's
  longest-reach melee attack at the creature with its reaction, on a card of its own; the
  feature's `targets` effects go on the creature if it hits (Halt). `_near_hit_options` now
  serves `hit_near`, `attacked_near`, `ally_hit` (`NEAR_HIT`). Shield against Magic Missile:
  modifier kind `ward` (no damage from the rolls of its filter, the filter sees the damaging
  spell; Shield's preset and spells.json copy have it for Magic Missile); `Capture.spell`
  (set by `_cast`, by `_roll_pending` and `apply_row` from `card.spell`) lets `_hurt` stop
  warded damage and offer `_ward_options` (spells `on` "hit_by" whose own effects ward the
  damaging spell, option `ward`: `_ward_spell` gives the damage back). Spells without an
  attack roll or a save now hurt their targets (Magic Missile: darts beyond the creatures
  picked go round them again; importer `upcast_targets` 1). Legendary Resistance against
  Counterspell: a failed counter save of a caster with LR left gets `lr` on the counter row
  and `counters` on the counter card; `combat.legendary_resistance` on it runs
  `_resist_counter` (the counterspell's event merged out, its slot and reaction spent again,
  `lr_used` + 1; `countered.resisted` = that seq, `_countered` and the client's
  `isCountered` honour it unless it is undone). Client: Disengage text in the prompt tray;
  pending saves of a countered card no longer show. e2e: the Ready step re-centres the view
  (the camera follows the turn), the area spell waits for the goblins' damage.
- **Stage 8a (v0.10.1)**: zones. `SpellDef.zone` = `ZoneDef` (`rules5e/zones.py`): `when`
  (cast / enter / turn_start / turn_end), `follows` (the area moves with the caster),
  `affects` (all / others / enemies), `once_per_turn`, `leave_ends`. Cast (`_cast`), a zone
  spell makes the caster's effect with a `Zone` (`_new_zone` in the new mixin
  `server/zones.py`: the area, where it was aimed, save + DC, damage parts with the caster's
  bonuses, the made effects, `spell` info, the player's colour, `hit` marks), ending with
  the spell's duration (`zones5e.rounds_of`) or its concentration, undone with the cast.
  Only with "cast" are the creatures in it affected at once (filtered by `affects`); the
  others get "no creature affected yet". Hooks: `_zone_turn` in `_on_turn_start` /
  `_on_turn_end` (the ended turn's key is passed from `_next_turn`, since the order has
  already moved on); `_zone_moves` after every `obj.update` (`zones5e.samples` along the
  path and waypoints every half cell, `entered`: outside first, inside later; a following
  zone whose caster moves checks every other token against the moving area). `_zone_hit` =
  one card per creature (its own event, card undo), the spell's save rows (`_save_rows`,
  players roll their own) or damage + effects, `Capture.spell`/`dealer` set, the creature
  marked with the turn key. `leave_ends`: the effects made get `Effect.zone_of`, dropped
  when the creature is out of the area after a move (Web: Restrained while in the webs).
  SRD data (`SPELL_FIXES`, spells.json patched in place): Spirit Guardians (follows,
  enemies), Moonbeam (5-ft cylinder), Flaming Sphere (end of turn within 5 ft), Web
  (Restrained, enter / turn start, bogus damage removed), Black Tentacles, Cloudkill,
  Insect Plague, Incendiary Cloud. Editor labels/help/values and summary lines with
  Italian. Client: `Effect.zone`/`zone_of`, `SheetSpell.zone` in protocol.ts; `Engine`
  draws the zones (container `zones` between the grid and the tokens) from the tokens'
  effects, following ones redrawn when their caster's view moves (dragging too).
- **Stage 8b (v0.10.2)**: zones II. `ZoneDef` gains `move_ft` + `move_cost` (action /
  bonus / free: the caster moves the area on its turns, message `zone.move` →
  `on_zone_move` in `server/zones.py`, an undoable action; players only within `move_ft`
  and not for zones that follow, the GM anywhere), `rams` (moved into a creature it stops
  there and affects it: Flaming Sphere), `drift_ft` (`_zone_drift` in `_on_turn_start`:
  the area moves that far away from its caster, Cloudkill, Incendiary Cloud). Both go
  through `_shift_zone`: the creatures the moving area reaches are affected (`enter`), the
  effects that end on leaving it end (`_zone_leavers`, shared with `_zone_moves`). `when`
  "move" + `every_ft`: damage for every `every_ft` feet travelled into or within the area
  (`zones5e.feet_inside`, `times_for`; `_zone_hit(times=)` rolls the damage that many
  times: Spike Growth, not once per turn). `ZoneDef.inside` (modifiers): what the creatures
  it affects have while in the area, added by `_zone_inside` in `_modded` (Spirit
  Guardians: new modifier kind `speed_mult`, Speed × value %; Silence: Deafened, Immunity
  to Thunder, can't cast). Zones with an empty `when` are only shown (Darkness, Fog Cloud:
  what they hide waits for vision). Editor labels/help/values and summary lines with
  Italian. Client: `store.zoneModifiers` (speed in the ActionBar and the tracker),
  `dispositionOf`/`zoneAffects` mirrors, `movableZones` → «✥ Move …» in the `ActionBar`,
  `startZoneMove` = target mode with the zone's area and `zoneMove` (range ring around
  the zone; a click moves it at once).
- **Stage 8c (v0.11.0)**: zones III, stage 8 closed. `EffectDef.ends_on` "bearer"
  (`Ending.bearer`: `of` becomes each target in `_add_effect`, and "end" endings on the
  bearer's own turn are not pushed one turn on: the current turn counts; Stinking Cloud,
  Poisoned and `cant` actions / bonus actions until the end of the turn it starts in the
  cloud). `EffectDef.statuses`: conditions given as token statuses that stay after the
  effect (minus condition immunities), and `drops_concentration`: the bearer loses its
  concentration; an effect with nothing else (`Effect.lasting` false) is not kept on the
  token (Grease: Prone when it appears, on entering, at the end of a turn there; Sleet
  Storm: Prone and lost concentration on entering or starting a turn there). Card rows'
  `added` come from `effects5e.gives` (conditions + statuses). `ZoneDef.affects`
  "chosen" + `Zone.spared` (token ids): at the cast the caster and the tokens on its side
  (`_default_spared`), changed with `zone.spare` (`on_zone_spare`, undoable, caster's
  controller or GM): Spirit Guardians. Editor labels/help/values and summary lines with
  Italian. Client: `zoneAffects` mirror, `ui.pick` (checkbox prompt in `ConfirmHost`),
  `store.sparingZones`/`spareZone`, «🛡 … spared» in the `ActionBar`.

Stage 9a (monster riders and traits): `Attack.effects` = `Apply` list (now also on
monster attacks): on a hit (`_attack_effects` in `_resolve_attacks`) or on a failed save
(`save["effects"]` of `_act_save_attack`) the target gets the effects, source = the
monster (Grappled's `other: source` works). `Apply.max_size` (`_fits`): only targets of
that size or smaller. The importer reads the riders from the SRD text (`riders()` in
`scripts/import_srd.py`: "has the X condition", "(escape DC N)", "until the start/end of
the X's next turn", "until the end of its next turn" = bearer, "for 1 minute", "While
Grappled…" merged, repeat saves; Prone as a lasting status; charges, swallows, saves after
the hit and staged roars left to the GM): 99 attacks, monsters.json patched in place.
Traits as data: `rules5e/monster_rules.py` (`trait_key` = `monster-<slug>`, `TRAITS`:
Magic Resistance, Pack Tactics, Evasion; `passive(name)` = the game's homebrew of the key
or the SRD's), read by `sheet.passive_effects` for features with source "monster"; every
trait name of the compendium is a feature (`compendium._traits`, sub "Monster trait")
the GM can edit in the rules editor. Filters `magical` (saves get the spell's `Roll`
fields: `_roll_save(..., spell=)` from `card.spell`, smites, `spell.saves`, Counterspell)
and `ally_near` (set before the d20 in `resolve.attack`). Editor labels/help/values and
summary lines with Italian.

Stage 9b (legendary actions): every legendary action of the SRD is a button. `Attack.kind`
gains "spell" (`spell` = compendium key, `spell_level`; `_act_attack_spell` casts it with
`_cast(free=True, spend_as=cost, warnings=, title=)`: no slot, the action's DC/ability if
the text gives them, else the creature's spellcasting) and "other" (`_act_other`: the cost
is spent, the card shows the text for the GM: Deathly Teleport, Weight of Years).
`Attack.once` = "can't take this action again until the start of its next turn" (monster
state `npc.once`, warned not refused, cleared in `_npc_turn_start`). Saves without damage
whose conditions the importer reads (Blinding Gaze, Toxic Ink) are save actions.
`Spellcasting.dc`/`attack` = fixed values from the stat block (`spell_dc`/`spell_attack`
read them first); `legendary_resistance_lair` ("3/Day, or 4/Day in Lair", used when the
token's lair switch is on; `legendary_resistance` up to 6 for the Tarrasque). Importer:
"makes one Claw or Tail attack" = one button each, "uses Lightning Strike" = a copy of
that action, "casts Command (level 2 version)" / "uses Spellcasting to cast Fear" = a
spell action with the spell's area and range, the rest = text; every Spellcasting action
gives the monster's ability, DC and to-hit (47 monsters). Client: `store.startAttack`
acts at once for "other" and aims spells (none allowed); the GM's tray hides actions used
until the next turn; ✦ / ✎ glyphs and "once until its next turn" in the action bar, stat
block and Edit mode (kind, spell key, level, once).

Stage 9c (spellcasting monsters): a monster's spells are ordinary sheet spells with
`Spell.per_day` (0 = at will, N = N per day; None = slots as before), `cast_level`
("level 5 version") and `cost` (a Bonus Action Divine Aid casting Bless). `_cast` spends
no slot for them: `_spend_slot(..., caster)` counts a use on that token (`npc.uses`, each
token its own; warned past the limit, never refused) and returns the warnings for the card;
`_spell_slots(obj, sheet, spell)` replaces `_free_slots` wherever a reaction is offered
(Shield, Counterspell, Hellish Rebuke, smites, wards), so Protective Magic works with no
change to the reaction code. A Long Rest clears the uses of every token of that NPC. The
compendium stores references only (`{id, ref, per_day, cast_level?, cost?}`, `id` =
`S-<spell>`); `build.expand_spells` fills in the game's definition when the monster joins
the journal (`_monster_character`). Importer `monster_spells`: the "At Will:" / "N/Day
Each:" lists of any action and the actions that cast a few named spells ("casts Counterspell
or Shield", "casts Bless, Healing Word, or Sanctuary"), with X/Day from the action's usage
and its cost (63 monsters, 354 spells); `spellcasting()` falls back on the first action
with its own spellcasting ability (Imp, Drider). Client: ✦ Spells shows "at will" or
"left/max per day" with pips, the level it is cast at, its cost. Left to the GM: "replace
one attack with a use of Spellcasting" inside a Multiattack, "casts Fireball twice".

Stage 9d (auras and turn traits): `EffectDef.emanation` = `Emanation` (`rules5e/zones.py`,
a `ZoneDef` with `size_ft`, save, DC, damage, `conditions` until the start of the
creature's next turn, `immune_on_save` / `immune_for`). The aura is not stored as a zone:
`server/zones.py` `_aura_zones` makes it each time from the token's effects and its
passive features (a quick look at the raw sheet first, `_may_emanate`), skipping a dead
holder and the effect's `unless` / `bloodied`; its zone has `aura`, `immune_key`
("token:effect") and `saved_effects` (the immunity effect, `Effect.zone_immune`, given on a
successful save: `save.saved_effects` in `_resolve_save_row`). What it remembers (who it
hit this turn) lives on the token (`npc.zones`), written by `_put_zone` (which also writes
spell zones); lookups go through `_held_zones` / `_zone_effect`. New `when` values
"source_turn_start" / "source_turn_end" = everyone in the area at the start / end of the
holder's own turn (`_zone_source_turn`, one card: Fire Aura). Auras can't be moved and are
not drawn on the map yet. `Trigger.unless_hurt` (damage types taken since the bearer's last
turn: `damage.Outcome.types`, kept in `npc.took` by `_write_health`, cleared in
`_npc_turn_start`), `needs_hp`, `revive` (heals from 0 HP, dead removed; a creature that
may still revive is not skipped as defeated, `_may_revive`; failing at 0 HP sets
`npc.no_revive`). Passive features' triggers now fire too (`_own_effects`, never ended).
Modifier kind "undying" (`_undying` before the health is written and before the hand
damage card's text: save DC value + damage, `types` that bypass it, "critical" = a
critical hit). `EffectDef.bloodied` (works at half HP or fewer, `_bloodied` without
`_health` to avoid recursion). Escape: `EffectDef.escape_dc` (importer riders: 36 attacks;
the Grapple action sets 8 + Str + PB), standard action "escape" = the better of Athletics
and Acrobatics against the highest DC, a success drops what holds the creature
(`_holds`/`_escape`); ⚑ Actions shows 🔓 Escape only while grappled. Importer
`trait_passive` (18 traits: Fire/Heat Aura, Stench, Fear Aura, Regeneration, Undead
Fortitude, Bloodied Fury/Frenzy, Aura of Authority) writes the feature's `passive`;
`passive_effects` order for monster traits = the game's homebrew of the key, the stat
block's own passive, the SRD `TRAITS`. Fix: the round head is now remembered the first
time it is computed (tied initiatives without `combat.begin` never started a new round).
Left to the GM: Death Burst, Berserk, Loathsome Limbs, Multiple Heads, Gibbering, Mucus
Cloud, Vile Appearance, Adhesive's disadvantage, sunlight and running water.

Stage 10a (spell audit, cantrips): `SpellDef.automation` ("full" / "partial" / "manual" /
"narrative"; "" = not audited) and `SpellDef.by_hand` (shown on the spell card, "✋ By
hand: …", and on the compendium page; badges ● ◐ ○ ¶ in the compendium results, summary
field `automation`). Audit data in `scripts/srd_spells.py` (`SPELL_AUDIT`, `AUDITED_LEVELS`),
merged by the importer after `SPELL_FIXES` and applied in place by
`scripts/apply_spell_audit.py`; `scripts/spell_audit.py` writes `docs/design/spell-audit.md`
(per level: classification, the editor's summary, what is left). `tests/test_spell_audit.py`:
every audited spell classified, partial/manual ones say what is left, full/partial ones have
a check in `CHECKS` (cast at a goblin, expect damage / effects / Stable), the compendium
equals the audit, and every one of the 339 SRD spells casts without an error (smoke test).
New blocks: `Choose.kind` "skill" (Guidance; `i18n.skill_name`), modifier `reduce` (value +
dice off damage of `types` before resistances, `once` "turn": Resistance 2024,
`_reduced` in `_hurt`), `cant` "heal" (`Defenses.no_heal`, healing refused with a note;
Chill Touch) and "opportunity" (no prompt: Shocking Grasp), `Modifier.spent` (the first
attack roll it changes ends its effect, the attacker's or with `against` the target's:
`_use_up` after every attack roll; Vicious Mockery), `SpellDef.damage_choice` (the client
asks the type in `pickMetamagic`, sent as `retype`; Sorcerous Burst), `heal` "stable"
(`_stabilize`: Spare the Dying). Data fixes: Vicious Mockery is a save (not an attack),
Guidance and Resistance no longer deal their 1d4 as damage, Produce Flame hurls at 60 ft,
the Guidance and Resistance presets follow the 2024 rules. Cantrips: 13 full, 2 partial
(Produce Flame, Sorcerous Burst's cap on extra d8s), 2 manual (Shillelagh, True Strike), 10
narrative.

Stage 10b (level 1 spells): 57 spells, 21 full, 17 partial, 5 manual, 14 narrative. New
blocks: modifier `ac_base` (without body armor the base AC becomes value + the bearer's
Dexterity modifier if higher; a shield and AC bonuses still add: `inventory.bare(sheet)` =
(Dex, shield and item bonuses) or None when armored, passed to `armor_class` by
`resolve.target_ac` and the sheet attack; Mage Armor), `Filter.creature_types` + `Roll.other_type`
(the other creature's type: the target for the attacker's own modifiers, the attacker for
modifiers against the bearer; Protection from Evil and Good), effect variable `spell` (the
spellcasting ability modifier, in `class_levels`: Heroism's temporary hit points each turn).
Data fixes: Bane, Bless, Faerie Fire, Protection from Evil and Good and Sanctuary were
marked as spell attacks (Bane and Bless dealt their d4 as damage), Sanctuary and Ice Knife
had a save on the target, Chromatic Orb had no damage type (now chosen), Entangle had no
area, self-range spells without a range (Burning Hands, Color Spray, Thunderwave, Divine
Favor, False Life, Expeditious Retreat), False Life +5 per slot level, Heroism no longer heals
on cast. Effects added: Color Spray (Blinded), Guiding Bolt (next attack with Advantage,
spent), Ray of Sickness (Poisoned), Charm Person / Animal Friendship (Charmed), Entangle
(Restrained), Hideous Laughter (Prone status, Incapacitated, Wisdom save each turn end),
Sleep (Incapacitated until the end of its next turn), Longstrider, Mage Armor, Heroism,
Faerie Fire (no benefit from Invisible), Sanctuary (marker). `CHECKS` gained "status",
"save", "heal", "temp", "smite" and "elsewhere" (reactions tested in their own files).

Stage 10c (level 2 spells): 57 spells, 8 full, 26 partial, 7 manual, 16 narrative. New
blocks: `Choose.kind` "condition" (the caster picks the condition among `options`, the
`chosen` condition modifier gets it; client `pickChoice` with `statusLabel`:
Blindness/Deafness), `EffectDef.broken_by` / `Effect.broken_by` ("attack", "cast",
"damage": the bearer makes an attack roll, casts a spell or deals damage; "harmed": it takes
damage from the effect's creator or a creature on the creator's side; `_break_effects` in
`combat.py`, called after every attack roll (weapon and spell), at the end of `_cast` for
the effects the caster had before casting, and in `_hurt`; the card row says "… ends":
Invisibility, Suggestion, and now Charm Person, Animal Friendship, Sanctuary),
`SpellDef.cures` + `cure_limit` (conditions ended on the targets, the first `cure_limit` of
the list the target has; `_cure(limit=)`: Lesser Restoration, Protection from Poison),
`SpellDef.rays` (each target one ray, the rays left over strike the chosen creatures again,
one attack roll each: Scorching Ray, Eldritch Blast), auras on token effects too, not only
on sheet passives (`_auras`: Pass without Trace reaches allies within 30 ft). Data fixes:
Invisibility, Blur, Magic Weapon, Mirror Image were spell attacks; Heat Metal and Ray of
Enfeeblement rolled an attack; Phantasmal Force and Dragon's Breath dealt damage on the cast
(Dragon's Breath now manual), Alter Self dealt 1d6, Flame Blade had no reach, Gust of Wind
and Pass without Trace start from the caster. Effects added: Acid Arrow (2d4 at the end of
the target's next turn, +1d4 per slot: variable `slot`), Barkskin (AC 17 minimum),
Blindness/Deafness, Blur, Enhance Ability, Enthrall (−10 Perception), Magic Weapon (+1, +2
from a level 3 slot, +3 from 6), Protection from Poison (resistance), Ray of Enfeeblement
(Disadvantage on Strength d20 tests, repeat save; on a success the next attack roll with
Disadvantage), Suggestion (Charmed), Warding Bond (+1 AC and saves, resistance to all
damage). Aid stays manual (a higher Hit Point maximum would need the sheet's maximum to
move with an effect). `CHECKS` gained "cure".

Stage 10d (level 3 spells): 42 spells, 6 full, 17 partial, 5 manual, 14 narrative. New
blocks: `Break` "hurt" (any damage taken ends the effect: Hypnotic Pattern, Charmed +
Incapacitated + Speed 0), `EffectDef.then` / `Effect.then` (key of a preset effect the bearer
gets when this one ends, however it ends: `_then_effects` called by `_drop_effects` and
`_tick_effects`; Haste: preset `lethargy`, Incapacitated and Speed 0 until the end of the
bearer's next turn), `Effect.spell_level` (set by `_made` from the slot in `levels`) +
`SpellDef.dispels` "spells" (`_dispel`: effects of the slot's level or lower end, a check
with the caster's spellcasting ability against DC 10 + level for each higher one; a spell
kept by concentration ends at its source, the caster stops concentrating: Dispel Magic) or
"curses" (`EffectDef.curse`: Remove Curse ends Bestow Curse), `SpellDef.heal` "revive" (a dead
creature comes back with the dice's hit points, 1 without dice: Revivify, `_revive`),
`SpellDef.drain` (% of the damage dealt healed to the caster: Vampiric Touch 50, `_heal_row`),
`heal_max` with `against` (the healed creature's modifier: every heal on it gives the dice's
maximum, Beacon of Hope), `Filter.death` + `Roll.death` (death saves read the token's
modifiers: Advantage from Beacon of Hope, Bless's d4; `damage.death_save(health, natural,
total)`: 10+ on the total succeeds, a natural 1 still counts twice). `Modifier.value` now
±300 (Haste: `speed_mult` 200). Presets haste (Speed doubled, then Lethargy) and slow (only
Dexterity saves −2, Speed halved, no reactions) corrected. Data fixes: Beacon of Hope had a
save and healed, Bestow Curse was a spell attack dealing 1d8, Blink and Meld into Stone dealt
damage, Conjure Animals saved with Strength (now a moving zone, Dexterity, enemies), Gaseous
Form had a save, Haste a Dexterity save, Magic Circle an attack and a save, Mass Healing Word
didn't heal, Vampiric Touch had range Self. Effects added: Beacon of Hope, Bestow Curse
(Disadvantage on the chosen ability's checks and saves), Fear (Frightened), Fly (marker),
Gaseous Form, Haste, Hypnotic Pattern, Protection from Energy (chosen resistance), Slow.

Stage 10e (levels 4 and 5): 72 spells. Level 4: 6 full, 17 partial, 3 manual, 8 narrative;
level 5: 4 full, 13 partial, 7 manual, 14 narrative. New blocks: modifier `survive` (damage
that drops the bearer to 0 hit points leaves it at 1 and the effect ends: Death Ward;
`_undying` now runs on any drop to 0, `_stay_up`), modifier `thorns` (a creature that hits
the bearer with an attack roll of the filter takes value + dice damage of the first type:
`_thorns` after every hit, weapon and spell; Fire Shield: melee, within 5 feet),
`Modifier.unchosen` (the options not picked fill the types: Fire Shield resists the chosen
type, its flames deal the other), `Trigger.on` "hurt" (fired by `_hurt` when the bearer takes
damage: Dominate Beast and Dominate Person repeat the save), `EffectDef.wanes` /
`Effect.wanes` (each Long Rest moves the modifiers' values 1 toward 0, at 0 the effect ends:
`_wane_effects` in `on_sheet_rest`; Raise Dead's −4 to D20 Tests), `DamagePart.upcast` +
`formula_at` (Flame Strike's Radiant grows with the slot too). Test scene: the caster's
level is the first with slots of the spell's level (`caster_level`). Data fixes: Freedom of
Movement had a Constitution save, 10d6 Cold and a 60-foot sphere; Fire Shield, Phantasmal
Killer, Dispel Evil and Good and Mislead were spell attacks; Confusion dealt 1d10; Conjure
Minor Elementals dealt its 2d8 on the cast; Polymorph gave temporary hit points; Aura of Life
healed; Arcane Hand had no attack; Dimension Door, Dream, Geas, Contact Other Plane and
Reincarnate dealt damage on the cast; narrative spells lost their saves. Zones added:
Conjure Woodland Beings (follows the caster, enemies), Faithful Hound (start of the caster's
turns, moved with an action), Guardian of Faith (20 Radiant, enemies), Wall of Fire (a
10-foot-wide line), Conjure Elemental (Restrained, repeat save with damage). Effects added:
Aura of Life (Necrotic resistance aura), Banishment (Incapacitated), Charm Monster,
Compulsion, Confusion (no Bonus Actions or Reactions), Conjure Minor Elementals (chosen
extra d8s), Death Ward, Dominate Beast/Person, Fire Shield, Freedom of Movement, Greater
Invisibility, Phantasmal Killer, Polymorph (can't cast), Resilient Sphere, Stoneskin,
Vitriolic Sphere, Contagion, Dispel Evil and Good, Geas, Hold Monster, Mislead, Modify
Memory, Raise Dead, Telekinesis. Ice Storm and Flame Strike deal both damage types.

Stage 10f (levels 6 to 9): 84 spells; stage 10 closed, all 339 SRD spells classified.
Level 6: 3 full, 14 partial, 6 manual, 8 narrative; level 7: 1/7/6/6; level 8: 3/5/6/3;
level 9: 4/5/5/2. New blocks: `SpellDef.by_hp` = `HpTier` list (`hp`, `kill`, `effects`):
by the target's current hit points, after a failed save if the spell has one, the first
tier it fits replaces the spell's damage and effects on it (`_tier_of`, `_apply_tier`; in
`_cast` before the branches for spells without a save, in `_resolve_save_row` on a failure
via `save["tiers"]`): Power Word Kill (dies at 100 or fewer, else 12d12), Power Word Stun
(Stunned with a repeated save at 150 or fewer, else Speed 0 until the start of the caster's
turn), Divine Word (four tiers); `damage.kill(out, why)` kills whatever the hit points.
`SpellDef.lethal` (`card["lethal"]` → `Capture.lethal`, read by `_hurt`: damage that drops
the creature to 0 kills it, a player character too; Death Ward still keeps it at 1:
Disintegrate). `SpellDef.heal_full` (Power Word Heal regains all hit points; with "revive"
the dead come back with all of them: Resurrection, True Resurrection). Spells can now give
effects `to: "saved"` (`save["saved_effects"]`: Flesh to Stone's Speed 0 on a success). Test
casters above level 5 are never warlocks (Mystic Arcanum has no slots). Data fixes:
Disintegrate had no upcast; Heal and Power Word Heal didn't heal; Heroes' Feast dealt 2d10
Poison; Irresistible Dance, Holy Aura and Foresight were spell attacks; Wall of Ice dealt
Fire with a 1d6 upcast; Power Word Stun saved on the cast; manual spells (Prismatic Spray,
Prismatic Wall, Tsunami, Wish, Time Stop…) lost their saves and damage. Zones added: Blade
Barrier and Wall of Thorns (lines), Conjure Celestial (Searing Light on enemies, moved 30
feet for free), Earthquake (Prone and concentration broken when cast and at the end of each
of the caster's turns). Effects added: Conjure Fey, Eyebite (chosen condition), Flesh to
Stone, Heroes' Feast, Irresistible Dance, Mass Suggestion, Sunbeam, Wind Walk, Regenerate
(1 HP at the start of each turn), Resurrection (−4 that wanes), Befuddlement, Dominate
Monster, Holy Aura (aura), Mind Blank, Sunburst, Foresight, Storm of Vengeance, True
Polymorph, Weird (5d10 on each failed repeat save). Chain Lightning 4 targets, Meteor Swarm
also 20d6 Bludgeoning, Mass Heal ends Blinded, Deafened, Poisoned (its 700 HP by hand).
Still waiting for a maximum hit points block: Aid, Heroes' Feast's 2d10, Harm's reduction.

Stage 11a (hit point maximum, item blocks, audit of weapons, armor and gear). **Hit point
maximum**: `EffectDef.hp_max` (a formula with the effect's variables) is rolled per target by
`_add_effect` into `Effect.hp_gained` (never below a maximum of 1); `_set_props` compares
the effects' `hp_gained` before and after any props change: a monster's `bar1` moves at once,
a player character's sheet through `_move_max` (`HitPoints.bonus`, added again by the
rebuild of a built character). Only a rise that comes adds current hit points (`rise`), so
removing Harm gives the maximum back without healing. Aid (+5 per slot level above 1, full),
Heroes' Feast (2d10), Harm (`SpellDef.lowers_max` → `card["lowers_max"]` →
`Capture.lowers_max`: in `_hurt`, damage on a failed save leaves an effect "Harm (max HP)"
with a negative `hp_max`, without source so it stacks; full). **Items**: `Item.passive`
(EffectDef while worn or wielded, attuned if needed; `choice` fills its `choose`),
`Item.extra_damage` and `Item.effects` copied into the weapon's attack, `automation`,
`by_hand`; `sheet.item_effects()` (in `passive_effects`, so `_modded` reads them) also turns
`bonus_save` into a save bonus (it was stored but never applied) and worn armor's
`stealth_dis` into Disadvantage on Stealth. `ability_set` (Gauntlets of Ogre Power) and a
fixed `hp_max` on an item passive (Berserker Axe: 1 per level) are applied by the rebuild of
a built character (`ability_floors`, `item_hp`). New blocks: modifier `no_crit` (Adamantine
Armor, in `resolve.attack`), `ability_set`, `Filter.items` + `Roll.item` (the attack's item
key: Flame Tongue's flames are an item `use` giving the wielder an effect with +2d6 Fire for
that item only), `ac_bonus` with a filter counts only against a matching attack
(`target_ac(..., roll)`: Arrow-Catching Shield +2 against ranged attacks),
`DamagePart.on20` and `damage_parts(sheet, attack, vs, natural)` (parts against creature
types and on a 20 now work for attacks too: Dragon Slayer, Holy Avenger, Sword of
Sharpness). Item homebrew now refreshes the sheets' copies (`ITEM_RULES`). Audit:
`scripts/srd_items.py` (`ITEM_AUDIT` by key, `ITEM_FAMILIES`/`ITEM_SUFFIXES` for the weapon
families, `like` copies a base item's weapon or armor, `armor_patch` for Mithral, defaults:
plain weapons and armor full, gear narrative), `apply_item_audit.py` (in place; also used
by the importer; duplicate keys keep the entry with bases), report
`docs/design/item-audit.md` (`item_audit.py`). Weapons 157: 110 full, 37 partial, 10 manual;
armor and shields 48: 26/19/3 (full/partial/manual); ammunition 22: 17 manual, 5
narrative; thrown flasks 5 partial (Acid, Alchemist's Fire, Holy Water, Net as item uses with
a Dexterity save); gear, tools and plain focuses 133 (6 manual, 127 narrative). Client:
badges ● ◐ ○ ¶ in the inventory and its search, «✋ By hand» and the passive's choice in the
item details.

Stage 11b (wondrous items): 162 items, 37 full, 43 partial, 42 manual, 40 narrative (data in
`scripts/srd_wondrous.py`, merged into `ITEM_AUDIT`). **Spells from items**: `Item.spells` =
`ItemSpell` (`spell`, `level`, `charges`, `upcast`, `dc`, `attack`, `cost`); `build.item_powers`
(end of `_normalize`, on every save) writes the active items' spells into the sheet as
`Spell` with `item` = the item id, `item_charges`, `item_upcast`, `item_dc`, `item_attack`, so
casting, aiming, areas and cards are the spell's own. `_cast` spends the item's charges
(`_spend_charges`: one more per level above the base with `item_upcast`) instead of a slot and
casts with `_item_casting` (the item's DC and attack bonus, else the wielder's, else 8 + PB
and PB); `_spell_slots` offers an item's reaction spell with its charges (Cube of Force:
Shield). **Item reactions**: an active item whose `use` has `on` becomes a feature with
`source` "item" (`resource_id` = the item id): `_has_uses`/`_spend_feature` count the item's
charges; `_save_options` now filters on `use.attack` against the save (with the spell's
fields: the Scarab's Necromancy), leaves out reaction uses without a reaction, and spends it.
`Use.kind` "succeed" (the failed save succeeds: Ring of Evasion, Scarab of Protection); an
item use spends `amount` charges. Gloves of Missile Snaring reuse "reduce" on "hit_by". New
modifiers: `ability_bonus` (+value up to 20, only on scores the rebuild computes: Belt of
Dwarvenkind), `speed_min` (rebuild: Boots of Striding and Springing), `d20_min` (death saves:
Periapt of Wound Closure; `mods5e.d20_min`). `Item.unarmored` (passive only without armor
and shield: Bracers of Defense). `EffectDef.off_when_hurt` (`_modded` drops it once
`npc.took` is set, until the bearer's next turn: Cloak of Displacement; untyped damage is
now remembered as "untyped"). Uses as data: Ring of Invisibility, Dust of Disappearance,
Dust of Sneezing and Choking, Bead of Force, Bag of Beans, Horn of Blasting, Pipes of
Haunting, Gem of Brightness, Rope of Entanglement, Decanter's geyser, Robe of Scintillating
Colors, Pearl of Power, Periapt of Health, Boots of Speed. Summons (elemental bowls,
figurines, Bag of Tricks…) are manual. Client: item spells in the action bar (charges pips)
and in the Spells tab (◈ charges left), the level for extra charges asked by `startSpell`,
features "From items".

Stage 11c (wands, staffs, rods, potions, oils, scrolls, magic ammunition, rests): every SRD
item is now classified (585). Wands, staffs and rods 33 (9 full, 16 partial, 3 manual, 5
narrative), potions, oils and scrolls 26 (8/8/4/6), data in `scripts/srd_magic.py` (merged
into `ITEM_AUDIT`; `AUDITED_KINDS` now every kind). **Charges**: `Charges.destroy_on` and
`lucky` (the d20 of the last charge: `inventory.last_charge`, rolled by `_last_charge` in
`_spend_charges` and in `_act_use`; destroyed = the item leaves the sheet, a warning on the
card), `ItemSpell.max_charges` → `Spell.item_max` (Wand of Fireballs: no more than 3 charges,
the client offers only those levels). **Consumables that cast**: `Item.consumed` (one of the
stack per casting: Potion of Animal Friendship) and `Item.scroll` (Spell Scroll: its spell
picked in the item details from a compendium search, renamed "Spell Scroll (X)"; DC and
attack by level from `inventory.SCROLL_NUMBERS` written by `item_powers` into `item_dc`/
`item_attack`, `Spell.item_scroll`; `_read_scroll`: a reader whose highest castable level
(`inventory.highest_castable`, −1 without Spellcasting) is below the spell's makes a check
with the spellcasting ability against 10 + level, a failure loses the scroll with a card).
Carried potions and scrolls offer their spells without being equipped. After any inventory
change from play (used up, destroyed, shot) the sheet is normalized again (`_rebuilt`), so
the spells and attacks of a gone item disappear. **Potions as data**: `Use` kind "effect"/
"temp"/"damage" on the drinker with inline effects without concentration (Speed, Heroism =
10 temporary HP + Bless, Invisibility broken by attack/cast/damage, Resistance with the type
chosen, Growth/Diminution, Gaseous Form, Poison 4d6); Giant Strength, Antitoxin, Philter of
Love, oils of Etherealness by hand. **Magic ammunition**: equipped ammunition with bonuses
(`inventory.magic_ammo`) gives each weapon with the Ammunition property one more attack
(`inventory.shot`: its bonuses added, `Attack.ammo`); `_spend_ammo` in `_resolve_attacks` uses
one up per attack. **Rests in one place**: `rules5e/rest.py` (`short_rest`, `long_rest(data,
roll)`), used by `on_sheet_rest`. Wand of Paralysis and Mace of Terror as item uses with a
save and a repeating condition, Rod of Rulership (Charmed 8 hours, broken when harmed),
Trident of Fish Command (Dominate Beast). Rod of Alertness lost its wrong +1 AC/saves
(that is the planted aura). Report `docs/design/item-audit.md` regrouped (thrown flasks;
potions, oils and scrolls; wands, staffs and rods).

**Stage 12a (auras on the map, v0.14.1).** The map draws every working aura as a ring
around its token: those that harm (a monster's `emanation`, Fire Aura, Stench) in rose and
those that help allies (`Effect.aura`, Aura of Protection, Pass without Trace) in mint. The
client never sees sheet passives, so the server sends them: `_sync_auras` (ZonesMixin, a
no-op in `ServerBase`) runs after every locked message and sends each connection
`{type: "auras", page_id, auras: [{id, token_id, name, size_ft, kind}]}` only when its list
changed (`Connection.auras` = page id + payload), for the tokens it sees (`_can_see`: GM
layer and fog). `_token_auras` = `_aura_zones` (harm) + `_auras_of` (help, the bearer's
working auras, split out of `_auras`), none once dead. Option `show_auras` (Visibility):
all / gm / off. Client: `store.auras` (cleared on a page snapshot), event `auras`,
`Engine.drawZones` draws them as emanations that follow the token while it is dragged
(`canvasColors.auraHarm`/`auraHelp`).

## Stages

| # | Stage | Content |
|---|-------|---------|
| 0 | Fixes | Mode banner covering the HUD text; broken "edit damage" button on combat cards; Rage resistance not applied (proposed damage in GM-approval mode ignores defenses; check the whole path). |
| 1 | Modifier model ✅ | `Modifier` + `Trigger` in `rules5e/`, upgrade of old effects, resolve/damage/rolls read only modifiers. Same behaviour, tested. |
| 2 | Spell and feature definitions ✅ | `SpellDef`/`FeatureDef` from the SRD data, per-slot scaling, effects on targets/caster, resource costs. Cones and lines back (toolbar area tool and spell areas: casting a spell shows its shape to aim). |
| 3 | Conditions and attack context ✅ | All 2024 conditions fully automatic (prone, grappled, restrained, invisible, unconscious auto-crit in 5 ft, exhaustion −2 per level…), cover, long range, ranged in melee. |
| 4 | Class features I ✅ (4a Barbarian, Fighter; 4b Rogue, Monk) | Barbarian (Rage full incl. end rules, Reckless Attack, Danger Sense), Fighter (Second Wind, Action Surge, Indomitable), Rogue (Sneak Attack once per turn, Cunning Action, Uncanny Dodge, Evasion), Monk (Focus, Flurry, Deflect, Stunning Strike). |
| 5 | Class features II ✅ (5a Paladin, Ranger ✅; 5b Warlock, Cleric, Wizard ✅; 5c Sorcerer, Bard ✅; 5d Druid ✅) | Paladin (Divine Smite, Lay on Hands, Aura of Protection), Ranger (Hunter's Mark), Cleric (Channel Divinity), Warlock (Hex, invocations), Sorcerer (Metamagic), Wizard (Arcane Recovery), Bard (Inspiration), Druid (Wild Shape, simplified). |
| 6 | GM editor ✅ (6a editor; 6b summary and help; 6c features to characters, conditions) | Edit/clone/create spells, features, effects (homebrew overrides per game) with every field; preview. |
| 7 | Reactions and triggers ✅ (7a hit and damage reactions; 7b Counterspell, Ready; 7c Protection, Sentinel blocks) | Reaction per round tracked; Shield, Counterspell, Hellish Rebuke, Uncanny Dodge, Protection, Sentinel, readied actions. |
| 8 | Zones ✅ (8a zones; 8b moving zones, inside, Spike Growth; 8c turn-long effects, Prone, designated creatures) | Persistent areas (Spirit Guardians, Moonbeam, Cloud of Daggers, Web…): enter / start of turn triggers, follow the caster, multiple targets in an area. |
| 9 | Monsters ✅ (9a riders and traits; 9b legendary actions; 9c spellcasting; 9d auras and turn traits) | Legendary actions, recharge, spellcasting monsters, resistances from stat blocks, auras. |
| 10 | Spell audit (10a audit and cantrips ✅; 10b level 1 ✅; 10c level 2 ✅; 10d level 3 ✅; 10e levels 4–5 ✅; 10f levels 6–9 ✅) ✅ | All 339 SRD spells classified (full / partial / manual), data filled, one test per automated spell. |
| 11 | Items and resources ✅ (11a hit point maximum, weapons, armor, gear ✅; 11b wondrous items ✅; 11c wands, staffs, rods, consumables, rest rules ✅) | Charges, attunement, magic item bonuses as modifiers, rest recovery rules. |
| 12 | Follow-ups (12a auras on the map ✅) | Auras drawn on the map; the remaining manual items and spells as new blocks. |
| 13 | Bug backlog (13a combat, map, history ✅; 13b creation and level up ✅; 13c ability calculator, hand-made sheet ✅; 13d GM subclasses, species, backgrounds, feats ✅) | Bugs B01–B31 from the owner's tests (dev log backlog). |
| 18 | Class features III (18a martial classes ✅; 18b casters) | The features stages 4 and 5 left out. |
| 15 | Campaign playtest fixes (15a high ✅; 15b medium ✅; 15c low ✅; 15d Weapon Mastery ✅; 15e B54–B66) | Bugs B32–B66 from the 2026-12-18 playtests. |

## Next

**Stage 18a done (v0.16.1)**: the martial features stages 4 and 5a left out, as data in
`class_rules.py`. Rogue: Steady Aim, Cunning / Improved / Devious Strikes, Reliable Talent,
Slippery Mind, Elusive. Monk: Uncanny Metabolism, Heightened Focus, Self-Restoration, Deflect
Energy, Disciplined Survivor, Perfect Focus, Superior Defense, Open Hand Technique, Wholeness of
Body, Stunning Strike's half Speed. Barbarian: Feral Instinct, Persistent Rage (the uses back),
Frenzy, Mindless Rage, Retaliation, Intimidating Presence. Fighter: Studied Attacks, Remarkable
Athlete, Survivor. Paladin: Sacred Weapon. Ranger: Nature's Veil, Relentless / Precise Hunter,
Hunter's Prey, Defensive Tactics, Superior Hunter's Defense.
Blocks: `Use.trade` (dice of a once-per-turn damage given up: `DamageRoll.source`,
`rolls.drop_dice`, `_trade_dice`), `Use.group` / `group_max` (alternatives on one hit),
`adds_tag` (Flurry's attacks), `also_heal` / `also_temp`, `push_ft`, `unmoved`, `full_damage`
(Horde Breaker, also after a miss), kind `strike` on "damaged" (Retaliation), `Use.auto` on
"hit_by"; `EffectDef.while_effects` (a passive that works only under other presets: Frenzy);
`Trigger.cures`; modifiers `save_proficiency`, `no_advantage`, `keep_concentration`,
`no_opportunity` (Disengage is now this); filters `hurt`, `proficient`; `d20_min` on any d20 test;
Advantage on initiative from effects. Auras with the same name don't add up (`_best_auras`).
Fixes found on the way: "Make it a hit" keeps the dice's rolls and names, so features work on it;
`other: source` filters also apply to the bearer's own rolls (Multiattack Defense).
Simplified: Sacred Weapon works on every melee weapon and keeps the weapon's damage type; Daze is
only a mark on the token; the longer Rage of Persistent Rage, Survivor's 18–20 on death saves,
Horde Breaker's "not attacked yet" and the poisoner's kit are by hand. Not yet: Tactical Mind,
Tactical Shift, Tactical Master, Brutal Strike, Relentless Rage, Heroic Warrior, Fleet Step,
Quivering Palm, Holy Nimbus, Superior Hunter's Prey, Stroke of Luck.
**Next: 18b (casters)**, on the owner's go: Divine Intervention, Sculpt Spells, Overchannel,
Sorcery Incarnate, Arcane Apotheosis, Careful / Heightened targets and the other leftovers named
in the "Not yet" of stages 5b–5d.

**Stage 17b done (v0.16.0)**: second playtest closed (B61, B62, B65, B66).
`rules5e/lookup.py` `sheet_value(raw, name, use_max)` = the 5e sheet's values for macros
(`wis` modifier, `wisdom` score, `wis_save`, skills, AC, HP, resources by name…, Italian names
too), used by `MacroResolver.attribute` after the free attributes. Builder labels and errors
are `L(...)`, written per reader by `_said` in `server/characters.py`; `LocalizedError`
accepts a `Msg`. `test_i18n.py` now sees `macros.MacroError(...)` and refuses f-strings.
`turn.back` (GM) → `_previous_turn` in `flow.py`: only the tracker moves, no turn hooks run.
`with_hp_rolls`: previews and rebuilds keep the rolled hit points (a rebuild lost them).
Rests name only what the character has. Client: `JournalText.svelte` ([Name] links in bios,
handouts and what the GM shows), kg in metric games (1 lb = 0.5 kg), pins below tokens in
`stackZ`, spells hidden in the bar while an effect forbids casting.

**Stage 17a done (v0.15.1)**: second playtest, rules and imports (B54–B59, B64).
`EffectDef.escape_with` ("athletics" / "acrobatics"): the only skill that escapes an effect;
without a written `escape_dc` the DC is the creator's (Web, Entangle, Black Tentacles,
Ensnaring Strike). New modifier kinds: `zone_immunity` (the areas of the filter's spells never
affect the bearer: trait Web Walker, checked in `_zone_affects` on `_own_effects`) and
`any_scroll` (Use Magic Device). Importer: `attack_from_text` reads the 33 attacks Open5e keeps
only as text, multiattack with "and" / "X or Y attacks", `MEDIUM_OR_SMALL`, no armor text;
`_spend` counts a monster's single attacks up to its Multiattack as one action. Spells as
reactions go through `_spell_reactions` (slots, plus one option per feature that casts it free:
Magic Initiate's Shield; `_reaction_spell` resolves it back). "Make it a hit" offers
`_hit_options`. `_read_scroll` refuses spells off the class list to players
(`build.on_spell_list`), warns the GM, and its successful check is a note on the card.
`derived.saves` / `skills` / passives include flat passive bonuses (`_shown_bonus`); rolls still
add them on their own. Tests: `FROLLS_TEST_DB` picks the database, so parts of the suite can run
side by side; `CHROME_ARGS` for the e2e. Stage 17b followed, on the owner's
go.

**Stage 15d done (v0.14.10)**: Weapon Mastery as data (B35). Class choice `<class>:mastery`
(`ChoiceRule.weapons` "any" / "melee" / "finesse_light", count from the class table column or
`count`: Barbarian, Fighter, Paladin, Ranger, Rogue; options = base weapons with a mastery
property, hint = the property) → `Sheet.masteries` (`build.mastered`). `inventory.weapon_kind`
(`WeaponData.base`, filled in `items.json` by `srd_characters.weapon_bases` and by the audit's
`like`; else the item key or the longest base weapon name in its name): only mastered weapons
get `Attack.mastery` and the mastery tag (new `AttackTag` values, `mods5e.MASTERIES`). The eight
properties are features `srd-2024_mastery-<prop>` in `FEATURE_USES` (editable like any
feature), added by `build.mastery_features` for the properties the attacks use, filtered on the
tag: `Use.auto` = done at once on a hit/miss (`_auto_uses`: Sap, Vex, Slow effects; Graze damage
`@attack` = the attack's ability modifier, `use_formula(attack_ability=)`), Topple = save option
with `dc_ability` "attack" (`_use_dc(..., attack_ability)`, rows carry `ability` and
`attack_id`), Push = `Use.kind` "push" (`_push`: whole cells along the nearest of 8
directions, `Use.max_size`), Cleave = `Use.kind` "follow_up" (`_follow_up_options`: one option
per creature in reach within `range_ft` of the one hit, `_follow_up`: a card of its own,
`Attack.add_negative`). `_use_up` resolves `other` filters (Vex is spent only by the vexer).
Light property extra attack materialized (`inventory.light_extra`: two Light weapons, bonus
action, no positive modifier unless Two-Weapon Fighting); Nick makes it `cost` "free" + `once`.
Client: mastery names translated (`masteryName`), wizard chips with the property and its text,
inventory shows mastery only when mastered. Not done: Tactical Master (Fighter 9), Slow/Vex
"deals damage" check. **Next: B54–B66** (playtest 2) on the owner's go.

**Stage 15c done (v0.14.9)**: the low bugs of the campaign playtest (B36, B37, B44, B51).
Metric units in the wizard's species cards and Table > Party (`feetLabel`), species sizes
translated (`orList` in i18n, `Intl.ListFormat`). `_free_spot` in `server/characters.py`
(spiral of `encounters.spiral` over the cells tokens cover): "Place my token" never stacks.
Compendium monster view: actions by cost (action, bonus, reaction, legendary) with
`multiattack_note`, features and notes through `minimd`. One card per spell:
`_add_effect(..., announce=False)` from `_give_effects` (combat cards list the effect in their
rows; Aid's maximum changes go to the card notes). Hit Point Dice only during a Short Rest
(SRD 5.2): `SheetRest.hit_dice`, client `store.shortRest` asks how many; `hit_die` kept for the
GM. Texts: level up "+N from other bonuses", death saves "successes N, failures N", healing
at 0 HP "conscious again (still Prone)", `build.skill_label`, item names without stray ")" or
"(N GP)" (`srd_characters.balanced`, `items.json` patched in place). Starting equipment stacks
weapons and tools (`inventory.stack(..., any_kind=True)`). Targeting: one-target spells fire on
click with or without an attack roll; feature uses of kind "spell" target like the spell
(Magic Initiate's free Bane: three targets).

**Stage 15b done (v0.14.8)**: medium bugs and monster import (B32, B33, B39, B41, B45, B46,
B48, B50, B52, B53, B60, B63); details in CLAUDE.md «Stato» and the dev log.

**Stage 15a done (v0.14.7)**: the high bugs of the campaign playtest. Expertise offers only
proficient skills not doubled by another Expertise choice (`build._expertise_opts`; `_skills`
no longer grants proficiency through Expertise). Origin feats as data in `FEATURE_PASSIVES`:
Alert (`roll_bonus` scaled by the new `pb` variable of `class_levels`, filter `initiative`;
`sheet.initiative()` adds passives whose filter names initiative, so every initiative path
counts it) and Savage Attacker (new modifier `damage_twice`, `once` turn: `resolve.attack`
rolls the first damage part again and keeps the higher). `resolve.melee_at(attack, distance)`:
a melee-or-ranged attack is ranged beyond its reach (Arcane Burst, thrown spears). Missed rows
always keep `on_hit` (+ `on_hit_once`), used by the GM's flip to a hit and by miss options
(Sneak Attack, attack effects). `Use.range_ft` warns on the card for feature uses beyond range
(Divine Spark, Turn Undead 30 ft). Client: `Targeting.selfDefault`, self-targeting for spells,
features and items, Level up panel no longer squeezed. **Next: stage 15b** (B32, B33, B35,
B39, B41, B45, B46, B48, B50) on the owner's go, then 15c (B36, B37, B44, B51).

**Stage 14a done (v0.14.6)**: feats' own choices as data, `FeatureDef.asks` = `FeatAsk`
(`skills`, `spell_list`, `ability`, `spells` with `level`, `list_from`, `free`); SRD values in
`class_rules.FEAT_ASKS` (Magic Initiate: list, spellcasting ability, two cantrips, a level 1
spell cast once free per Long Rest; Skilled: three skills). Choices are `<origin>:<id>`
(`build._feat_asks`; spells appear once the list is picked; a background's `feat_option` sets
the list). `_feat_spells` adds always-prepared spells with `Spell.casting_ability` (used by
`_own_casting` in `_cast`), `_feat_casts` a Long Rest resource and a feature with `Use.kind`
"spell"; the same list twice is an error. Prerequisites as data: `FeatDef.prereq_abilities`,
`prereq_score`, `prereq_spellcasting` (importer `feat_prereq`); `build.meets` filters the
options with the scores before that choice (`_scores_at`). **Next: going online** (owner's
Tailscale login needed) on the owner's go.

**Stage 13d done (v0.14.5)**: the game's own subclasses, species, backgrounds and feats
(homebrew kinds `subclass`, `species`, `background`, `feat`; new entries only, `hb-…` keys).
Models in `rules5e/origins.py` (`SubclassDef` class + features by level + always-prepared
spells, `SpeciesDef` sizes/speed/traits/spells, `BackgroundDef` abilities/feat/skills/tool/
equipment/gold, `FeatDef` = `FeatureDef` + category/prerequisite); `origins.collect` turns the
rows into `defs.Defs.origins` (compendium-shaped entries with `kind`) and registers the features
written inside them as `<key>~<i>` in `defs.features`. `build.entry(kind, key)`,
`build.feat_entries()` and `build.class_data(key)` (SRD subclasses then the game's) replace the
direct compendium lookups, so choices, validation, `normalize`, `quick_build` and `level_up`
treat them like the SRD ones; `_auto_spells` adds their spells. Server: `homebrew.list` rows
carry `entry` (wizard catalog shape), `uses_origin` rebuilds the sheets on save, players can't
pick hidden entries (`_no_hidden`), `compendium.texts` reads inline feature texts; editor
schemas, help texts (Italian too) and `describe.origin`. Client: `store.catalog` =
`withHomebrew(baseCatalog, homebrew)`, rules editor tabs Subclasses/Species/Backgrounds/Feats,
🏠 marks and descriptions in the wizard. SRD subclasses stay editable feature by feature.
**Next: owner's go** (B01 and B26 to confirm; then the MVP list).

**Stage 13c done (v0.14.4)**: scores follow the rules in one place, `build.ability_parts(sheet)`
(base, background, ASI up to 20, feats up to their `max`, items up to 20 or the score they
set, then the customization: `Build.ability_bonus` added last up to 30, `Build.ability_override`
replaces all); `_built` writes its totals and `char.build_preview` sends them as `abilities`.
Feats raise scores as data: `FeatureDef.ability_increase` = `AbilityIncrease` (`amount`,
`abilities` ([] = any), `max`), SRD values in `class_rules.FEAT_INCREASES` (Grappler Str/Dex
to 20, the seven Epic Boons any to 30), editable per game like any feature; the score is a
choice `<origin>:ability` (`_feat_origins` names the choice that gave the feat, `_feat_increases`),
filled by `quick_build`. Bonus and override need the GM or `ability_scores` = "any". Client:
wizard Abilities step modelled on the official calculator (method help, point-buy selects
with cost and budget, array/roll values showing who holds them, ability boxes with total and
modifier, summary table Base/Background/Improvements/Feats/Items/Other/Override); Sheet5e of a
built PC locks the computed fields (level, scores, saves, skills, max HP, hit die, slots,
spellcasting ability) and edits `overrides` instead (AC set by hand, Speed set by hand, max HP
bonus); hand-made sheets get Background. **Next: stage 13d** (B08 subclasses with GM
parameters, B09 backgrounds: SRD 5.2 has only 4, so GM homebrew backgrounds/species/feats in
the wizard) on the owner's go.

**Stage 13b done (v0.14.3)**: ASI choices are `build.asi_state` done/partial/wrong (partial =
increases still to pick, `""` entries allowed; pending until done, no error), feat options
`_asi_feats` (general without `ASI_FEAT`, origin, fighting styles with Fighting Style);
catalog lineages carry `notes` and `spells` (from `LINEAGES`, goliath powers as notes);
`compendium.texts` has spell descriptions; `char.leveled` answers a level up (die, roll,
average, Con, HP gained); `item.give.to_character_id` (GM only). Client: `BuildChoices.svelte`
(shared by the wizard and `LevelUp.svelte`, details of the focused option), wizard species
before background, Save in every rebuild step, pending dots per step; custom item fields in
`InventoryTab`; `store.openNonce` restores a minimized sheet. **Next: stage 13c** (B04
hand-made sheet settings, B05/B06 ability calculator modelled on the official one, B08
subclasses with GM parameters, B09 backgrounds: SRD 5.2 has only 4, so GM homebrew
backgrounds/species/feats in the wizard) on the owner's go.


The rules depth plan (stages 0–11) is complete; stage 12a drew the auras on the map.
Possible follow-ups, on the owner's go: the remaining "manual" items and spells as new
blocks (summons, Retributive Strike, Spell Absorption, Wand of Wonder's table); then back
to the MVP list in CLAUDE.md (go online, OAuth, real sessions) and the guided test.
