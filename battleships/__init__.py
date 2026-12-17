"""Battleships core model and UI-agnostic game flows.

Phase 1 provides the rules layer: coordinates, one fixed-length ship per
player, placement validation, shot tracking, hit/miss/sunk detection,
turn-neutral firing and board inspection helpers. Phase 2 adds the
sequential :class:`PlacementSession`, and Phase 3 adds the alternating
:class:`FiringSession` turn manager. The Tkinter interface lives separately
in :mod:`battleships.gui`.
"""

from .board import Board
from .errors import (
    BattleshipError,
    DuplicateShotError,
    GameOverError,
    InvalidCoordinateError,
    InvalidPlacementError,
    InvalidShotError,
    ShipAlreadyPlacedError,
    UnknownPlayerError,
)
from .firing import FiringPhase, FiringSession, ShotOutcome
from .game import DEFAULT_PLAYER_NAMES, BattleshipGame
from .models import (
    DEFAULT_BOARD_SIZE,
    DEFAULT_FLEET,
    DEFAULT_SHIP_LENGTH,
    DEFAULT_SHIP_LENGTHS,
    CellState,
    Coordinate,
    CoordinateLike,
    FleetShip,
    Orientation,
    Ship,
    ShotResult,
)
from .placement import (
    DEFAULT_PLACEMENT_PLAYERS,
    PlacementPhase,
    PlacementPreview,
    PlacementSession,
)

__all__ = [
    "BattleshipError",
    "BattleshipGame",
    "Board",
    "CellState",
    "Coordinate",
    "CoordinateLike",
    "DEFAULT_BOARD_SIZE",
    "DEFAULT_FLEET",
    "DEFAULT_PLACEMENT_PLAYERS",
    "DEFAULT_PLAYER_NAMES",
    "DEFAULT_SHIP_LENGTH",
    "DEFAULT_SHIP_LENGTHS",
    "DuplicateShotError",
    "FiringPhase",
    "FiringSession",
    "FleetShip",
    "GameOverError",
    "InvalidCoordinateError",
    "InvalidPlacementError",
    "InvalidShotError",
    "Orientation",
    "PlacementPhase",
    "PlacementPreview",
    "PlacementSession",
    "Ship",
    "ShipAlreadyPlacedError",
    "ShotOutcome",
    "ShotResult",
    "UnknownPlayerError",
]
