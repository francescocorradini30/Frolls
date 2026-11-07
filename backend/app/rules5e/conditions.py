"""Conditions (SRD 5.2 rules glossary), as data.

Each condition is a `ConditionDef`: the conditions it includes (Unconscious includes
Incapacitated and Prone) and its `Modifier` blocks, the same blocks effects are made of.
The rolls, the damage, the speed and what a creature can still do read these blocks; the
code never asks "is it prone?". Exhaustion has blocks per level instead.

A status on a token (`props.statuses`) names a condition. An effect that gives a condition
(Grappled from a grapple, Charmed from a spell) records its creator, so blocks filtered on
the condition's source (attacks against someone other than the grappler) can tell.

Not automatic (the GM decides): what needs sight or hearing (Blinded and Deafened checks,
Frightened only while the source is in sight, Invisible against someone who sees it),
moving closer to what frightens you, a Prone creature crawling.
"""

from typing import Annotated, Any

from pydantic import BaseModel, Field

from app.rules5e import defs
from app.rules5e import modifiers as mods5e
from app.rules5e.modifiers import Modifier, Sourced

Name = Annotated[str, Field(min_length=1, max_length=30)]


class ConditionDef(BaseModel):
    key: Name
    name: Annotated[str, Field(min_length=1, max_length=60)]
    # Conditions it includes.
    implies: Annotated[list[Name], Field(max_length=10)] = []
    modifiers: Annotated[list[Modifier], Field(max_length=30)] = []
    # Blocks whose value is multiplied by the level (Exhaustion).
    per_level: Annotated[list[Modifier], Field(max_length=10)] = []


def _m(kind: str, rolls: list[str] | None = None, against: bool = False, **rest: Any) -> dict:
    filter_ = {"rolls": rolls or [], **rest.pop("filter", {})}
    return {"kind": kind, "against": against, "filter": filter_, **rest}


STR_DEX_SAVES_FAIL = _m("auto_fail", ["save"], filter={"abilities": ["str", "dex"]})
ATTACKED_WITH_ADVANTAGE = _m("advantage", ["attack"], against=True)
SPEED_0 = {"kind": "speed_set", "value": 0}
AUTO_CRIT_NEAR = _m("auto_crit", ["attack"], against=True, filter={"range": "near"})


def _def(key: str, name: str, implies: list[str] | None = None, **rest: Any) -> ConditionDef:
    return ConditionDef.model_validate({"key": key, "name": name, "implies": implies or [], **rest})


# SRD 5.2 conditions, plus Dead (a status, not a condition: nothing it does can be undone
# by healing).
CONDITIONS: dict[str, ConditionDef] = {d.key: d for d in [
    _def("blinded", "Blinded", modifiers=[
        ATTACKED_WITH_ADVANTAGE, _m("disadvantage", ["attack"])]),
    _def("charmed", "Charmed", modifiers=[
        _m("cant", ["attack"], types=["attack"], filter={"other": "source"})]),
    _def("deafened", "Deafened"),
    _def("exhaustion", "Exhaustion", per_level=[
        _m("roll_bonus", ["attack", "check", "save"], value=-2),
        {"kind": "speed_bonus", "value": -5}]),
    _def("frightened", "Frightened", modifiers=[_m("disadvantage", ["attack", "check"])]),
    _def("grappled", "Grappled", modifiers=[
        SPEED_0, _m("disadvantage", ["attack"], filter={"other": "not_source"})]),
    _def("incapacitated", "Incapacitated", modifiers=[
        {"kind": "cant", "types": ["actions", "bonus_actions", "reactions", "concentrate"]},
        _m("disadvantage", ["initiative"])]),
    _def("invisible", "Invisible", modifiers=[
        _m("advantage", ["attack", "initiative"]),
        _m("disadvantage", ["attack"], against=True)]),
    _def("paralyzed", "Paralyzed", ["incapacitated"], modifiers=[
        SPEED_0, STR_DEX_SAVES_FAIL, ATTACKED_WITH_ADVANTAGE, AUTO_CRIT_NEAR]),
    _def("petrified", "Petrified", ["incapacitated"], modifiers=[
        SPEED_0, STR_DEX_SAVES_FAIL, ATTACKED_WITH_ADVANTAGE,
        {"kind": "resist", "types": ["all"]},
        {"kind": "condition_immunity", "types": ["poisoned"]}]),
    _def("poisoned", "Poisoned", modifiers=[_m("disadvantage", ["attack", "check"])]),
    _def("prone", "Prone", modifiers=[
        _m("disadvantage", ["attack"]),
        _m("advantage", ["attack"], against=True, filter={"range": "near"}),
        _m("disadvantage", ["attack"], against=True, filter={"range": "far"})]),
    _def("restrained", "Restrained", modifiers=[
        SPEED_0, ATTACKED_WITH_ADVANTAGE, _m("disadvantage", ["attack"]),
        _m("disadvantage", ["save"], filter={"abilities": ["dex"]})]),
    _def("stunned", "Stunned", ["incapacitated"], modifiers=[
        STR_DEX_SAVES_FAIL, ATTACKED_WITH_ADVANTAGE]),
    _def("unconscious", "Unconscious", ["incapacitated", "prone"], modifiers=[
        SPEED_0, STR_DEX_SAVES_FAIL, ATTACKED_WITH_ADVANTAGE, AUTO_CRIT_NEAR]),
    _def("dead", "Dead", ["incapacitated"], modifiers=[SPEED_0]),
]}  # fmt: skip

