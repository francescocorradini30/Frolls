"""GameServer handlers: class powers that bend other actions (stage 5c).

Metamagic picked when casting a spell, spell slots turned into uses of a resource and back
(Font of Magic, Font of Inspiration), dice added to a failed roll from its combat card
(Bardic Inspiration, Peerless Skill, Seeking Spell) and uses given back when rolling
Initiative (Superior Inspiration). The cases are data (class rules, effect modifiers);
these are the generic blocks.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from app.game import permissions
from app.game import protocol as p
from app.game.server.base import GameError, ServerBase
from app.i18n import L
from app.models import MapObject, Player
from app.rules5e import effects as effects5e
from app.rules5e import modifiers as mods5e
from app.rules5e import rolls as rolls5e
from app.rules5e import sheet as sheet5e
from app.rules5e.sheet import Sheet


@dataclass
class Meta:
    """What the Metamagic options picked for one casting do."""

    names: list[str] = field(default_factory=list)
    cast_as: str = ""
    level_bonus: int = 0
    heighten: bool = False
    # Allies among the targets that succeed on the save (Careful Spell).
    protect: int = 0
    # Damage dice rolled again (Empowered Spell).
    empower: int = 0
    duration_mult: int = 1
    concentration_advantage: bool = False
    range_mult: int = 1
    retype: str = ""
    # What set each of these, for the card notes: "heighten", "protect", "empower",
    # "concentration" -> option name.
    sources: dict[str, str] = field(default_factory=dict)


def _fits(meta: sheet5e.Metamagic, spell: Any) -> bool:
    """Whether a Metamagic option can change this spell."""
    duration = (spell.duration or "").lower()
    checks = {
        "save": bool(spell.save),
        "attack": bool(spell.attack),
        "action": spell.casting_time == "action",
        "damage": bool(spell.damage or any(x.formula for x in spell.extra_damage)),
        "duration": bool(duration) and "instant" not in duration and "round" not in duration,
        "more_targets": spell.upcast_targets > 0,
    }
    return all(checks[n] for n in meta.needs)


def metamagic_options(sheet: Sheet, spell: Any) -> list[sheet5e.Feature]:
    """The sheet's Metamagic options that fit this spell."""
    return [
        f
        for f in sheet.features
        if f.use is not None
        and f.use.kind == "metamagic"
        and f.use.metamagic is not None
        and _fits(f.use.metamagic, spell)
    ]


