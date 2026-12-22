"""Game options: every switch the GM can turn, in one catalog.

The catalog is the single source of truth: the server validates changes against it, sends
it to the clients (the GM's Game settings panel is drawn from it) and reads the values with
their defaults. A new switch is one `Option` here; the code that uses it reads
`GameServer.option(key)`. Values live in `games.settings`, next to `round` and `measurement`.
"""

from dataclasses import dataclass
from typing import Any, Literal

from app.i18n import tr

Kind = Literal["bool", "choice", "int"]


@dataclass(frozen=True)
class Option:
    key: str
    section: str
    label: str
    help: str
    default: Any
    kind: Kind = "bool"
    # For "choice": (value, label) pairs.
    choices: tuple[tuple[str, str], ...] = ()
    # For "int".
    min: int = 0
    max: int = 99

    def valid(self, value: Any) -> bool:
        if self.kind == "bool":
            return isinstance(value, bool)
        if self.kind == "choice":
            return value in {c for c, _ in self.choices}
        return (
            isinstance(value, int) and not isinstance(value, bool) and self.min <= value <= self.max
        )

    def as_dict(self, locale: str | None = None) -> dict[str, Any]:
        return {
            "key": self.key,
            "section": tr(locale, self.section),
            "label": tr(locale, self.label),
            "help": tr(locale, self.help),
            "default": self.default,
            "kind": self.kind,
            "choices": [[value, tr(locale, label)] for value, label in self.choices],
            "min": self.min,
            "max": self.max,
        }


# Who a rule stops: players (the GM may break it), everyone, no one (a warning only).
STRICT = (
    ("players", "Players only (not the GM)"),
    ("everyone", "Everyone"),
    ("off", "No one (only a warning)"),
)

SECTIONS = ("Automation", "Combat", "House rules", "Visibility", "Characters")

