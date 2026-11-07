"""The game server: one class assembled from a mixin per area (see the modules)."""

from app.game.server.actions import ActionsMixin
from app.game.server.base import Connection, GameError, ServerBase
from app.game.server.capture import CaptureMixin
from app.game.server.characters import CharactersMixin
from app.game.server.checks import ChecksMixin
from app.game.server.combat import CombatMixin
from app.game.server.encounters import EncountersMixin
from app.game.server.flow import FlowMixin
from app.game.server.homebrew import HomebrewMixin
from app.game.server.journal import JournalMixin
from app.game.server.messaging import MessagingMixin
from app.game.server.objects import ObjectsMixin
from app.game.server.powers import PowersMixin
from app.game.server.reactions import ReactionsMixin
from app.game.server.session import SessionMixin
from app.game.server.shapes import ShapesMixin
from app.game.server.sheets import SheetsMixin
from app.game.server.world import WorldMixin
from app.game.server.zones import ZonesMixin


class GameServer(
    CaptureMixin,
    ActionsMixin,
    PowersMixin,
    ReactionsMixin,
    ShapesMixin,
    ZonesMixin,
    ChecksMixin,
    FlowMixin,
    SessionMixin,
    ObjectsMixin,
    JournalMixin,
    CharactersMixin,
    SheetsMixin,
    CombatMixin,
    WorldMixin,
    EncountersMixin,
    HomebrewMixin,
    MessagingMixin,
):
    """Authoritative state of the game and the handler of every client message."""


server = GameServer()

__all__ = ["Connection", "GameError", "GameServer", "ServerBase", "server"]
