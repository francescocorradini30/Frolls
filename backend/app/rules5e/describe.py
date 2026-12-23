# ruff: noqa: E501 - one text per line reads better than wrapped strings
"""A readable summary of a rules definition (spell, effect, feature, item) for the editor.

Each line is a whole sentence with named values (`L(...)`), written in the reader's language
when sent; `depth` indents the lines of what a line contains (the effects of a spell).
"""

from __future__ import annotations

from typing import Any

from app import compendium
from app.i18n import Feet, L, Msg, damage_name, join, skill_name, status_name
from app.rules5e import editor_docs
from app.rules5e.conditions import ConditionDef
from app.rules5e.data import ABILITY_NAMES
from app.rules5e.effects import EffectDef, LevelTable
from app.rules5e.modifiers import Filter, Modifier, Trigger
from app.rules5e.sheet import Apply, FeatureDef, Item, SpellDef, Use

Lines = list[dict[str, Any]]

CANT = {
    "actions": L("take actions"),
    "bonus_actions": L("take Bonus Actions"),
    "reactions": L("take Reactions"),
    "concentrate": L("concentrate"),
    "attack": L("attack"),
    "cast": L("cast spells"),
    "heal": L("regain hit points"),
    "opportunity": L("make Opportunity Attacks"),
}
# Names inside a sentence (lower case where the language wants it).
ROLLS = {
    "attack": L("attack rolls"),
    "check": L("ability checks"),
    "save": L("saving throws"),
    "initiative": L("Initiative"),
    "damage": L("spell damage"),
    "heal": L("healing"),
}
TAGS = {
    "melee": L("melee"),
    "ranged": L("ranged"),
    "weapon": L("weapon"),
    "spell": L("spell"),
    "finesse": L("finesse"),
    "light": L("light"),
    "thrown": L("thrown"),
    "unarmed": L("unarmed"),
    "monk": L("Monk"),
    "cleave": L("Mastery: Cleave"),
    "graze": L("Mastery: Graze"),
    "nick": L("Mastery: Nick"),
    "push": L("Mastery: Push"),
    "sap": L("Mastery: Sap"),
    "slow": L("Mastery: Slow"),
    "topple": L("Mastery: Topple"),
    "vex": L("Mastery: Vex"),
    "light_extra": L("Light extra attack"),
    "flurry": L("Flurry of Blows"),
    "opportunity": L("Opportunity Attack"),
}
DID = {"attack": L("attack"), "save": L("force a saving throw")}


def _value(field: str, v: Any) -> Msg:
    return L(editor_docs.value_label(field, v))


def _ability(a: str) -> Any:
    return ABILITY_NAMES.get(a, a)


def _list(items: list[Any]) -> Msg:
    return join(list(items), ", ")


def _types(types: list[str]) -> Msg:
    return _list([damage_name(t.lower()) for t in types])


def _conditions(types: list[str]) -> Msg:
    return _list([status_name(t.lower()) for t in types])


def _signed(n: int) -> str:
    return f"{n:+d}"


def _rolls(f: Filter) -> Msg:
    if not f.rolls:
        return L("every roll")
    return _list([ROLLS[r] for r in f.rolls])


def _only(f: Filter) -> list[Msg]:
    """What restricts a filter beyond its rolls, one phrase each."""
    out: list[Msg] = []
    if f.abilities:
        out.append(L("abilities: {list}", list=_list([_ability(a) for a in f.abilities])))
    if f.skills:
        out.append(L("skills: {list}", list=_list(f.skills)))
    if f.attacks:
        out.append(
            L("attacks: {list}", list=join([TAGS[a] for a in f.attacks], " + "))
        )
    if f.any_attacks:
        out.append(
            L("attacks with any of: {list}", list=_list([TAGS[a] for a in f.any_attacks]))
        )
    if f.needs:
        out.append(L("needs one of: {list}", list=_list([_value("needs", n) for n in f.needs])))
    if f.range == "near":
        out.append(L("the other creature within {near}", near=Feet(5)))
    elif f.range == "far":
        out.append(L("the other creature beyond {near}", near=Feet(5)))
    if f.other == "source":
        out.append(L("only toward whoever gave it"))
    elif f.other == "not_source":
        out.append(L("not toward whoever gave it"))
    if f.spells:
        out.append(L("spells: {list}", list=_list(f.spells)))
    if f.spell_levels:
        levels = [L("cantrips") if lv == 0 else str(lv) for lv in f.spell_levels]
        out.append(L("spell levels: {list}", list=_list(levels)))
    if f.schools:
        out.append(L("schools: {list}", list=_list(f.schools)))
    if f.concentration:
        out.append(L("only to keep concentrating"))
    if f.damage_types:
        out.append(L("damage types: {list}", list=_types(f.damage_types)))
    if f.magical:
        out.append(L("only against spells"))
    if f.ally_near:
        out.append(L("with an ally next to the target"))
    if f.creature_types:
        out.append(L("the other creature is: {list}", list=_list(f.creature_types)))
    if f.death:
        out.append(L("only death saves"))
    if f.items:
        out.append(L("only with this item"))
    if f.hurt:
        out.append(L("only against a creature missing hit points"))
    if f.proficient:
        out.append(L("only with a skill the bearer is proficient in"))
    return out


def _with(text: Msg, extra: list[Msg]) -> Msg:
    if not extra:
        return text
    return L("{text} ({conditions})", text=text, conditions=join(extra, "; "))


def _amount(m: Modifier) -> str:
    if m.scale:
        return "+{" + m.scale + "}"
    return _signed(m.value)


