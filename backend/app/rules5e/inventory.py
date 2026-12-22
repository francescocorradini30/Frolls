"""Inventory rules: Armor Class from worn armor, weapon attacks from equipped weapons, carrying.

Pure functions over a Sheet. `materialize()` writes the results into the stored sheet
(`ac`, attacks with `source` = item id) so combat, macros and tokens keep reading plain fields.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from functools import cache
from typing import Any

from app.rules5e.data import modifier
from app.rules5e.modifiers import MASTERIES
from app.rules5e.sheet import Attack, AttackTweak, Item, Sheet, item_active

MAX_ATTUNED = 3
# Feature refs that change these numbers (Fighting Style feats).
ARCHERY = "srd-2024_archery"
DEFENSE = "srd-2024_defense"
# The Light extra attack adds the ability modifier to its damage.
TWO_WEAPON_FIGHTING = "srd-2024_two-weapon-fighting"


@cache
def _base_weapons() -> dict[str, str]:
    """Base weapon keys by lowercase name (the compendium's mundane weapons)."""
    from app import compendium

    return {
        e["name"].lower(): k
        for k, e in compendium.entries("item").items()
        if e.get("weapon") and not e.get("rarity") and not e.get("bases")
    }


def weapon_kind(item: Item) -> str:
    """The kind of weapon an item is (base compendium key), for Weapon Mastery: its own
    `base`, its key if it is a base weapon, else the longest base weapon name in its name
    ("Flame Tongue Light Hammer": Light Hammer); "" = unknown."""
    w = item.weapon
    if w is None:
        return ""
    if w.base:
        return w.base
    bases = _base_weapons()
    if item.ref in bases.values():
        return item.ref
    name = item.name.lower()
    found = [n for n in bases if re.search(rf"\b{re.escape(n)}\b", name)]
    return bases[max(found, key=len)] if found else ""


@dataclass(frozen=True)
class ArmorClass:
    value: int
    formula: str
    overridden: bool = False


def active(item: Item) -> bool:
    """Worn or wielded, and attuned when the item needs it."""
    return item_active(item)


def worn_armor(sheet: Sheet) -> tuple[Item | None, Item | None]:
    """(body armor, shield) currently equipped; the best of each if several are."""
    armor = [i for i in sheet.inventory if i.equipped and i.armor and i.kind == "armor"]
    shields = [i for i in sheet.inventory if i.equipped and i.armor and i.kind == "shield"]
    best = max(armor, key=lambda i: i.armor.base + i.bonus_ac, default=None)  # type: ignore[union-attr]
    shield = max(shields, key=lambda i: i.bonus_ac, default=None)
    return best, shield


def has_feature(sheet: Sheet, ref: str) -> bool:
    return any(f.ref == ref for f in sheet.features)


def armor_class(sheet: Sheet, unarmored: list[tuple[str, int]] | None = None) -> ArmorClass:
    """The best AC formula. `unarmored`: class formulas (Unarmored Defense) without shield."""
    if sheet.overrides.ac is not None:
        return ArmorClass(sheet.overrides.ac, "Set by hand", True)
    dex = modifier(sheet.abilities.dex)
    armor, shield = worn_armor(sheet)
    if armor and armor.armor:
        a = armor.armor
        dex_part = dex if a.dex_cap is None else min(dex, a.dex_cap)
        value = a.base + dex_part + armor.bonus_ac
        parts = [f"{armor.name} {a.base + armor.bonus_ac}"]
        if a.dex_cap != 0:
            parts.append(f"Dex {dex_part:+d}")
        if has_feature(sheet, DEFENSE):
            value += 1
            parts.append("Defense +1")
    else:
        options = [("Unarmored", 10 + dex), *(unarmored or [])]
        label, value = max(options, key=lambda o: o[1])
        parts = [f"{label} {value}"]
    if shield and shield.armor:
        bonus = shield.armor.base + shield.bonus_ac
        value += bonus
        parts.append(f"{shield.name} {bonus:+d}")
    for item in sheet.inventory:
        if item.kind not in ("armor", "shield") and item.bonus_ac and active(item):
            value += item.bonus_ac
            parts.append(f"{item.name} {item.bonus_ac:+d}")
    return ArmorClass(value, " + ".join(parts))


def bare(sheet: Sheet) -> tuple[int, int] | None:
    """(Dexterity modifier, shield and item AC bonuses) of a creature without body armor,
    for a base AC that replaces armor (Mage Armor); None = it wears body armor, or its AC
    is set by hand."""
    armor, shield = worn_armor(sheet)
    if sheet.overrides.ac is not None or (armor and armor.armor):
        return None
    extra = shield.armor.base + shield.bonus_ac if shield and shield.armor else 0
    extra += sum(
        i.bonus_ac
        for i in sheet.inventory
        if i.kind not in ("armor", "shield") and i.bonus_ac and active(i)
    )
    return modifier(sheet.abilities.dex), extra


def weapon_trained(sheet: Sheet, item: Item, training: str | None) -> bool:
    """Class weapon training: "simple", "martial", "martial_light", "martial_finesse_light";
    None = a hand-made sheet (trained with everything)."""
    if item.proficient is not None:
        return item.proficient
    w = item.weapon
    if training is None or w is None or w.category == "simple" or training == "martial":
        return True
    if training == "martial_light":
        return "light" in w.properties
    if training == "martial_finesse_light":
        return "light" in w.properties or "finesse" in w.properties
    return False


def _die_size(formula: str) -> int:
    m = re.fullmatch(r"\s*1d(\d+)\s*", formula)
    return int(m.group(1)) if m else 0


def monk_weapon(item: Item) -> bool:
    """Martial Arts: Simple Melee weapons and Martial Melee weapons with the Light property."""
    w = item.weapon
    return w is not None and w.melee and (w.category == "simple" or "light" in w.properties)


def weapon_attack(
    sheet: Sheet,
    item: Item,
    training: str | None,
    versatile: bool = False,
    martial_arts: str = "",
) -> Attack:
    """The attack an equipped weapon gives (`versatile`: wielded with two hands). With a
    Martial Arts die, a Monk weapon may use Dexterity and that die."""
    w = item.weapon
    assert w is not None
    str_mod, dex_mod = modifier(sheet.abilities.str), modifier(sheet.abilities.dex)
    monk = bool(martial_arts) and monk_weapon(item)
    if not w.melee:
        ability = "dex"
    elif "finesse" in w.properties or monk:
        ability = "dex" if dex_mod > str_mod else "str"
    else:
        ability = "str"
    magic = active(item) or not item.requires_attunement
    bonus_hit = item.bonus_hit if magic else 0
    bonus_dmg = item.bonus_dmg if magic else 0
    if not w.melee and has_feature(sheet, ARCHERY):
        bonus_hit += 2
    die = w.versatile if versatile else w.damage
    if monk and _die_size(martial_arts) > _die_size(die):
        die = martial_arts
    ranged = "thrown" in w.properties or not w.melee
    tags = [t for t in ("finesse", "light", "thrown") if t in w.properties]
    mastery = w.mastery if w.mastery and weapon_kind(item) in sheet.masteries else ""
    if mastery.lower() in MASTERIES:
        tags.append(mastery.lower())
    return Attack(
        id=f"{item.id[:33]}:2h" if versatile else item.id,
        name=f"{item.name} (two-handed)" if versatile else item.name,
        ability=ability,  # type: ignore[arg-type]
        proficient=weapon_trained(sheet, item, training),
        bonus=bonus_hit,
        damage=f"{die}{bonus_dmg:+d}" if bonus_dmg else die,
        damage_type=w.damage_type,
        reach=(10 if "reach" in w.properties else 5) if w.melee else None,
        range_normal=w.range_normal if ranged else None,
        range_long=w.range_long if ranged else None,
        mastery=mastery or None,
        source=item.id,
        tags=[*tags, "monk"] if monk else tags,  # type: ignore[list-item]
        extra_damage=item.extra_damage if magic else [],
        effects=item.effects if magic else [],
    )


def weapon_attacks(
    sheet: Sheet, training: str | None = None, martial_arts: str = ""
) -> list[Attack]:
    """One attack per equipped weapon (two for Versatile weapons), ids from the item id;
    a weapon with the Ammunition property also one per magic ammunition equipped."""
    out = []
    ammo = [
        i for i in sheet.inventory if i.kind == "ammo" and i.equipped and i.qty and magic_ammo(i)
    ]
    for item in sheet.inventory:
        if item.equipped and item.weapon is not None:
            attack = weapon_attack(sheet, item, training, martial_arts=martial_arts)
            out.append(attack)
            if item.weapon.versatile:
                out.append(
                    weapon_attack(sheet, item, training, versatile=True, martial_arts=martial_arts)
                )
            if "ammunition" in item.weapon.properties:
                out += [shot(attack, a) for a in ammo]
    light = [
        i for i in sheet.inventory
        if i.equipped and i.weapon is not None and "light" in i.weapon.properties
    ]  # fmt: skip
    if sum(max(1, i.qty) for i in light) >= 2:
        twf = has_feature(sheet, TWO_WEAPON_FIGHTING)
        out += [
            light_extra(weapon_attack(sheet, i, training, martial_arts=martial_arts), twf)
            for i in light
        ]
    return out[:50]


def light_extra(attack: Attack, two_weapon_fighting: bool) -> Attack:
    """The Light property's extra attack, with a different Light weapon after the Attack
    action: a Bonus Action, without a positive ability modifier to its damage (Two-Weapon
    Fighting adds it). With Nick mastered, part of the Attack action: free, once per turn."""
    nick = "nick" in attack.tags
    return attack.model_copy(
        update={
            "id": f"{attack.id[:33]}:lx",
            "name": f"{attack.name} (extra)"[:80],
            "cost": "free" if nick else "bonus",
            "once": nick,
            "add_modifier": two_weapon_fighting,
            "add_negative": True,
            "tags": [*attack.tags, "light_extra"],
        }
    )


def magic_ammo(item: Item) -> bool:
    """Ammunition that changes the shot (Ammunition +1, Ammunition of Dragon Slaying)."""
    return bool(item.bonus_hit or item.bonus_dmg or item.extra_damage or item.effects)


def shot(attack: Attack, ammo: Item) -> Attack:
    """The attack of a ranged weapon firing this magic ammunition: its bonuses added, one of
    it spent per attack (`Attack.ammo`)."""
    die, _, plus = attack.damage.partition("+")
    if "-" in die:
        die, _, minus = die.partition("-")
        plus = str(-int(minus))
    total = (int(plus) if plus else 0) + ammo.bonus_dmg
    return attack.model_copy(
        update={
            "id": f"{attack.id[:17]}:{ammo.id[:18]}",
            "name": f"{attack.name} ({ammo.name})"[:80],
            "bonus": attack.bonus + ammo.bonus_hit,
            "damage": f"{die}{total:+d}" if total else die,
            "extra_damage": [*attack.extra_damage, *ammo.extra_damage][:4],
            "effects": [*attack.effects, *ammo.effects][:4],
            "ammo": ammo.id,
        }
    )


# Spell Scroll (SRD 5.2): save DC and attack bonus by the spell's level.
SCROLL_NUMBERS = {
    0: (13, 5), 1: (13, 5), 2: (13, 5), 3: (15, 7), 4: (15, 7), 5: (17, 9), 6: (17, 9),
    7: (18, 10), 8: (18, 10), 9: (19, 11),
}  # fmt: skip


def scroll_numbers(level: int) -> tuple[int, int]:
    """(save DC, attack bonus) of a Spell Scroll of this spell level."""
    return SCROLL_NUMBERS[max(0, min(9, level))]


def highest_castable(sheet: Sheet) -> int:
    """The highest spell level the character can cast with its slots (Pact Magic included);
    0 = cantrips only, -1 = no Spellcasting at all."""
    sc = sheet.spellcasting
    levels = [int(k) for k, v in sc.slots.items() if v.max]
    if sc.pact and sc.pact.max:
        levels.append(sc.pact.level)
    if levels:
        return max(levels)
    return 0 if sc.ability else -1


def last_charge(charges: dict[str, Any], face: int) -> str:
    """What the d20 rolled on spending an item's last charge does: "destroyed", "lucky"
    (`lucky` charges back) or ""."""
    if charges.get("destroy_on") and face <= charges["destroy_on"]:
        return "destroyed"
    if face == 20 and charges.get("lucky"):
        return "lucky"
    return ""


UNARMED = "unarmed"


def unarmed_strike(sheet: Sheet, martial_arts: str = "") -> Attack:
    """Unarmed Strike (2024): Strength, proficient, 1 + Strength modifier bludgeoning. With
    Martial Arts: Dexterity if better and the Martial Arts die."""
    str_mod, dex_mod = modifier(sheet.abilities.str), modifier(sheet.abilities.dex)
    ability = "dex" if martial_arts and dex_mod > str_mod else "str"
    return Attack(
        id=UNARMED,
        name="Unarmed Strike",
        ability=ability,  # type: ignore[arg-type]
        damage=martial_arts or "1",
        damage_type="bludgeoning",
        reach=5,
        source=UNARMED,
        tags=["unarmed", "monk"] if martial_arts else ["unarmed"],
    )


ITEM_FIELDS = (
    "kind",
    "weight",
    "requires_attunement",
    "weapon",
    "armor",
    "bonus_hit",
    "bonus_dmg",
    "bonus_ac",
    "bonus_save",
    "charges",
    "use",
    "passive",
    "extra_damage",
    "effects",
    "spells",
    "unarmored",
    "consumed",
    "scroll",
    "automation",
    "by_hand",
)


def item_from_entry(
    entry: dict[str, Any], item_id: str, qty: int = 1, base: dict[str, Any] | None = None
) -> Item:
    """A sheet item from a compendium entry; `base` = the base item of a variant ("+1 Weapon"
    on a Longsword), whose weapon or armor data the variant takes."""
    data: dict[str, Any] = {k: entry[k] for k in ITEM_FIELDS if entry.get(k) is not None}
    name = entry["name"]
    if base is not None:
        for k in ("weapon", "armor", "weight"):
            if base.get(k) is not None:
                data[k] = base[k]
        data["kind"] = base["kind"]
        name = f"{entry['name']} ({base['name']})"
    if entry.get("armor_patch") and data.get("armor"):
        # Mithral: the base armor without its Strength requirement and Stealth Disadvantage.
        data["armor"] = {**data["armor"], **entry["armor_patch"]}
    return Item(
        id=item_id,
        ref=entry["key"],
        name=name[:80],
        qty=qty,
        rarity=entry.get("rarity") or "",
        **data,
    )


STACKABLE = ("consumable", "ammo", "gear")


def stack(items: list[Item], new: Item, any_kind: bool = False) -> list[Item]:
    """Add `new`, adding to the quantity of an identical stackable item if there is one.
    `any_kind`: weapons and tools too (starting equipment: the class's and the background's
    Daggers are one pile)."""
    if (any_kind or new.kind in STACKABLE) and new.charges is None:
        for i in items:
            if (i.ref, i.name, i.kind) == (new.ref, new.name, new.kind) and i.charges is None:
                return [
                    i.model_copy(update={"qty": min(9999, i.qty + new.qty)}) if x is i else x
                    for x in items
                ]
    return [*items, new]


def carrying(sheet: Sheet) -> tuple[float, int]:
    """(weight carried in lb, capacity in lb): Str × 15, doubled for Large, halved for Tiny;
    50 coins weigh 1 lb."""
    coins = sum(sheet.currency.model_dump().values())
    weight = sum(i.weight * i.qty for i in sheet.inventory) + coins / 50
    size = {"tiny": 0.5, "large": 2, "huge": 4, "gargantuan": 8}.get(sheet.size, 1)
    return round(weight, 1), int(sheet.abilities.str * 15 * size)


def attuned_count(sheet: Sheet) -> int:
    return sum(1 for i in sheet.inventory if i.attuned)


def uses_inventory(sheet: Sheet) -> bool:
    """AC comes from the inventory once some armor or shield is in it (hand-made sheets without
    armor keep their typed AC)."""
    return bool(sheet.build.classes) or any(i.armor for i in sheet.inventory)


def tweaked(
    sheet: Sheet, attacks: list[Attack]
) -> tuple[list[Attack], dict[str, AttackTweak]]:
    """The attacks with what the player changed on those the sheet makes (weapons, Unarmed
    Strike), and the changes still in use: those of an item no longer carried are dropped."""
    tweaks = sheet.overrides.attacks
    if not tweaks:
        return attacks, tweaks
    carried = {i.id for i in sheet.inventory} | {UNARMED}
    kept = {k: v for k, v in tweaks.items() if k.split(":")[0] in carried}
    out = []
    for a in attacks:
        tw = kept.get(a.id) if a.source else None
        if tw is not None:
            a = Attack.model_validate(a.model_dump() | tw.model_dump(exclude_none=True))
        out.append(a)
    return out, kept


def materialize(
    sheet: Sheet,
    training: str | None = None,
    unarmored: list[tuple[str, int]] | None = None,
    martial_arts: str = "",
) -> Sheet:
    """Write inventory-driven values into the sheet: AC and weapon attacks (and the Unarmed
    Strike of a built character)."""
    attacks = [a for a in sheet.attacks if not a.source]
    attacks = weapon_attacks(sheet, training, martial_arts) + attacks
    if sheet.build.classes:
        attacks.append(unarmed_strike(sheet, martial_arts))
    attacks, tweaks = tweaked(sheet, attacks)
    update: dict = {"attacks": attacks[:50]}
    if tweaks != sheet.overrides.attacks:
        update["overrides"] = sheet.overrides.model_copy(update={"attacks": tweaks})
    if uses_inventory(sheet) or sheet.overrides.ac is not None:
        update["ac"] = max(0, min(40, armor_class(sheet, unarmored).value))
    return sheet.model_copy(update=update)