class PowersMixin(ServerBase):
    # --- Metamagic ---------------------------------------------------------------------

    async def _metamagic(
        self, character: Any, sheet: Sheet, spell: Any, ids: list[str], retype: str | None
    ) -> Meta:
        """Check the picked options against the spell, spend their Sorcery Points and say
        what they do. Only one option per spell, except those that combine."""
        out = Meta()
        if not ids:
            return out
        fitting = {f.id: f for f in metamagic_options(sheet, spell)}
        picked = []
        for i in dict.fromkeys(ids):
            feature = fitting.get(i)
            if feature is None:
                raise GameError("this Metamagic option can't change {name}", name=spell.name)
            picked.append(feature)
        if sum(1 for f in picked if not f.use.metamagic.combines) > 1:  # type: ignore[union-attr]
            raise GameError("only one Metamagic option per spell")
        data = sheet5e.Sheet.model_validate(character.sheet).model_dump()
        for feature in picked:
            use = feature.use
            assert use is not None and use.metamagic is not None
            res = next((r for r in data["resources"] if r["id"] == feature.resource_id), None)
            if use.consume and res is not None:
                if res["used"] + use.amount > res["max"]:
                    raise GameError("not enough Sorcery Points for {name}", name=feature.name)
                res["used"] += use.amount
            m = use.metamagic
            out.names.append(feature.name)
            cha = max(1, sheet5e.ability_mod(sheet, "cha"))
            if m.cast_as:
                out.cast_as = m.cast_as
            if m.level_bonus:
                out.level_bonus = max(out.level_bonus, m.level_bonus)
            if m.save_disadvantage:
                out.heighten = True
                out.sources["heighten"] = feature.name
            if m.protect:
                out.protect = cha
                out.sources["protect"] = feature.name
            if m.reroll_damage:
                out.empower = cha
                out.sources["empower"] = feature.name
            if m.duration_mult > 1:
                out.duration_mult = m.duration_mult
            if m.concentration_advantage and spell.concentration:
                out.concentration_advantage = True
                out.sources["concentration"] = feature.name
            if m.range_mult > 1:
                out.range_mult = m.range_mult
            if m.retype:
                kinds = [t.lower() for t in m.retype]
                if (spell.damage_type or "").lower() in kinds:
                    out.retype = (retype or "").lower() if (retype or "").lower() in kinds else ""
        await self._set_sheet(
            character, data, f"{character.name} used {', '.join(out.names)}"
        )
        return out

    def _empower(self, result: dict[str, Any], meta: Meta | None) -> dict[str, Any]:
        """Empowered Spell: the lowest damage dice rolled again."""
        if meta is None or not meta.empower:
            return result
        out, n = rolls5e.empower(result, meta.empower)
        if n:
            out["text"] = None
        return out

    # --- Spell slots into resources, resources into spell slots --------------------------

    async def _convert(
        self, actor: MapObject, character: Any, use: sheet5e.Use, feature: sheet5e.Feature,
        level: int | None,
    ) -> dict[str, Any]:  # fmt: skip
        """A spell slot of `level` into uses of a resource (Font of Magic), or uses of the
        feature's resource into a spell slot (Creating Spell Slots: only a spent one comes
        back)."""
        if not level:
            raise GameError("which spell slot level?")
        data = sheet5e.Sheet.model_validate(character.sheet).model_dump()
        slots = data["spellcasting"]["slots"]
        slot = slots.get(str(level))
        name = actor.props.get("name") or character.name
        if use.into == "slot":
            cost = use.costs.get(str(level))  # type: ignore[call-overload]
            if not cost:
                raise GameError("{name} can't make a level {level} slot", name=feature.name,
                                level=level)  # fmt: skip
            res = next((r for r in data["resources"] if r["id"] == feature.resource_id), None)
            if res is None or res["used"] + cost > res["max"]:
                raise GameError("no uses of {name} left", name=feature.name)
            if slot is None or slot["used"] <= 0:
                raise GameError("no spent level {level} spell slot to make again", level=level)
            res["used"] += cost
            slot["used"] -= 1
            await self._set_sheet(character, data, f"{name}: {feature.name}")
            return {"effect": L("a level {level} spell slot for {n} points", level=level,
                                n=cost)}  # fmt: skip
        res = next((r for r in data["resources"] if r.get("source") == use.resource), None)
        if res is None:
            raise GameError("{name} has nothing to fill", name=feature.name)
        if use.if_empty and res["used"] < res["max"]:
            raise GameError("{name} only when {resource} has no uses left", name=feature.name,
                            resource=res["name"])  # fmt: skip
        if slot is None or slot["used"] >= slot["max"]:
            raise GameError("no level {slot} spell slots left", slot=level)
        gain = int(use.formula.replace("{slot}", str(level)) or 0)
        back = min(gain, res["used"])
        if not back:
            raise GameError("{name} is already full", name=res["name"])
        slot["used"] += 1
        res["used"] -= back
        await self._set_sheet(character, data, f"{name}: {feature.name}")
        return {"effect": L("level {level} slot into {n} {resource}", level=level, n=back,
                            resource=res["name"])}  # fmt: skip

    # --- Dice added to a failed roll --------------------------------------------------

    def _boost_effects(self, obj: MapObject, roll: mods5e.Roll) -> list[dict[str, Any]]:
        """Card options from the bearer's effects that add a die to this failed roll
        (Bardic Inspiration)."""
        out = []
        for e in self._effects(obj):
            found = mods5e.boosts([(e.name, m) for m in e.modifiers], roll)
            if found:
                out.append({"id": e.id, "name": e.name, "by": obj.id, "cost": "other",
                            "effect": True, "dice": found[0][1]})  # fmt: skip
        return out

    def _miss_options(self, actor: MapObject, row: dict[str, Any]) -> list[dict[str, Any]]:
        """What the attacker may use on an attack roll that missed (not a natural 1): its
        features (Peerless Skill, Seeking Spell) and its effects (Bardic Inspiration)."""
        if row.get("outcome") != "miss" or row.get("ac") is None:
            return []
        sheet = self._sheet_for_token(actor)
        if sheet is None:
            return []
        roll = mods5e.Roll("attack", attack=frozenset(row.get("tags") or []))
        out = []
        for f in sheet.features:
            u = f.use
            if u is None or u.on != "miss" or u.auto or not self._has_uses(sheet, f):
                continue
            if u.attack and not u.attack.matches(roll):
                continue
            out.append({"id": f.id, "name": f.name, "by": actor.id, "cost": u.cost})
        return out + self._boost_effects(actor, roll)

    async def _miss_option(self, player: Player, msg: p.CombatOption) -> None:
        """A die added to a missed attack roll, or the d20 rolled again: if the attack now
        hits, its damage (and the effects of a spell) as on a hit. One more step of the
        card."""
        row = await self._load_card(msg.card_id)
        roll = dict(row.roll or {})
        card = dict(roll["card"])
        rows = [dict(r) for r in card["rows"]]
        self._check_live(card)
        if msg.row is not None and msg.row < len(rows):
            r = rows[msg.row]
        else:
            r = next((x for x in rows if x.get("token_id") == msg.target_id), {})
        option = next((o for o in r.get("options") or [] if o["id"] == msg.feature_id), None)
        user = self.objects.get(option["by"]) if option else None
        target = self.objects.get(r.get("token_id") or "")
        if option is None or user is None or target is None:
            raise GameError("this feature can't be used here")
        if not permissions.controls(player, user):
            raise GameError(
                "only who controls {name} can do that", name=user.props.get("name") or ""
            )
        sheet = self._sheet_for_token(user)
        feature = (
            next((f for f in sheet.features if f.id == msg.feature_id), None) if sheet else None
        )
        name = user.props.get("name") or "Token"
        summary = f"{name} uses {option['name']}"
        async with self._action("combat.option", summary, True) as cap:
            cap.card_ids.append(row.id)
            cap.fold = []
            cap.dealer = user.id
            ac = int(r["ac"])
            natural = int(r.get("natural") or 0)
            total = int(r.get("total") or 0)
            if option.get("effect"):
                die = _roll_dict(str(option.get("dice") or "0"))
                await self._drop_effects({user.id: [option["id"]]}, summary)
                total += int(die["total"])
                added = L("{total} (+{die})", total=total, die=int(die["total"]))
            elif feature is not None and feature.use is not None and sheet is not None:
                await self._spend_feature(user, feature, summary)
                if feature.use.cost == "reaction":
                    await self._spend(user, "reaction", sheet)
                if feature.use.kind == "reroll":
                    die = _roll_dict("1d20")
                    natural = int(die["total"])
                    total = total - int(r.get("natural") or 0) + natural
                    added = L("{total} (d20 again: {die})", total=total, die=natural)
                else:
                    formula = _use_formula(feature.use.formula, sheet, feature.use.vars)
                    die = _roll_dict(formula or "0")
                    total += int(die["total"])
                    added = L("{total} (+{die})", total=total, die=int(die["total"]))
            else:
                raise GameError("this feature can't be used here")
            roll["inline"] = [*(roll.get("inline") or []), die]
            r["total"] = total
            r.pop("options", None)
            crit = natural >= 20
            if natural != 1 and (crit or total >= ac):
                r["outcome"] = "critical hit" if crit else "hit"
                note = L("{feature}: {result}: hits", feature=option["name"], result=added)
                parts = []
                rule = self.option_or("crit_rule", "double")
                for formula, damage_type in r.pop("on_hit", []) or []:
                    f = rolls5e.critical(formula, rule) if crit else formula
                    dealt = _roll_dict(f)
                    roll["inline"] = [*roll["inline"], dealt]
                    parts.append({"roll": len(roll["inline"]) - 1, "formula": f,
                                  "type": damage_type, "total": int(dealt["total"])})  # fmt: skip
                r["damage"] = parts
                attacker = self.objects.get(card.get("actor_id") or "")
                once = r.pop("on_hit_once", []) or []
                if attacker is not None and once:
                    self._mark_once(attacker, once)
                if parts:
                    await self._hurt(
                        target, r, [(d["total"], d["type"]) for d in parts], False, crit
                    )
                for e in r.pop("on_hit_effects", []) or []:
                    effect = effects5e.Effect.model_validate(e)
                    await self._add_effect(effect, [self.objects[target.id]], user)
                    r["added"] = sorted({*r.get("added", []), *effects5e.gives(effect)})
                    r["effect"] = effect.name
            else:
                note = L("{feature}: {result}: still misses", feature=option["name"],
                         result=added)  # fmt: skip
                r.pop("on_hit", None)
                r.pop("on_hit_once", None)
                r.pop("on_hit_effects", None)
            notes, cap.fold = cap.fold, None
            seq = self.seq + 1
        r["notes"] = [*r.get("notes", []), note]
        card["notes"] = [*card.get("notes", []), *notes]
        await self._store_turned(row, roll, card, rows, seq)

    async def _boost_save(
        self,
        row: Any,
        roll: dict[str, Any],
        card: dict[str, Any],
        rows: list[dict[str, Any]],
        r: dict[str, Any],
        target: MapObject,
        option: dict[str, Any],
    ) -> None:
        """An effect's die added to a failed save (Bardic Inspiration): the effect ends; a
        success turns the row around."""
        save = card.get("save") or {}
        name = target.props.get("name") or "Token"
        summary = f"{name} uses {option['name']}"
        async with self._action("combat.option", summary, True) as cap:
            cap.card_ids.append(row.id)
            die = _roll_dict(str(option.get("dice") or "0"))
            roll["inline"] = [*(roll.get("inline") or []), die]
            await self._drop_effects({target.id: [option["id"]]}, summary)
            total = int(r.get("total") or 0) + int(die["total"])
            text = L("{total} (+{die})", total=total, die=int(die["total"]))
            success = "total" in r and total >= int(save.get("dc") or 99)
            r["total"] = total
            if success:
                # The die's effect is gone already: it isn't one the save gave.
                r["before"]["effects"] = [x for x in r["before"]["effects"] if x != option["id"]]
                await self._turn_save(self.objects[target.id], card, r, summary)
                note = L("{feature}: {result}: succeeds", feature=option["name"], result=text)
            else:
                r["options"] = [o for o in r.get("options") or [] if o["id"] != option["id"]]
                if not r["options"]:
                    r.pop("options")
                note = L("{feature}: {result}: still fails", feature=option["name"], result=text)
            seq = self.seq + 1
        r["notes"] = [*r.get("notes", []), note]
        await self._store_turned(row, roll, card, rows, seq)

    # --- Initiative -----------------------------------------------------------------------

    async def _on_initiative(self, obj: MapObject) -> None:
        """Triggers of the creature that fire when it rolls Initiative: resources given
        back up to a number of uses left (Superior Inspiration)."""
        character = self._represented(obj)
        sheet = self._sheet_for_token(obj)
        if character is None or sheet is None or not character.sheet:
            return
        data = sheet5e.Sheet.model_validate(character.sheet).model_dump()
        changed = False
        for e in self._modded(obj, sheet):
            for t in e.triggers:
                if t.on != "initiative" or not t.regain:
                    continue
                res = next((r for r in data["resources"] if r.get("source") == t.regain), None)
                if res is None:
                    continue
                left = res["max"] - res["used"]
                if left < t.up_to:
                    res["used"] = max(0, res["max"] - t.up_to)
                    changed = True
        if changed:
            await self._set_sheet(character, data, f"{character.name}: uses back on Initiative")


def _roll_dict(formula: str) -> dict[str, Any]:
    from app.game.server.actions import _roll

    return _roll(formula)


def _use_formula(formula: str, sheet: Sheet, variables: dict[str, Any]) -> str:
    from app.rules5e.sheet import use_formula as fill

    return fill(formula, sheet, variables)