def modifier(m: Modifier, chosen: str = "ability") -> Msg:
    """One modifier as a sentence; `chosen`: what the creator picks for `chosen` (Choose.kind)."""
    f = m.filter
    rolls = _rolls(f)
    value = _amount(m)
    types = _types(m.types)
    if m.chosen:
        types = L("the chosen type")
    k = m.kind
    text: Msg
    if k == "roll_bonus":
        text = (
            L("{value} to {rolls} against the bearer", value=value, rolls=rolls)
            if m.against
            else L("{value} to {rolls}", value=value, rolls=rolls)
        )
    elif k == "roll_dice":
        dice = m.dice if m.dice.startswith(("-", "+")) else f"+{m.dice}"
        text = (
            L("{dice} to {rolls} against the bearer", dice=dice, rolls=rolls)
            if m.against
            else L("{dice} to {rolls}", dice=dice, rolls=rolls)
        )
    elif k == "advantage":
        text = (
            L("{rolls} against the bearer have Advantage", rolls=rolls)
            if m.against
            else L("Advantage on {rolls}", rolls=rolls)
        )
    elif k == "disadvantage":
        text = (
            L("{rolls} against the bearer have Disadvantage", rolls=rolls)
            if m.against
            else L("Disadvantage on {rolls}", rolls=rolls)
        )
    elif k == "auto_fail":
        text = L("{rolls} fail automatically", rolls=rolls)
    elif k == "ac_bonus":
        text = L("{value} to AC", value=value)
    elif k == "ac_min":
        text = L("AC can't be lower than {value}", value=m.value)
    elif k == "ac_base":
        text = L("Without armor, base AC {value} + Dexterity modifier", value=m.value)
    elif k == "resist":
        text = L("Resistance to {types}", types=types)
    elif k == "immune":
        text = L("Immunity to {types}", types=types)
    elif k == "vulnerable":
        text = L("Vulnerability to {types}", types=types)
    elif k == "condition":
        text = (
            L("The bearer has the chosen condition")
            if m.chosen and chosen == "condition"
            else L("The bearer is {conditions}", conditions=_conditions(m.types))
        )
    elif k == "condition_immunity":
        text = L("The bearer can't be {conditions}", conditions=_conditions(m.types))
    elif k in ("damage_bonus", "damage_dice"):
        amount = value if k == "damage_bonus" else f"+{m.dice}"
        if m.against:
            text = (
                L("Attacks against the bearer deal {amount} {types} damage", amount=amount, types=types)
                if m.types or m.chosen
                else L("Attacks against the bearer deal {amount} damage", amount=amount)
            )
        else:
            text = (
                L("{amount} {types} damage on {rolls}", amount=amount, types=types, rolls=rolls)
                if m.types or m.chosen
                else L("{amount} damage on {rolls}", amount=amount, rolls=rolls)
            )
    elif k == "crit_range":
        text = L("Critical hit on a {value} or higher", value=m.value)
    elif k == "auto_crit":
        text = L("Hits against the bearer are critical hits")
    elif k == "speed_set":
        text = L("Speed becomes {value}", value=Feet(m.value))
    elif k == "speed_bonus":
        text = L("{sign}{value} to Speed", sign="+" if m.value >= 0 else "-", value=Feet(abs(m.value)))
    elif k == "speed_mult":
        text = L("Speed × {value} %", value=m.value)
    elif k == "cant":
        text = L("Can't {list}", list=_list([CANT.get(t, t) for t in m.types]))
    elif k == "evasion":
        text = L("Evasion on {rolls}", rolls=rolls)
    elif k == "heal_bonus":
        text = (
            L("Healing restores {value} more hit points, {per} per slot level", value=value, per=_signed(m.per_slot))
            if m.per_slot
            else L("Healing restores {value} more hit points", value=value)
        )
    elif k == "heal_max":
        text = L("Healing dice give their maximum")
    elif k == "heal_self":
        text = (
            L("Healing someone else, the healer regains {value} hit points, {per} per slot level", value=value, per=_signed(m.per_slot))
            if m.per_slot
            else L("Healing someone else, the healer regains {value} hit points", value=value)
        )
    elif k == "damage_twice":
        text = L("A hit rolls its damage twice and keeps the higher roll")
    elif k == "potent":
        text = L("A missed or saved cantrip still deals half damage")
    elif k == "dc_bonus":
        text = L("{value} to the spell save DC", value=value)
    elif k == "ward":
        text = L("No damage from these rolls")
    elif k == "reduce":
        amount = " + ".join(x for x in (m.dice, str(m.value) if m.value else "") if x) or "0"
        if m.chosen:
            text = L("Damage of the chosen type taken is reduced by {amount}", amount=amount)
        elif m.types:
            text = L("{types} damage taken is reduced by {amount}", types=types, amount=amount)
        else:
            text = L("Damage taken is reduced by {amount}", amount=amount)
    elif k == "undying":
        ability = _ability(f.abilities[0] if f.abilities else "con")
        text = L(
            "Dropped to 0 hit points: {ability} save, DC {value} + the damage taken, to stay at 1",
            ability=ability, value=m.value,
        )  # fmt: skip
        if m.types:
            words = [L("a critical hit") if x == "critical" else damage_name(x) for x in m.types]
            return L("{text}; not against {list}", text=text, list=_list(words))
        return text
    elif k == "survive":
        text = L("Dropped to 0 hit points: stays at 1 instead, and the effect ends")
    elif k == "thorns":
        amount = " + ".join(x for x in (m.dice, str(m.value) if m.value else "") if x) or "0"
        if m.unchosen:
            text = L("A creature that hits the bearer with {rolls} takes {amount} damage of the type not chosen", rolls=rolls, amount=amount)
        elif m.types:
            text = L("A creature that hits the bearer with {rolls} takes {amount} {type} damage", rolls=rolls, amount=amount, type=damage_name(m.types[0].lower()))
        else:
            text = L("A creature that hits the bearer with {rolls} takes {amount} damage", rolls=rolls, amount=amount)
    elif k == "no_crit":
        text = L("A critical hit against the bearer is a normal hit")
    elif k == "zone_immunity":
        text = L("The areas of these spells don't affect the bearer")
    elif k == "save_proficiency":
        if not f.abilities:
            return L("Proficient in every saving throw")
        return L("Proficient in saving throws: {abilities}",
                 abilities=_list([_ability(a) for a in f.abilities]))  # fmt: skip
    elif k == "no_advantage":
        text = L("Attack rolls against the bearer can't have Advantage")
    elif k == "keep_concentration":
        text = L("Damage can't break concentration on these spells")
    elif k == "no_opportunity":
        return L("Moving provokes no opportunity attacks")
    elif k == "any_scroll":
        return L("Can read any Spell Scroll, with Intelligence")
    elif k == "ability_set":
        text = L("{abilities} at least {n}", abilities=_list([_ability(a) for a in f.abilities]),
                 n=m.value)  # fmt: skip
        return text
    elif k == "ability_bonus":
        return L("{abilities} {n}, up to 20", abilities=_list([_ability(a) for a in f.abilities]),
                 n=_signed(m.value))  # fmt: skip
    elif k == "speed_min":
        return L("Speed at least {value}", value=Feet(m.value))
    elif k == "d20_min":
        text = L("A d20 below {value} counts as {value} on {rolls}", value=m.value, rolls=rolls)
    else:  # boost
        text = L("Can add {dice} to a failed {rolls}", dice=m.dice, rolls=rolls)
    extra = _only(f)
    if m.chosen and not m.types and k not in ("resist", "immune", "vulnerable", "damage_bonus",
                                              "damage_dice", "reduce", "condition"):  # fmt: skip
        extra.append(L("the chosen skill") if chosen == "skill" else L("the chosen ability"))
    if m.once:
        extra.append(L("once per turn"))
    if m.spent:
        extra.append(L("the first roll it changes ends it"))
    if m.scale and m.kind in ("cant", "resist", "immune", "condition_immunity", "condition",
                              "advantage", "disadvantage"):  # fmt: skip
        extra.append(L("while {name} isn't 0", name=m.scale))
    return _with(text, extra)