CATALOG: tuple[Option, ...] = (
    Option(
        "npc_hp",
        "Visibility",
        "Monsters' hit points, for players",
        'Tokens that no player controls. With "How hurt they look" players see the bar in '
        "quarters, never the numbers.",
        "status",
        "choice",
        (("hidden", "Hidden"), ("status", "How hurt they look"), ("full", "Numbers")),
    ),
    Option(
        "show_monster_ac",
        "Visibility",
        "Show monsters' AC on attack cards",
        "Off: players see Hit or Miss but not the number they rolled against.",
        False,
    ),
    Option(
        "hide_monster_rolls",
        "Visibility",
        "Hide monster dice",
        "Players see the result of a monster's attack (hit, miss, damage) but not the dice, "
        "as behind a GM screen.",
        True,
    ),
    Option(
        "advancement",
        "Characters",
        "How characters level up",
        "Free: Level up is always there. Experience points: when the character's XP reach the "
        "next level (SRD table). Milestones: when the GM grants a level. The GM can always "
        "level up a character.",
        "free",
        "choice",
        (("free", "Freely"), ("xp", "Experience points"), ("milestone", "Milestones")),
    ),
    Option(
        "encounter_reveal_starts_combat",
        "Automation",
        "Revealing an encounter starts combat",
        "On: Reveal on a prepared encounter shows its monsters and puts them in the tracker "
        "with the player characters on the page, rolling initiative.",
        True,
    ),
    Option(
        "show_auras",
        "Visibility",
        "Draw auras on the map",
        "Auras of creatures (Fire Aura, Aura of Protection) as rings around their tokens, "
        "while they work.",
        "all",
        "choice",
        (("all", "For everyone"), ("gm", "For the GM only"), ("off", "Never")),
    ),
    Option(
        "show_adds_to_journal",
        "Visibility",
        "Showing a handout shares it",
        "On: a handout shown to players also appears in their journal, to read again later.",
        False,
    ),
    Option(
        "group_check_rule",
        "Automation",
        "A group check succeeds when",
        "A check the GM asks of several creatures with a DC gets a group result. The rules: "
        "the group succeeds if at least half of them succeed.",
        "half",
        "choice",
        (
            ("half", "At least half succeed"),
            ("all", "Everyone succeeds"),
            ("none", "No group result"),
        ),
    ),
    Option(
        "players_roll",
        "Automation",
        "Players roll their own saving throws",
        "On: a player whose character must save gets a Roll prompt, and the result applies "
        "when they click (the GM can roll the rest). Off, or when the player is offline: "
        "rolled for them like the monsters'. Monsters always roll at once.",
        True,
    ),
    Option(
        "auto_cover",
        "Automation",
        "Cover from creatures in the way",
        "On: a creature between the attacker and the target gives it Half Cover (+2 AC), "
        "unless the attacker chose better cover by hand. Walls and objects stay by hand.",
        True,
    ),
    Option(
        "flanking",
        "House rules",
        "Flanking",
        "Optional rule: a melee attacker and an ally on opposite sides of an enemy flank it.",
        "off",
        "choice",
        (("off", "Off"), ("advantage", "Advantage"), ("bonus", "+2 to hit")),
    ),
    Option(
        "crit_rule",
        "House rules",
        "Critical hit damage",
        "Rules as written: roll the damage dice twice. Max + roll: one set of dice at their "
        "maximum plus one rolled set.",
        "double",
        "choice",
        (("double", "Roll the dice twice (rules)"), ("max", "Max dice + roll")),
    ),
    Option(
        "initiative_mode",
        "Combat",
        "Initiative",
        "Individual: every creature rolls. Same monsters together: identical monsters share "
        "one roll. Sides: one roll for the players' side and one for the GM's, the higher side "
        "acts first.",
        "grouped",
        "choice",
        (("individual", "Individual"), ("grouped", "Same monsters together"), ("sides", "Sides")),
    ),
    Option(
        "initiative_reroll",
        "Combat",
        "Reroll initiative every round",
        "At the start of each round everyone rolls initiative again.",
        False,
    ),
    Option(
        "track_movement",
        "Combat",
        "Track movement",
        "Count the distance moved by the creature whose turn it is and show what is left of its "
        "speed.",
        True,
    ),
    Option(
        "action_limit",
        "Combat",
        "Who is stopped from acting twice",
        "In combat, a second action, bonus action or reaction in the same turn (beyond those a "
        "feature grants, like Action Surge) is refused; otherwise the card shows a warning.",
        "players",
        "choice",
        STRICT,
    ),
    Option(
        "reach_limit",
        "Combat",
        "Who is stopped from attacking out of reach",
        "A melee attack beyond its reach or a ranged attack beyond its long range is refused; "
        "otherwise it is rolled with a warning.",
        "players",
        "choice",
        STRICT,
    ),
    Option(
        "movement_limit",
        "Combat",
        "Who is stopped from moving beyond Speed",
        "In combat, the creature whose turn it is can't be moved farther than its Speed (doubled "
        "by each Dash). Needs Track movement.",
        "players",
        "choice",
        STRICT,
    ),
    Option(
        "skip_defeated",
        "Combat",
        "Skip defeated creatures",
        "Next turn jumps over monsters at 0 hit points and dead creatures.",
        True,
    ),
    Option(
        "opportunity_prompts",
        "Automation",
        "Offer opportunity attacks",
        "During combat, when a creature leaves a hostile creature's reach without "
        "Disengaging, that creature's controller gets an Attack button (it never blocks the "
        "move).",
        True,
    ),
    Option(
        "auto_apply",
        "Automation",
        "Apply attack and spell results",
        "Auto: hits, damage, healing and failed saves are applied at once, with an Undo button "
        "on the chat card. Confirm: everything is rolled and computed, the GM clicks Apply. "
        "Manual: only buttons in chat, anyone applies by hand.",
        "auto",
        "choice",
        (
            ("auto", "Automatically, with Undo"),
            ("confirm", "After the GM confirms"),
            ("manual", "By hand"),
        ),
    ),
    Option(
        "potion_action",
        "House rules",
        "Drinking or giving a potion takes",
        "SRD 5.2: a Bonus Action. Many tables still play it as an action (the 2014 rule).",
        "bonus",
        "choice",
        (("bonus", "A Bonus Action (SRD 5.2)"), ("action", "An action")),
    ),
    Option(
        "player_claim",
        "Characters",
        "Players can claim an unassigned character",
        "A player without a character sees the player characters nobody plays yet in the "
        "Journal and can take one.",
        True,
    ),
    Option(
        "player_creation",
        "Characters",
        "Players create and level up their own characters",
        "Off: only the GM builds characters and grants levels.",
        True,
    ),
    Option(
        "player_homebrew",
        "Characters",
        "Players write their own species, backgrounds, subclasses and feats",
        "In the creation wizard and the level up; the GM finds them in Homebrew and can edit them.",
        True,
    ),
    Option(
        "ability_scores",
        "Characters",
        "Ability score methods",
        "Standard array and point buy are always allowed.",
        "standard",
        "choice",
        (
            ("standard", "Standard array or point buy"),
            ("roll", "Also 4d6 (rolled in chat)"),
            ("any", "Also typed by hand"),
        ),
    ),
    Option(
        "point_buy_max",
        "Characters",
        "Point buy: highest score",
        "15 is the rule; above it a score costs more (16 = 11, 17 = 13, 18 = 16 points).",
        15,
        "int",
        min=15,
        max=18,
    ),
    Option(
        "point_buy_points",
        "Characters",
        "Point buy: points to spend",
        "27 is the rule.",
        27,
        "int",
        min=10,
        max=60,
    ),
    Option(
        "start_level",
        "Characters",
        "Starting level for new characters",
        "The level the creation wizard starts from.",
        1,
        "int",
        min=1,
        max=20,
    ),
    Option(
        "hp_on_level",
        "Characters",
        "Hit points when levelling up",
        "Average: half the die + 1. Roll: the server rolls the die in chat.",
        "average",
        "choice",
        (("average", "Average"), ("roll", "Roll"), ("choice", "The player chooses")),
    ),
    Option(
        "encumbrance",
        "Characters",
        "Track carrying capacity",
        "Strength × 15 lb (×2 Large, ½ Tiny), 50 coins weigh 1 lb. The inventory shows the "
        "load, red when over capacity.",
        False,
    ),
)

# Drafted switches, moved into CATALOG as their features are built.
PLANNED: tuple[Option, ...] = (
    # --- Automation ---------------------------------------------------------
    # --- Combat -------------------------------------------------------------
    # --- House rules ----------------------------------------------------------
    # --- Visibility -----------------------------------------------------------
)

BY_KEY = {o.key: o for o in CATALOG}


def value(settings: dict[str, Any], key: str) -> Any:
    option = BY_KEY[key]
    v = settings.get(key, option.default)
    return v if option.valid(v) else option.default


def validate(patch: dict[str, Any]) -> str | None:
    """Why the patch is invalid, if it is."""
    for key, v in patch.items():
        option = BY_KEY.get(key)
        if option is None:
            return f"unknown option {key}"
        if not option.valid(v):
            return f"invalid value for {option.label}"
    return None


def catalog(locale: str | None = None) -> list[dict[str, Any]]:
    """The options for the client in its language, grouped by section in panel order."""
    ordered = sorted(CATALOG, key=lambda o: SECTIONS.index(o.section))
    return [o.as_dict(locale) for o in ordered]