Table = dict[str, ConditionDef]
# The last game table made: (the GM's data it was made from, the table).
_made: tuple[Any, Table] | None = None


def current() -> Table:
    """The game's conditions: the SRD ones with the GM's versions (`defs`)."""
    global _made
    edited = defs.conditions()
    if not edited:
        return CONDITIONS
    if _made is not None and _made[0] is edited:
        return _made[1]
    table = dict(CONDITIONS)
    for key, data in edited.items():
        if key in CONDITIONS:
            table[key] = ConditionDef.model_validate({**data, "key": key})
    _made = (edited, table)
    return table


def expand(
    statuses: frozenset[str] | set[str] | list[str], table: Table | None = None
) -> list[str]:
    """The statuses with every condition they include, each once, in order; without the
    conditions one of them makes the creature immune to (Petrified: Poisoned)."""
    table = table or current()
    out: list[str] = []

    def add(key: str, depth: int = 0) -> None:
        if key in out or depth > 5:
            return
        out.append(key)
        for k in table[key].implies if key in table else []:
            add(k, depth + 1)

    for s in sorted(statuses):
        add(s)
    immune = {
        t.lower()
        for k in out
        if k in table
        for m in table[k].modifiers
        if m.kind == "condition_immunity"
        for t in m.types
    }
    return [k for k in out if k not in immune]


def _origins(statuses: frozenset[str] | set[str] | list[str], table: Table) -> dict[str, str]:
    """For each included condition, the status that brought it (Stunned for the
    Incapacitated of a stunned creature), so reasons name what is on the token."""
    out: dict[str, str] = {}

    def walk(key: str, root: str, depth: int = 0) -> None:
        if depth > 5 or key not in table:
            return
        for k in table[key].implies:
            if k not in statuses and k not in out:
                out[k] = root
            walk(k, root, depth + 1)

    for s in sorted(statuses):
        walk(s, s)
    return out


def sourced(
    statuses: frozenset[str] | set[str] | list[str],
    sources: dict[str, set[str]] | None = None,
    other: str | None = None,
    exhaustion: int = 0,
    table: Table | None = None,
) -> Sourced:
    """Every modifier of the bearer's conditions, named after the condition. `sources`:
    who gave each condition (token ids); `other`: the other creature of the roll, for the
    blocks filtered on the source. Exhaustion counts `exhaustion` levels."""
    table = table or current()
    items: list[tuple[str, Modifier, set[str]]] = []
    origin = _origins(statuses, table)
    for key in expand(statuses, table):
        if key in table:
            name = origin.get(key, key)
            items += [(name, m, (sources or {}).get(key, set())) for m in table[key].modifiers]
    if exhaustion > 0 and "exhaustion" in table:
        for m in table["exhaustion"].per_level:
            items.append(
                ("exhaustion", m.model_copy(update={"value": m.value * exhaustion}), set())
            )
    return mods5e.for_other(items, other)


def sources_of(effects: list[Any]) -> dict[str, set[str]]:
    """Who gave each condition, from the effects that give conditions (their creators)."""
    out: dict[str, set[str]] = {}
    for e in effects:
        source = getattr(e, "source", None) or (e.ending.of if e.ending else None)
        if not source:
            continue
        for m in e.modifiers:
            if m.kind == "condition":
                for t in m.types:
                    out.setdefault(t.lower(), set()).add(source)
    return out


def exhaustion_penalty(level: int, table: Table | None = None) -> int:
    """What Exhaustion takes off every d20 test at this level."""
    table = table or current()
    defn = table.get("exhaustion")
    if defn is None:
        return 0
    return level * sum(m.value for m in defn.per_level if m.kind == "roll_bonus")


def cant(statuses: frozenset[str] | set[str] | list[str], what: str) -> str | None:
    """The condition that keeps the creature from doing `what` (actions, reactions,
    concentrate…), if any."""
    return mods5e.cant(sourced(statuses), what)


def dump(table: Table | None = None) -> list[dict[str, Any]]:
    """The table for the clients (speed, what a creature can do, the condition list)."""
    return [d.model_dump() for d in (table or current()).values()]