def trigger(t: Trigger) -> Msg:
    when = {
        "turn_start": L("At the start of the bearer's turn"),
        "turn_end": L("At the end of the bearer's turn"),
        "kill": L("When the bearer drops an enemy to 0 hit points"),
        "initiative": L("When the bearer rolls Initiative"),
        "hurt": L("When the bearer takes damage"),
    }[t.on]
    parts: list[Msg] = []
    if t.save:
        parts.append(
            L("{ability} save, DC {dc}", ability=_ability(t.save.ability), dc=t.save.dc)
            if t.save.dc
            else L("{ability} save against the creator's DC", ability=_ability(t.save.ability))
        )
    if t.damage:
        dmg = (
            L("{dice} {type} damage", dice=t.damage, type=damage_name(t.damage_type.lower()))
            if t.damage_type
            else L("{dice} damage", dice=t.damage)
        )
        parts.append(L("{damage}, half on a success", damage=dmg) if t.half and t.save else dmg)
    if t.heal:
        parts.append(L("regains {dice} hit points", dice=t.heal))
    if t.temp:
        parts.append(L("gains {dice} temporary hit points", dice=t.temp))
    if t.regain:
        parts.append(
            L("{resource} back, up to {n} uses", resource=t.regain, n=t.up_to)
            if t.up_to
            else L("{resource} back", resource=t.regain)
        )
    if t.cures:
        parts.append(L("ends one of: {conditions}", conditions=_conditions(t.cures)))
    if t.end_on_save:
        parts.append(L("a success ends the effect"))
    if t.end:
        parts.append(L("then the effect ends"))
    if t.unless_did:
        did = _list([DID[d] for d in t.unless_did])
        parts.append(L("only if the bearer didn't: {list}", list=did))
    if t.unless_hurt:
        hurt = _list([damage_name(x.lower()) for x in t.unless_hurt])
        parts.append(L("not after the bearer took {types} damage since its last turn", types=hurt))
    if t.needs_hp:
        parts.append(L("only with at least 1 hit point"))
    if t.revive:
        parts.append(L("also from 0 hit points, bringing the bearer back"))
    if not parts:
        parts.append(L("nothing"))
    return L("{when}: {what}", when=when, what=join(parts, "; "))


def table(name: str, t: LevelTable) -> Msg:
    of = _ability(t.of) if t.of in ABILITY_NAMES else t.of
    if t.steps:
        steps = _list([f"{lv}→{v}" for lv, v in sorted(t.steps.items())])
        text = L("{name}: by {of} level, {steps}", name=name, of=of, steps=steps)
    else:
        text = L("{name}: {of}", name=name, of=of)
    extra: list[Msg] = []
    if t.min is not None:
        extra.append(L("at least {n}", n=t.min))
    if t.gate:
        extra.append(
            L("0 before {levels}", levels=_list([f"{k} {v}" for k, v in t.gate.items()]))
        )
    return _with(text, extra)


