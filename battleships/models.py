"""Value objects and coordinate helpers for the Battleships core model.

The public coordinate system is zero-based: ``Coordinate(0, 0)`` is the
top-left cell, rows grow downwards and columns grow to the right. Algebraic
notation such as ``"B3"`` is also accepted by all board and game methods.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from enum import Enum
from typing import Tuple, Union

from .errors import InvalidCoordinateError

DEFAULT_BOARD_SIZE = 10
DEFAULT_SHIP_LENGTH = 3


@dataclass(frozen=True)
class FleetShip:
    """Specification of one ship in a player's fleet.

    Attributes:
        name: Human-readable ship class name.
        length: Number of contiguous cells the ship occupies.
        decoy: When True, the ship is a mine/decoy. It can be hit but does
            not count toward sinking the fleet.
    """

    name: str
    length: int
    decoy: bool = False


DEFAULT_FLEET: Tuple[FleetShip, ...] = (
    FleetShip("Carrier", 5),
    FleetShip("Battleship", 4),
    FleetShip("Cruiser", 3),
    FleetShip("Submarine", 3),
    FleetShip("Destroyer", 2),
)
DEFAULT_SHIP_LENGTHS: Tuple[int, ...] = tuple(
    ship.length for ship in DEFAULT_FLEET
)

_ALGEBRAIC_PATTERN = re.compile(r"^([A-Za-z]+)([1-9][0-9]*)$")


def _is_int(value: object) -> bool:
    """Return whether value is an integer but not a boolean."""
    return isinstance(value, int) and not isinstance(value, bool)


def _validate_positive_int(value: int, name: str) -> None:
    """Raise ValueError unless value is a positive, non-boolean integer."""
    if not _is_int(value) or value < 1:
        raise ValueError(f"{name} must be a positive integer.")


def column_label_to_index(label: str) -> int:
    """Convert a column label such as ``"A"`` or ``"AA"`` to an index.

    Args:
        label: One or more ASCII letters identifying a column.

    Returns:
        The zero-based column index.

    Raises:
        ValueError: If label is empty or contains a non-letter character.
    """
    if not isinstance(label, str) or not label:
        raise ValueError("A column label must be a non-empty string.")
    index = 0
    for character in label.upper():
        if not "A" <= character <= "Z":
            raise ValueError(f"Invalid column label: {label!r}.")
        index = index * 26 + (ord(character) - ord("A") + 1)
    return index - 1


def column_index_to_label(index: int) -> str:
    """Convert a zero-based column index to a column label.

    Args:
        index: A non-negative column index.

    Returns:
        The corresponding label using ``A``-``Z``, then ``AA``, ``AB``, etc.

    Raises:
        ValueError: If index is not a non-negative integer.
    """
    if not _is_int(index) or index < 0:
        raise ValueError("Column index must be a non-negative integer.")
    characters = []
    index += 1
    while index:
        index, remainder = divmod(index - 1, 26)
        characters.append(chr(ord("A") + remainder))
    return "".join(reversed(characters))


def parse_algebraic(notation: str) -> Tuple[int, int]:
    """Convert algebraic notation to a zero-based ``(row, column)`` pair.

    This helper checks only the shape of the notation, not whether the
    resulting position fits on a particular board. Letters identify the
    column and digits identify the one-based row, so ``"B3"`` becomes
    ``(2, 1)``.

    Args:
        notation: A string such as ``"A1"``, ``"b3"`` or ``"J10"``.

    Returns:
        A ``(row, column)`` tuple.

    Raises:
        InvalidCoordinateError: If notation is not a string or is malformed.
    """
    if not isinstance(notation, str):
        raise InvalidCoordinateError("Coordinate notation must be a string.")
    match = _ALGEBRAIC_PATTERN.match(notation.strip())
    if match is None:
        raise InvalidCoordinateError(
            f"Invalid coordinate notation {notation!r}; expected a column "
            "letter followed by a positive row number (for example, 'B3')."
        )
    column_label, row_text = match.groups()
    row = int(row_text) - 1
    column = column_label_to_index(column_label)
    return row, column


@dataclass(frozen=True)
class Coordinate:
    """A zero-based position on a square Battleships grid.

    Attributes:
        row: Zero-based row index, increasing downwards.
        column: Zero-based column index, increasing to the right.
    """

    row: int
    column: int

    def __post_init__(self) -> None:
        """Validate that row and column are non-negative integers."""
        if not _is_int(self.row) or not _is_int(self.column):
            raise InvalidCoordinateError(
                "Coordinate row and column must be integers, got "
                f"({self.row!r}, {self.column!r})."
            )
        if self.row < 0 or self.column < 0:
            raise InvalidCoordinateError(
                "Coordinate row and column must be non-negative, got "
                f"({self.row}, {self.column})."
            )

    @classmethod
    def from_algebraic(
        cls,
        notation: str,
        board_size: int = DEFAULT_BOARD_SIZE,
    ) -> "Coordinate":
        """Create a coordinate from algebraic notation.

        Args:
            notation: A column letter followed by a one-based row number,
                for example ``"B3"``. Case and surrounding whitespace are
                ignored.
            board_size: Width and height of the board used to validate the
                position. Defaults to 10.

        Returns:
            The coordinate described by notation.

        Raises:
            InvalidCoordinateError: If notation is malformed or outside the
                given board size.
            ValueError: If board_size is not a positive integer.
        """
        _validate_positive_int(board_size, "board_size")
        row, column = parse_algebraic(notation)
        coordinate = cls(row, column)
        if not coordinate.is_within(board_size):
            raise InvalidCoordinateError(
                f"Coordinate {notation.strip()!r} is outside a "
                f"{board_size}x{board_size} board."
            )
        return coordinate

    def to_algebraic(self, board_size: int = DEFAULT_BOARD_SIZE) -> str:
        """Return the coordinate in algebraic notation.

        Args:
            board_size: Width and height of the board used to validate the
                position. Defaults to 10.

        Returns:
            A string such as ``"B3"``.

        Raises:
            InvalidCoordinateError: If this coordinate is outside the given
                board size.
            ValueError: If board_size is not a positive integer.
        """
        _validate_positive_int(board_size, "board_size")
        if not self.is_within(board_size):
            raise InvalidCoordinateError(
                f"Coordinate ({self.row}, {self.column}) is outside a "
                f"{board_size}x{board_size} board."
            )
        label = column_index_to_label(self.column)
        return f"{label}{self.row + 1}"

    def is_within(self, board_size: int) -> bool:
        """Return whether this coordinate fits on a board of the given size.

        Args:
            board_size: Width and height of the board.

        Returns:
            True if both indices are smaller than board_size.

        Raises:
            ValueError: If board_size is not a positive integer.
        """
        _validate_positive_int(board_size, "board_size")
        return self.row < board_size and self.column < board_size

    def to_tuple(self) -> Tuple[int, int]:
        """Return the coordinate as a ``(row, column)`` tuple."""
        return self.row, self.column


CoordinateLike = Union[Coordinate, Tuple[int, int], str]


def coerce_coordinate(value: CoordinateLike, board_size: int) -> Coordinate:
    """Normalize any accepted coordinate form and validate board bounds.

    Args:
        value: A :class:`Coordinate`, a ``(row, column)`` tuple with
            zero-based indices, or algebraic notation such as ``"B3"``.
        board_size: Width and height of the target board.

    Returns:
        A validated :class:`Coordinate`.

    Raises:
        InvalidCoordinateError: If value has an unsupported type, is
            malformed, or lies outside the board.
        ValueError: If board_size is not a positive integer.
    """
    _validate_positive_int(board_size, "board_size")
    if isinstance(value, Coordinate):
        coordinate = value
    elif isinstance(value, str):
        row, column = parse_algebraic(value)
        coordinate = Coordinate(row, column)
    elif isinstance(value, tuple) and len(value) == 2:
        coordinate = Coordinate(value[0], value[1])
    else:
        raise InvalidCoordinateError(
            "A coordinate must be a Coordinate, a (row, column) tuple, or "
            f"algebraic notation such as 'B3'; got {value!r}."
        )
    if not coordinate.is_within(board_size):
        raise InvalidCoordinateError(
            f"Coordinate ({coordinate.row}, {coordinate.column}) is outside "
            f"a {board_size}x{board_size} board."
        )
    return coordinate


class Orientation(str, Enum):
    """Axis along which a ship is laid out."""

    HORIZONTAL = "horizontal"
    VERTICAL = "vertical"

    @classmethod
    def parse(cls, value: Union["Orientation", str]) -> "Orientation":
        """Normalize an orientation value or its shorthand.

        Args:
            value: An :class:`Orientation`, or one of ``"h"``,
                ``"horizontal"``, ``"v"`` or ``"vertical"`` in any case,
                optionally surrounded by whitespace.

        Returns:
            The matching :class:`Orientation` member.

        Raises:
            ValueError: If value is not a recognized orientation.
        """
        if isinstance(value, cls):
            return value
        if isinstance(value, str):
            normalized = value.strip().lower()
            if normalized in ("h", "horizontal"):
                return cls.HORIZONTAL
            if normalized in ("v", "vertical"):
                return cls.VERTICAL
        raise ValueError(
            f"Unknown orientation {value!r}; use 'horizontal'/'h' or "
            "'vertical'/'v'."
        )


@dataclass(frozen=True)
class Ship:
    """A single ship described by its start cell, orientation and length.

    Attributes:
        start: Cell containing the first segment of the ship.
        orientation: Axis along which the remaining segments are placed.
        length: Number of cells occupied by the ship.
        decoy: When True, this is a mine/decoy and does not count toward
            winning.
    """

    start: Coordinate
    orientation: Orientation
    length: int
    decoy: bool = False

    def __post_init__(self) -> None:
        """Validate the types and length of the ship description."""
        if not isinstance(self.start, Coordinate):
            raise TypeError("Ship start must be a Coordinate.")
        if not isinstance(self.orientation, Orientation):
            raise TypeError("Ship orientation must be an Orientation.")
        if not _is_int(self.length) or self.length < 1:
            raise ValueError("Ship length must be a positive integer.")
        if not isinstance(self.decoy, bool):
            raise TypeError("Ship decoy must be a boolean.")

    @property
    def cells(self) -> Tuple[Coordinate, ...]:
        """Return all occupied cells, ordered from the start cell outwards."""
        if self.orientation is Orientation.HORIZONTAL:
            return tuple(
                Coordinate(self.start.row, self.start.column + offset)
                for offset in range(self.length)
            )
        return tuple(
            Coordinate(self.start.row + offset, self.start.column)
            for offset in range(self.length)
        )

    def occupies(self, coordinate: Coordinate) -> bool:
        """Return whether this ship occupies the given coordinate."""
        return coordinate in self.cells


class ShotResult(str, Enum):
    """Outcome of a single shot."""

    MISS = "miss"
    HIT = "hit"
    SUNK = "sunk"

    @property
    def is_hit(self) -> bool:
        """Return True for both HIT and SUNK results."""
        return self in (ShotResult.HIT, ShotResult.SUNK)

    @property
    def is_sunk(self) -> bool:
        """Return True only when the shot sank the ship."""
        return self is ShotResult.SUNK


class CellState(str, Enum):
    """State of a single board cell for inspection and display."""

    EMPTY = "empty"
    SHIP = "ship"
    MISS = "miss"
    HIT = "hit"
