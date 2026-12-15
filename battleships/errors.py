"""Custom exceptions raised by the Battleships core model.

Every domain-specific error inherits from :class:`BattleshipError`. A future
UI layer can therefore catch this single base class and display rule
violations to the player while still being able to handle specific cases.
"""

from __future__ import annotations


class BattleshipError(Exception):
    """Base class for all errors raised by the Battleships model."""


class InvalidCoordinateError(BattleshipError, ValueError):
    """Raised when a coordinate is malformed or lies outside the board."""


class InvalidPlacementError(BattleshipError, ValueError):
    """Raised when a ship cannot be placed on a board."""


class ShipAlreadyPlacedError(InvalidPlacementError):
    """Raised when a player tries to place a second ship."""


class InvalidShotError(BattleshipError, ValueError):
    """Raised when a shot is not allowed in the current game state."""


class DuplicateShotError(InvalidShotError):
    """Raised when a player targets a cell that was already targeted."""


class GameOverError(InvalidShotError):
    """Raised when a shot is attempted after the game has been decided."""


class UnknownPlayerError(BattleshipError, ValueError):
    """Raised when a player name does not belong to the game."""