def effect(d: EffectDef, depth: int = 0) -> Lines:
    out: Lines = []

    def add(text: Msg, extra: int = 0) -> None:
        out.append({"t": text, "d": depth + extra})

    if d.rounds is None:
        add(L("{duration}: until removed", duration=d.duration) if d.duration else L("Until removed"))
    elif d.ends_on == "bearer" and d.when == "start":
        add(L("{duration}: ends at the start of the bearer's turn, after {n} turns", duration=d.duration, n=d.rounds)
            if d.duration
            else L("Ends at the start of the bearer's turn, after {n} turns", n=d.rounds))  # fmt: skip
    elif d.ends_on == "bearer":
        add(L("{duration}: ends at the end of the bearer's turn, after {n} turns (the current one counts)", duration=d.duration, n=d.rounds)
            if d.duration
            else L("Ends at the end of the bearer's turn, after {n} turns (the current one counts)", n=d.rounds))  # fmt: skip
    elif d.when == "start":
        add(L("{duration}: ends at the start of the creator's turn, after {n} turns", duration=d.duration, n=d.rounds)
            if d.duration
            else L("Ends at the start of the creator's turn, after {n} turns", n=d.rounds))  # fmt: skip
    else:
        add(L("{duration}: ends at the end of the creator's turn, after {n} turns", duration=d.duration, n=d.rounds)
            if d.duration
            else L("Ends at the end of the creator's turn, after {n} turns", n=d.rounds))  # fmt: skip
    if d.concentration:
        add(L("Concentration"))
    for m in d.modifiers:
        add(modifier(m, d.choose.kind if d.choose else "ability"))
    for t in d.triggers:
        add(trigger(t))
    if d.choose:
        ability = d.choose.kind == "ability"
        options = _list([
            _ability(o) if ability else skill_name(o) if d.choose.kind == "skill"
            else status_name(o) if d.choose.kind == "condition" else damage_name(o)
            for o in d.choose.options
        ])  # fmt: skip
        if d.choose.kind == "condition":
            add(L("The creator picks a condition among {options}", options=options) if d.choose.options
                else L("The creator picks a condition"))  # fmt: skip
        elif d.choose.kind == "skill":
            add(L("The creator picks a skill among {options}", options=options) if d.choose.options
                else L("The creator picks a skill"))  # fmt: skip
        elif ability:
            add(L("The creator picks an ability among {options}", options=options) if d.choose.options
                else L("The creator picks an ability"))  # fmt: skip
        else:
            add(L("The creator picks a damage type among {options}", options=options) if d.choose.options
                else L("The creator picks a damage type"))  # fmt: skip
    if d.aura:
        add(
            L("Aura: also on allies within {name} ft", name="{" + d.aura.scale + "}")
            if d.aura.scale
            else L("Aura: also on allies within {n}", n=Feet(d.aura.radius_ft))
        )
    if d.unless:
        add(L("Does nothing while the bearer is {conditions}", conditions=_conditions(d.unless)))
    if d.while_effects:
        add(L("Works only while the bearer has: {list}", list=_list(d.while_effects)))
    if d.ends_if:
        add(L("Ends if the bearer is {conditions}", conditions=_conditions(d.ends_if)))
    if d.form:
        add(L("When it ends, the bearer is back in its own form"))
    if d.statuses:
        add(L("Gives {conditions}, which stay after the effect", conditions=_conditions(d.statuses)))
    if d.drops_concentration:
        add(L("The bearer loses its concentration"))
    if d.bloodied:
        add(L("Works only while the bearer is Bloodied"))
    if d.off_when_hurt:
        add(L("Off once the bearer takes damage, until the start of its next turn"))
    if d.broken_by:
        add(L("Ends at once when: {what}",
              what=_list([_value("broken_by", b) for b in d.broken_by])))  # fmt: skip
    if d.curse:
        add(L("A curse: Remove Curse ends it"))
    if d.then:
        add(L("When it ends, the bearer gets the effect {name}", name=d.then))
    if d.wanes:
        add(L("Each Long Rest moves its values 1 toward 0; at 0 it ends"))
    if d.escape_with:
        skill = skill_name(d.escape_with)
        if d.escape_dc:
            add(L("Escape DC {dc}: {skill}, with an action", dc=d.escape_dc, skill=skill))
        else:
            add(L("Escapes with an action: {skill} against the creator's spell save DC",
                  skill=skill))  # fmt: skip
    elif d.escape_dc:
        add(L("Escape DC {dc}: Strength (Athletics) or Dexterity (Acrobatics), with an action",
              dc=d.escape_dc))  # fmt: skip
    if d.hp_max:
        add(L("Hit point maximum {formula} (current hit points too when it rises)",
              formula=d.hp_max if d.hp_max.startswith("-") else f"+{d.hp_max}"))  # fmt: skip
    if d.emanation:
        em = d.emanation
        when = _list([_value("when", w) for w in em.when])
        add(L("Aura of {n} around the bearer; creatures are affected: {when}", n=Feet(em.size_ft),
              when=when))  # fmt: skip
        add(L("Affects: {who}", who=_value("affects", em.affects)), 1)
        if em.save:
            add(L("{ability} save, DC {dc}", ability=_ability(em.save), dc=em.dc or 10), 1)
        for dice, kind in em.damage:
            add(L("{dice} {type} damage", dice=dice, type=damage_name(kind.lower())), 1)
        if em.conditions:
            add(L("{conditions} until the start of its next turn",
                  conditions=_conditions(em.conditions)), 1)  # fmt: skip
        if em.immune_on_save:
            add(L("A success makes the creature immune to it: {duration}",
                  duration=em.immune_for), 1)  # fmt: skip
    for name, t in d.vars.items():
        add(table(name, t))
    if (not d.modifiers and not d.triggers and not d.statuses and not d.drops_concentration
            and not d.emanation and not d.escape_dc
            and not d.escape_with):  # fmt: skip
        add(L("No modifiers or triggers: it only shows on the token"))
    return out


