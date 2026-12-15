"""UI-agnostic Battleships core model.

Phase 1 provides the rules layer: coordinates, one fixed-length ship per
player, placement validation, shot tracking, hit/miss/sunk detection,
turn-neutral firing and board inspection helpers. It has no GUI or console
input loop; see ``phase1_demo.py`` for a small functional example.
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
from .game import DEFAULT_PLAYER_NAMES, BattleshipGame
from .models import (
    DEFAULT_BOARD_SIZE,
    DEFAULT_SHIP_LENGTH,
    CellState,
    Coordinate,
    CoordinateLike,
    Orientation,
    Ship,
    ShotResult,
)

__all__ = [
    "BattleshipError",
    "BattleshipGame",
    "Board",
    "CellState",
    "Coordinate",
    "CoordinateLike",
    "DEFAULT_BOARD_SIZE",
    "DEFAULT_PLAYER_NAMES",
    "DEFAULT_SHIP_LENGTH",
    "DuplicateShotError",
    "GameOverError",
    "InvalidCoordinateError",
    "InvalidPlacementError",
    "InvalidShotError",
    "Orientation",
    "Ship",
    "ShipAlreadyPlacedError",
    "ShotResult",
    "UnknownPlayerError",
]
