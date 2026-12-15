"""Board state: ship placement, shot resolution and inspection helpers.

A :class:`Board` owns one fixed-size ship and records every shot fired at it.
It contains no input/output code and knows nothing about turns, which keeps
the rules reusable from any future CLI or graphical interface.
"""

from __future__ import annotations

from types import MappingProxyType
from typing import Dict, FrozenSet, Mapping, Optional, Union

from .errors import (
    DuplicateShotError,
    InvalidCoordinateError,
    InvalidPlacementError,
    InvalidShotError,
    ShipAlreadyPlacedError,
)
from .models import (
    DEFAULT_BOARD_SIZE,
    DEFAULT_SHIP_LENGTH,
    CellState,
    Coordinate,
    CoordinateLike,
    Orientation,
    ShotResult,
    Ship,
    _validate_positive_int,
    coerce_coordinate,
    column_index_to_label,
)

_WATER_SYMBOL = "."
_SHIP_SYMBOL = "S"
_MISS_SYMBOL = "O"
_HIT_SYMBOL = "X"


class Board:
    """One player's board with a single fixed-length ship.

    Args:
        size: Width and height of the square grid. Defaults to 10.
        ship_length: Fixed number of cells occupied by the ship. Defaults to 3.

    Raises:
        ValueError: If the dimensions are not positive integers or if the
            ship is longer than the board.
    """

    def __init__(
        self,
        size: int = DEFAULT_BOARD_SIZE,
        ship_length: int = DEFAULT_SHIP_LENGTH,
    ) -> None:
        """Create an empty board and validate its fixed dimensions."""
        _validate_positive_int(size, "Board size")
        _validate_positive_int(ship_length, "Ship length")
        if ship_length > size:
            raise ValueError(
                f"Ship length ({ship_length}) cannot exceed board size "
                f"({size})."
            )
        self._size = size
        self._ship_length = ship_length
        self._ship: Optional[Ship] = None
        self._ship_cells: FrozenSet[Coordinate] = frozenset()
        self._shots: Dict[Coordinate, ShotResult] = {}
        self._shots_view: Mapping[Coordinate, ShotResult] = MappingProxyType(
            self._shots
        )

    @property
    def size(self) -> int:
        """Width and height of the board."""
        return self._size

    @property
    def ship_length(self) -> int:
        """Fixed length of this board's ship."""
        return self._ship_length

    @property
    def ship(self) -> Optional[Ship]:
        """The placed ship, or None if placement has not happened yet."""
        return self._ship

    @property
    def has_ship(self) -> bool:
        """Return whether a ship has been placed on this board."""
        return self._ship is not None

    @property
    def shots(self) -> Mapping[Coordinate, ShotResult]:
        """Read-only mapping of every targeted cell to its recorded result."""
        return self._shots_view

    @property
    def hits(self) -> FrozenSet[Coordinate]:
        """Cells of the ship that have been hit, including sunk cells."""
        return frozenset(
            coordinate
            for coordinate, result in self._shots.items()
            if result.is_hit
        )

    @property
    def misses(self) -> FrozenSet[Coordinate]:
        """Cells that were targeted without hitting the ship."""
        return frozenset(
            coordinate
            for coordinate, result in self._shots.items()
            if result is ShotResult.MISS
        )

    @property
    def is_sunk(self) -> bool:
        """Return whether the ship has been placed and all its cells hit."""
        if self._ship is None:
            return False
        return len(self.hits) == self._ship.length

    @property
    def remaining_ship_cells(self) -> int:
        """Number of ship cells that have not been hit yet."""
        if self._ship is None:
            return 0
        return self._ship.length - len(self.hits)

    def place_ship(
        self,
        start: CoordinateLike,
        orientation: Union[Orientation, str] = Orientation.HORIZONTAL,
    ) -> Ship:
        """Place this board's single ship.

        The ship starts at ``start`` and extends rightwards for a horizontal
        orientation or downwards for a vertical orientation.

        Args:
            start: Start cell as a :class:`Coordinate`, a zero-based
                ``(row, column)`` tuple, or algebraic notation such as
                ``"B2"``.
            orientation: An :class:`Orientation` or one of ``"h"``,
                ``"horizontal"``, ``"v"``, ``"vertical"`` (case-insensitive).

        Returns:
            The newly placed, immutable :class:`Ship`.

        Raises:
            ShipAlreadyPlacedError: If this board already has a ship.
            InvalidPlacementError: If the start cell or orientation is
                invalid, or if any part of the ship would lie outside the
                board.
        """
        if self._ship is not None:
            raise ShipAlreadyPlacedError(
                "This board already has a ship; each player may place "
                "only one."
            )
        try:
            start_coordinate = coerce_coordinate(start, self._size)
        except InvalidCoordinateError as exc:
            raise InvalidPlacementError(str(exc)) from exc
        try:
            normalized_orientation = Orientation.parse(orientation)
        except ValueError as exc:
            raise InvalidPlacementError(str(exc)) from exc

        ship = Ship(
            start_coordinate,
            normalized_orientation,
            self._ship_length,
        )
        if any(not self.is_inside(cell) for cell in ship.cells):
            start_label = start_coordinate.to_algebraic(self._size)
            raise InvalidPlacementError(
                f"A {self._ship_length}-cell "
                f"{normalized_orientation.value} ship starting at "
                f"{start_label} does not fit on a "
                f"{self._size}x{self._size} board."
            )

        self._ship = ship
        self._ship_cells = frozenset(ship.cells)
        return ship

    def receive_shot(self, target: CoordinateLike) -> ShotResult:
        """Resolve and record a shot aimed at this board.

        Args:
            target: Cell to target, in any form accepted by
                :meth:`place_ship`.

        Returns:
            :attr:`ShotResult.MISS` for water, :attr:`ShotResult.HIT` for a
            ship cell that leaves the ship afloat, or :attr:`ShotResult.SUNK`
            when this shot hits the ship's last remaining cell.

        Raises:
            InvalidShotError: If no ship has been placed yet.
            InvalidCoordinateError: If target is malformed or outside the
                board.
            DuplicateShotError: If target was already targeted; the recorded
                history is left unchanged.
        """
        if self._ship is None:
            raise InvalidShotError(
                "A ship must be placed before this board can receive shots."
            )
        coordinate = coerce_coordinate(target, self._size)
        if coordinate in self._shots:
            label = coordinate.to_algebraic(self._size)
            raise DuplicateShotError(
                f"Cell {label} has already been targeted on this board."
            )

        if coordinate in self._ship_cells:
            hits_before = len(self.hits)
            if hits_before + 1 == self._ship.length:
                result = ShotResult.SUNK
            else:
                result = ShotResult.HIT
        else:
            result = ShotResult.MISS

        self._shots[coordinate] = result
        return result

    def is_inside(self, target: CoordinateLike) -> bool:
        """Return whether target is a valid coordinate on this board.

        Malformed and out-of-bounds values return False instead of raising,
        which makes this helper suitable for validating untrusted input.
        """
        try:
            coerce_coordinate(target, self._size)
        except InvalidCoordinateError:
            return False
        return True

    def has_been_shot(self, target: CoordinateLike) -> bool:
        """Return whether target has already been targeted.

        Raises:
            InvalidCoordinateError: If target is malformed or outside the
                board.
        """
        coordinate = coerce_coordinate(target, self._size)
        return coordinate in self._shots

    def has_ship_at(self, target: CoordinateLike) -> bool:
        """Return whether the placed ship occupies target.

        Raises:
            InvalidCoordinateError: If target is malformed or outside the
                board.
        """
        coordinate = coerce_coordinate(target, self._size)
        return coordinate in self._ship_cells

    def cell_state(self, target: CoordinateLike) -> CellState:
        """Return the visible state of a single cell.

        Unshot water maps to :attr:`CellState.EMPTY`, an unshot ship cell to
        :attr:`CellState.SHIP`, a miss to :attr:`CellState.MISS` and any hit
        (including a cell of an already sunk ship) to :attr:`CellState.HIT`.

        Raises:
            InvalidCoordinateError: If target is malformed or outside the
                board.
        """
        coordinate = coerce_coordinate(target, self._size)
        result = self._shots.get(coordinate)
        if result is not None:
            if result.is_hit:
                return CellState.HIT
            return CellState.MISS
        if coordinate in self._ship_cells:
            return CellState.SHIP
        return CellState.EMPTY

    def render(self, show_ships: bool = False) -> str:
        """Return a plain-text grid useful for debugging and console demos.

        Args:
            show_ships: When True, unshot ship cells are drawn as ``S``.
                When False they are hidden as water, as an opponent would
                see them.

        Returns:
            A multi-line string with column labels above the grid. Symbols
            are ``.`` for water or a hidden ship, ``S`` for a revealed ship
            cell, ``O`` for a miss and ``X`` for a hit (including sunk cells).
        """
        row_width = len(str(self._size))
        labels = [
            column_index_to_label(column) for column in range(self._size)
        ]
        cell_width = max(len(label) for label in labels)
        header = " " * (row_width + 1) + " ".join(
            label.rjust(cell_width) for label in labels
        )

        lines = [header]
        for row in range(self._size):
            symbols = []
            for column in range(self._size):
                coordinate = Coordinate(row, column)
                result = self._shots.get(coordinate)
                if result is not None:
                    symbol = (
                        _HIT_SYMBOL if result.is_hit else _MISS_SYMBOL
                    )
                elif show_ships and coordinate in self._ship_cells:
                    symbol = _SHIP_SYMBOL
                else:
                    symbol = _WATER_SYMBOL
                symbols.append(symbol.rjust(cell_width))
            row_label = str(row + 1).rjust(row_width)
            lines.append(f"{row_label} " + " ".join(symbols))
        return "\n".join(lines)