def _applies(effects: list[Apply], depth: int, on_self: bool = False) -> Lines:
    """Lines of the effects a spell or use puts on someone (`on_self`: its targets are the
    user)."""
    out: Lines = []
    for a in effects:
        to = {
            "targets": L("On the targets: {name}", name=a.effect.name),
            "self": L("On the user: {name}", name=a.effect.name),
            "saved": L("On those who succeed: {name}", name=a.effect.name),
        }["self" if on_self and a.to == "targets" else a.to]
        if a.max_size:
            to = L("{text} ({size} or smaller)", text=to, size=_value("max_size", a.max_size))
        out.append({"t": to, "d": depth})
        out += effect(a.effect, depth + 1)
    return out


def _range(feet: int | None) -> Msg:
    if feet == 0:
        return L("Self")
    if feet == 5:
        return L("Touch")
    return Feet(feet)


def spell(s: SpellDef) -> Lines:
    out: Lines = []

    def add(text: Msg, depth: int = 0) -> None:
        out.append({"t": text, "d": depth})

    school = s.school or L("no school")
    add(
        L("{school} cantrip", school=school)
        if s.level == 0
        else L("Level {n} {school}", n=s.level, school=school)
    )
    add(L("Casting time: {time}", time=_value("casting_time", s.casting_time)))
    if s.range_ft is not None:
        add(L("Range: {range}", range=_range(s.range_ft)))
    if s.area:
        shape = _value("shape", s.area.shape)
        add(
            L("Area: {shape} {size} long, {width} wide", shape=shape, size=Feet(s.area.size_ft), width=Feet(s.area.width_ft or 5))
            if s.area.shape == "line"
            else L("Area: {shape} of {size}", shape=shape, size=Feet(s.area.size_ft))
        )  # fmt: skip
    if s.concentration:
        add(L("Concentration"))
    if s.ritual:
        add(L("Ritual"))
    if s.on == "hit":
        extra = _only(s.on_attack) if s.on_attack else []
        add(_with(L("Cast right after a hit"), extra))
    elif s.on == "hit_by":
        add(L("Reaction when an attack hits the caster: its effects count against that attack"))
    elif s.on == "damaged":
        add(L("Reaction when a creature within range damages the caster: cast at that creature"))
    elif s.on == "cast_near":
        add(L("Reaction when a creature within range casts a spell: on a failed save its spell is undone"))
    if s.on == "hit_by" and any(
        m.kind == "ward" for a in s.effects if a.to == "self" for m in a.effect.modifiers
    ):
        add(L("Also a reaction when a spell it stops damages the caster"))
    if s.zone:
        z = s.zone
        if z.when:
            when = _list([_value("when", w) for w in z.when])
            add(L("Stays on the map; creatures are affected: {when}", when=when))
        else:
            add(L("Only shown on the map"))
        add(L("Affects: {who}", who=_value("affects", z.affects)), 1)
        if "move" in z.when:
            add(L("Damage for every {n} a creature moves in the area", n=Feet(z.every_ft)), 1)
        if z.follows:
            add(L("The area moves with the caster"), 1)
        if z.move_ft and not z.follows:
            cost = _value("move_cost", z.move_cost)
            add(L("The caster can move it up to {n} ({cost})", n=Feet(z.move_ft), cost=cost), 1)
        if z.rams:
            add(L("It stops on the first creature it is moved into, which is affected"), 1)
        if z.drift_ft:
            add(L("At the start of the caster's turns it moves {n} away from the caster",
                  n=Feet(z.drift_ft)), 1)  # fmt: skip
        if z.once_per_turn and z.when:
            add(L("At most once per turn for each creature"), 1)
        if z.leave_ends:
            add(L("Its effects end when a creature leaves the area"), 1)
        if z.inside:
            add(L("While in the area:"), 1)
            for m in z.inside:
                add(modifier(m), 2)
    if s.attack:
        add(L("Spell attack roll"))
    if s.save:
        ability = _ability(s.save)
        add(
            L("{ability} saving throw: half damage on a success", ability=ability)
            if s.half_on_save and s.damage
            else L("{ability} saving throw", ability=ability)
        )
    if s.damage:
        mod = s.add_modifier
        if s.heal == "healing":
            add(L("Restores {dice} hit points plus the spellcasting modifier", dice=s.damage) if mod
                else L("Restores {dice} hit points", dice=s.damage))  # fmt: skip
        elif s.heal == "temp":
            add(L("Gives {dice} temporary hit points plus the spellcasting modifier", dice=s.damage) if mod
                else L("Gives {dice} temporary hit points", dice=s.damage))  # fmt: skip
        else:
            dmg = (
                L("{dice} {type} damage", dice=s.damage, type=damage_name(s.damage_type.lower()))
                if s.damage_type
                else L("{dice} damage", dice=s.damage)
            )
            add(L("{damage} plus the spellcasting modifier", damage=dmg) if mod else dmg)
    for part in s.extra_damage:
        dmg = L("{dice} {type} damage", dice=part.formula, type=damage_name(part.type.lower()))
        add(
            L("Also {damage}, only against {types}", damage=dmg, types=_list(part.vs))
            if part.vs
            else L("Also {damage}", damage=dmg)
        )
        if part.upcast and s.level:
            add(L("{dice} per slot level above {level}", dice=part.upcast, level=s.level), 1)
    if s.upcast and s.level:
        add(L("{dice} per slot level above {level}", dice=s.upcast, level=s.level))
    if s.level == 0 and s.damage:
        if s.cantrip_scaling == "dice":
            add(L("More dice at levels 5, 11 and 17"))
        elif s.cantrip_scaling == "targets":
            add(L("One more target at levels 5, 11 and 17"))
    if s.targets == 1 and not s.upcast_targets:
        add(L("One creature"))
    elif s.targets:
        add(
            L("Up to {n} creatures, {more} more per slot level above {level}", n=s.targets, more=s.upcast_targets, level=s.level)
            if s.upcast_targets
            else L("Up to {n} creatures", n=s.targets)
        )  # fmt: skip
    if s.rays:
        add(L("Each target is one ray; the rays left over strike them again"))
    if s.cures:
        conditions = _conditions(s.cures)
        add(
            L("Ends {n} of these conditions on each target: {conditions}", n=s.cure_limit, conditions=conditions)
            if s.cure_limit
            else L("Ends these conditions on each target: {conditions}", conditions=conditions)
        )  # fmt: skip
    if s.heal == "revive" and s.heal_full:
        add(L("A dead creature comes back to life with all its hit points"))
    elif s.heal == "revive":
        add(L("A dead creature comes back to life with {dice} hit points", dice=s.damage or "1"))
    elif s.heal_full:
        add(L("The targets regain all their hit points"))
    if s.lethal:
        add(L("A creature its damage drops to 0 hit points dies"))
    for tier in sorted(s.by_hp, key=lambda x: x.hp):
        if tier.kill:
            add(L("A creature with {n} hit points or fewer dies instead", n=tier.hp))
        else:
            add(L("A creature with {n} hit points or fewer gets instead:", n=tier.hp))
            out += _applies(tier.effects, 1)
    if s.dispels == "spells":
        add(L("Ends the spells on each target up to the slot's level; a spellcasting check for each higher one"))
    elif s.dispels == "curses":
        add(L("Ends every curse on each target"))
    if s.drain:
        add(L("The caster regains {n}% of the damage dealt", n=s.drain))
    if s.lowers_max:
        add(L("On a failed save the damage also lowers the target's hit point maximum (not below 1)"))
    out += _applies(s.effects, 0)
    if not (s.attack or s.save or s.damage or s.effects or s.cures or s.dispels or s.heal
            or s.by_hp):  # fmt: skip
        add(L("Nothing automatic: the text says what happens"))
    return out


def use(u: Use, depth: int = 0) -> Lines:
    out: Lines = []

    def add(text: Msg, extra: int = 0) -> None:
        out.append({"t": text, "d": depth + extra})

    formula = u.formula or "0"
    k = u.kind
    if k == "heal":
        add(L("Heals {formula} hit points", formula=formula))
    elif k == "temp":
        add(L("Gives {formula} temporary hit points", formula=formula))
    elif k == "damage":
        add(
            L("Deals {formula} {type} damage", formula=formula, type=damage_name(u.damage_type.lower()))
            if u.damage_type
            else L("Deals {formula} damage", formula=formula)
        )
    elif k == "save":
        add(L("The target makes a saving throw"))
    elif k == "effect":
        add(L("Applies its effects"))
    elif k == "grant":
        grants = _list([f"{n} {editor_docs.value_label('grants', a)}" for a, n in u.grants.items()])
        add(L("More actions this turn: {list}", list=grants))
    elif k == "reroll":
        add(L("Rerolls the failed save, adding {formula}", formula=formula) if u.formula
            else L("Rerolls the failed save"))  # fmt: skip
    elif k == "attacks":
        add(L("{formula} attacks with the attack tagged {tag}", formula=formula,
              tag=_value("with_tag", u.with_tag)))  # fmt: skip
    elif k == "standard":
        add(L("Takes at once: {list}", list=_list([_value("actions", a) for a in u.actions])))
    elif k == "halve":
        add(L("Halves the damage of the hit"))
    elif k == "reduce":
        add(L("Reduces the damage of the hit by {formula}", formula=formula))
    elif k == "spell":
        add(L("Casts {spell} without a spell slot", spell=u.spell or "—"))
    elif k == "cure":
        add(L("Ends these conditions: {list}", list=_conditions(u.types)))
    elif k == "recover":
        if u.resource:
            add(L("{formula} uses of {resource} back", formula=formula, resource=u.resource))
        elif u.slots == "pact":
            add(L("{formula} Pact Magic slots back", formula=formula))
        else:
            add(L("Spell slots back, of level {max} at most, with levels adding up to {formula}",
                  max=u.max_level, formula=formula))  # fmt: skip
    elif k == "boost":
        add(L("Adds {formula} to a failed save or attack roll", formula=formula))
    elif k == "convert":
        if u.into == "slot":
            costs = _list([f"{lv}: {c}" for lv, c in sorted(u.costs.items())])
            add(L("Turns uses of {resource} into a spell slot, costs by level {costs}",
                  resource=u.resource or "—", costs=costs))  # fmt: skip
        else:
            add(L("Turns a spell slot into {formula} uses of {resource}", formula=formula,
                  resource=u.resource or "—"))  # fmt: skip
    elif k == "metamagic":
        add(L("A Metamagic option, picked when casting a spell"))
        if u.metamagic and u.metamagic.needs:
            add(L("The spell must: {list}", list=_list([_value("needs", n) for n in u.metamagic.needs])), 1)
    elif k == "shape":
        f = u.forms
        types = _list(f.types) if f else "—"
        add(L("Turns into a creature: {types}, with {formula} temporary hit points", types=types, formula=formula))
        if f and f.max_cr:
            crs = _list([f"{lv}→{cr}" for lv, cr in sorted(f.max_cr.items())])
            add(L("Highest CR by {of} level: {list}", of=f.of, list=crs), 1)
    elif k == "ac":
        add(L("Adds {formula} to the user's AC against the attack that hit it", formula=formula))
    elif k == "disadvantage":
        add(L("The attack roll is rolled again with Disadvantage: the lower die counts"))
    elif k == "strike":
        add(L("An opportunity attack against that creature, with the user's melee attack"))
    elif k == "succeed":
        add(L("The failed saving throw succeeds instead"))
    elif k == "push":
        add(L("Pushes the creature hit {formula} feet away", formula=formula))
    elif k == "follow_up":
        add(L("One more attack with the same weapon at a creature next to the first")
            if u.full_damage
            else L("One more attack with the same weapon at a creature next to the first, without the modifier to its damage"))  # fmt: skip
    else:  # unshape
        add(L("Back to the user's own form"))
    if u.save and k in ("save", "effect", "damage"):
        dc = (
            L("DC {dc}", dc=u.dc)
            if u.dc
            else L("DC 8 + proficiency + {ability}", ability=_ability(u.dc_ability))
            if u.dc_ability
            else L("the user's spell save DC")
        )
        add(L("{ability} saving throw, {dc}", ability=_ability(u.save), dc=dc))
    if u.on:
        add(L("Offered on the combat card when: {when}", when=_value("on", u.on)))
    elif k != "metamagic":
        add(L("Costs: {cost}", cost=_value("cost", u.cost)))
    if u.creature_types:
        add(L("Only creatures of these types: {list}", list=_list(u.creature_types)))
    if u.once:
        add(L("Once per turn"))
    if u.trade:
        add(L("Costs {n} dice of {name}", n=u.trade.dice, name=u.trade.source))
    if u.group:
        add(L("One use per hit among those of the group {group}", group=u.group))
    if u.also_heal:
        add(L("The user also regains {formula} hit points", formula=u.also_heal))
    if u.also_temp:
        add(L("The user also gains {formula} temporary hit points", formula=u.also_temp))
    if u.push_ft:
        add(L("Who fails is pushed {distance}", distance=Feet(u.push_ft)))
    if u.unmoved:
        add(L("Only before moving this turn"))
    if u.pool:
        add(L("The user picks how many points to spend"))
    elif u.consume and u.amount > 1:
        add(L("Spends {n} uses", n=u.amount))
    if u.limit:
        add(L("Also spends one use of {resource}", resource=u.limit))
    if u.if_empty:
        add(L("Only when the resource it fills is empty"))
    for name, t in u.vars.items():
        add(table(name, t))
    out += _applies(u.effects, depth, u.target == "self")
    return out


def feature(d: FeatureDef) -> Lines:
    out: Lines = []
    if d.resource:
        out.append({"t": L("Each use spends {resource}", resource=d.resource), "d": 0})
    elif d.uses:
        out.append({"t": L("{n} own uses, back at {reset}", n=d.uses, reset=_value("reset", d.uses_reset)), "d": 0})
    if d.use:
        out += use(d.use)
    if d.passive:
        out.append({"t": L("Always on: {name}", name=d.passive.name), "d": 0})
        out += effect(d.passive, 1)
    for x in d.extras:
        out.append({"t": L("Also: {name}", name=x.name), "d": 0})
        out += use(x.use, 1)
    if d.ability_increase:
        inc = d.ability_increase
        if inc.abilities:
            text = L("{abilities} +{n}, up to {max}", n=inc.amount, max=inc.max,
                     abilities=_list([_ability(a) for a in inc.abilities]))
        else:
            text = L("One score of your choice +{n}, up to {max}", n=inc.amount, max=inc.max)
        out.append({"t": text, "d": 0})
    if not out:
        out.append({"t": L("Only a text: nothing automatic"), "d": 0})
    return out


def item(i: Item) -> Lines:
    out: Lines = []

    def add(text: Msg, depth: int = 0) -> None:
        out.append({"t": text, "d": depth})

    add(_value("kind", i.kind))
    if i.weapon:
        w = i.weapon
        dmg = L("{dice} {type} damage", dice=w.damage, type=damage_name(w.damage_type.lower()))
        add(
            L("{category} melee weapon: {damage}", category=_value("category", w.category), damage=dmg)
            if w.melee
            else L("{category} ranged weapon: {damage}", category=_value("category", w.category), damage=dmg)
        )  # fmt: skip
        if w.versatile:
            add(L("Two hands: {dice}", dice=w.versatile), 1)
        if w.properties:
            add(L("Properties: {list}", list=_list([_value("properties", p) for p in w.properties])), 1)
        if w.range_normal:
            add(L("Range {normal}/{long}", normal=Feet(w.range_normal), long=Feet(w.range_long or w.range_normal)), 1)
    if i.armor:
        a = i.armor
        if a.category == "shield":
            add(L("Shield: {n} to AC", n=_signed(a.base)))
        elif a.dex_cap is None:
            add(L("Armor: AC {n} plus the Dexterity modifier", n=a.base))
        elif a.dex_cap == 0:
            add(L("Armor: AC {n}", n=a.base))
        else:
            add(L("Armor: AC {n} plus the Dexterity modifier, up to {cap}", n=a.base, cap=a.dex_cap))
    for field, text in (
        ("bonus_hit", L("{n} to attack rolls", n=_signed(i.bonus_hit))),
        ("bonus_dmg", L("{n} to damage", n=_signed(i.bonus_dmg))),
        ("bonus_ac", L("{n} to AC", n=_signed(i.bonus_ac))),
        ("bonus_save", L("{n} to saving throws", n=_signed(i.bonus_save))),
    ):
        if getattr(i, field):
            add(text)
    for part in i.extra_damage:
        dmg = (
            L("{dice} {type} damage", dice=part.formula, type=damage_name(part.type.lower()))
            if part.type
            else L("{dice} damage", dice=part.formula)
        )
        if part.on20 and part.vs:
            add(L("On a hit with a 20, {damage} against {types}", damage=dmg, types=_list(part.vs)))
        elif part.on20:
            add(L("On a hit with a 20, {damage}", damage=dmg))
        elif part.advantage:
            add(L("On a hit with Advantage, {damage}", damage=dmg))
        elif part.vs:
            add(L("On a hit, {damage} against {types}", damage=dmg, types=_list(part.vs)))
        else:
            add(L("On a hit, {damage}", damage=dmg))
    if i.effects:
        out += _applies(i.effects, 0)
    if i.requires_attunement:
        add(L("Requires attunement"))
    if i.charges:
        c = i.charges
        add(L("{n} charges, back at {reset}", n=c.max, reset=_value("reset", c.reset)))
        if c.destroy_on:
            add(L("Last charge: destroyed on a d20 of {n} or less", n=c.destroy_on), 1)
        if c.lucky:
            add(L("Last charge: {dice} charges back on a 20", dice=c.lucky), 1)
    if i.scroll:
        add(L("Spell Scroll: DC and attack bonus by the spell's level, used up when read"))
    elif i.consumed:
        add(L("Used up when its spell is cast"))
    if i.use:
        out += use(i.use)
    for sp in i.spells:
        entry = compendium.get("spell", sp.spell)
        name = entry["name"] if entry else sp.spell
        add(
            L("Casts {spell} for {n} charges", spell=name, n=sp.charges)
            if sp.charges > 1
            else L("Casts {spell} for 1 charge", spell=name)
            if sp.charges
            else L("Casts {spell} at will", spell=name)
        )
        if sp.level:
            add(L("At level {level}", level=sp.level), 1)
        if sp.upcast:
            add(L("Each extra charge: one level higher"), 1)
        if sp.max_charges:
            add(L("At most {n} charges at a time", n=sp.max_charges), 1)
        if sp.dc:
            add(L("Save DC {dc}", dc=sp.dc), 1)
        if sp.attack is not None:
            add(L("Spell attack {n}", n=_signed(sp.attack)), 1)
    if i.passive:
        add(L("While worn or wielded, without armor or shield:") if i.unarmored
            else L("While worn or wielded:"))  # fmt: skip
        out += effect(i.passive, 1)
    return out


def condition(d: ConditionDef) -> Lines:
    out: Lines = []
    if d.implies:
        out.append({"t": L("Includes: {conditions}", conditions=_conditions(d.implies)), "d": 0})
    out += [{"t": modifier(m), "d": 0} for m in d.modifiers]
    if d.per_level:
        out.append({"t": L("For each level:"), "d": 0})
        out += [{"t": modifier(m), "d": 1} for m in d.per_level]
    if not out:
        out.append({"t": L("Nothing automatic: the GM decides"), "d": 0})
    return out


def describe(kind: str, data: dict[str, Any]) -> Lines:
    """The summary of validated data of a kind (spell, effect, feature, item, condition)."""
    if kind == "spell":
        return spell(SpellDef.model_validate(data))
    if kind == "effect":
        return effect(EffectDef.model_validate(data))
    if kind == "feature":
        return feature(FeatureDef.model_validate(data))
    if kind == "item":
        return item(Item.model_validate({**data, "id": "x"}))
    if kind == "condition":
        return condition(ConditionDef.model_validate({"key": "x", "name": "x", **data}))
    if kind == "feat":
        return feature(FeatureDef.model_validate(
            {k: v for k, v in data.items() if k in FeatureDef.model_fields}
        ))
    if kind in ("subclass", "species", "background"):
        return origin(kind, data)
    return []


def origin(kind: str, data: dict[str, Any]) -> Lines:
    """A subclass's features by level, a species's traits, a background's parts."""
    from app.rules5e import origins

    d = origins.MODELS[kind].model_validate(data)
    out: Lines = []
    if isinstance(d, origins.SubclassDef):
        for f in sorted(d.features, key=lambda f: f.level):
            name = f.feature.name or L("Feature")
            out.append({"t": L("Level {level}: {name}", level=f.level, name=name), "d": 0})
            out += [line | {"d": line["d"] + 1} for line in feature(f.feature)]
    elif isinstance(d, origins.SpeciesDef):
        out.append({"t": L("Speed {speed}", speed=Feet(d.speed)), "d": 0})
        for t in d.traits:
            out.append({"t": L("Trait: {name}", name=t.name or L("Feature")), "d": 0})
            out += [line | {"d": line["d"] + 1} for line in feature(t)]
    elif isinstance(d, origins.BackgroundDef):
        out.append({"t": L("Ability scores: {abilities}",
                           abilities=_list([_ability(a) for a in d.abilities])), "d": 0})
        if d.skills:
            skills = _list([skill_name(s) for s in d.skills])
            out.append({"t": L("Skill proficiencies: {skills}", skills=skills), "d": 0})
        if d.feat:
            out.append({"t": L("Origin feat: {feat}", feat=d.feat), "d": 0})
    if kind != "background":
        for row in getattr(d, "spells", []):
            out.append({"t": L("From level {level}: {n} spells always prepared",
                               level=row.level, n=len(row.spells)), "d": 0})
    if not out:
        out.append({"t": L("Only a text: nothing automatic"), "d": 0})
    return out
