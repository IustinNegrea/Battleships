"""Board state: ship placement, shot resolution and inspection helpers.

A :class:`Board` owns one fixed-size ship and records every shot fired at it.
It contains no input/output code and knows nothing about turns, making
the rules reusable from any future CLI or graphical interface.
"""

from __future__ import annotations

from types import MappingProxyType
from typing import (
    Dict,
    FrozenSet,
    List,
    Mapping,
    Optional,
    Sequence,
    Tuple,
    Union,
)

from .errors import (
    DuplicateShotError,
    InvalidCoordinateError,
    InvalidPlacementError,
    InvalidShotError,
    ShipAlreadyPlacedError,
)
from .models import (
    DEFAULT_BOARD_SIZE,
    DEFAULT_SHIP_LENGTHS,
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
    """One player's board holding a fleet of ships.

    Args:
        size: Width and height of the square grid. Defaults to 10.
        ship_length: Optional single fixed ship length for legacy 1-ship
            boards. Mutually exclusive with ``ship_lengths``.
        ship_lengths: Sequence of ship lengths forming the fleet. Defaults
            to :data:`DEFAULT_SHIP_LENGTHS` ``(5, 4, 3, 3, 2)``.

    Raises:
        ValueError: If the dimensions are not positive integers, if
            ``ship_lengths`` is empty, or if any ship is longer than the
            board.
    """

    def __init__(
        self,
        size: int = DEFAULT_BOARD_SIZE,
        ship_length: Optional[int] = None,
        *,
        ship_lengths: Optional[Sequence[int]] = None,
    ) -> None:
        """Create an empty board and validate its fixed dimensions."""
        _validate_positive_int(size, "Board size")
        if ship_length is not None and ship_lengths is not None:
            raise ValueError(
                "Provide either ship_length or ship_lengths, not both."
            )
        if ship_lengths is not None:
            lengths = tuple(ship_lengths)
            if not lengths:
                raise ValueError("ship_lengths must not be empty.")
        elif ship_length is not None:
            lengths = (ship_length,)
        else:
            lengths = DEFAULT_SHIP_LENGTHS

        for length in lengths:
            _validate_positive_int(length, "Ship length")
            if length > size:
                raise ValueError(
                    f"Ship length ({length}) cannot exceed board size "
                    f"({size})."
                )
        self._size = size
        self._ship_lengths: Tuple[int, ...] = lengths
        self._ships: List[Ship] = []
        self._ship_cells: Dict[Coordinate, Ship] = {}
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
        """Length of the first ship in the configured fleet."""
        return self._ship_lengths[0]

    @property
    def ship_lengths(self) -> Tuple[int, ...]:
        """Configured ship lengths for this board's fleet."""
        return self._ship_lengths

    @property
    def ships(self) -> Tuple[Ship, ...]:
        """All ships placed on this board so far."""
        return tuple(self._ships)

    @property
    def ship(self) -> Optional[Ship]:
        """The first placed ship, or None if no ships are placed yet."""
        return self._ships[0] if self._ships else None

    @property
    def has_ship(self) -> bool:
        """Return whether the entire fleet has been placed on this board."""
        return len(self._ships) == len(self._ship_lengths)

    @property
    def has_all_ships(self) -> bool:
        """Return whether every ship in the fleet has been placed."""
        return len(self._ships) == len(self._ship_lengths)

    @property
    def remaining_lengths(self) -> Tuple[int, ...]:
        """Lengths of ships from the fleet that are not placed yet."""
        placed_counts: Dict[int, int] = {}
        for ship in self._ships:
            placed_counts[ship.length] = placed_counts.get(ship.length, 0) + 1
        remaining: List[int] = []
        for length in self._ship_lengths:
            count = placed_counts.get(length, 0)
            if count > 0:
                placed_counts[length] = count - 1
            else:
                remaining.append(length)
        return tuple(remaining)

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

    def is_ship_sunk(self, ship: Ship) -> bool:
        """Return whether all cells of a specific ship have been hit."""
        return all(cell in self._shots for cell in ship.cells)

    @property
    def is_sunk(self) -> bool:
        """Return whether all non-decoy ships are placed and sunk.

        Decoy ships (mines) are ignored for the win condition.
        """
        if not self.has_all_ships:
            return False
        real_ships = [ship for ship in self._ships if not ship.decoy]
        if not real_ships:
            return False
        return all(self.is_ship_sunk(ship) for ship in real_ships)

    @property
    def remaining_ship_cells(self) -> int:
        """Number of ship cells that have not been hit yet."""
        return len(self._ship_cells) - len(self.hits)

    def place_ship(
        self,
        start: CoordinateLike,
        orientation: Union[Orientation, str] = Orientation.HORIZONTAL,
        *,
        length: Optional[int] = None,
        decoy: bool = False,
    ) -> Ship:
        """Place one ship from the remaining fleet on this board.

        The ship starts at ``start`` and extends rightwards for a horizontal
        orientation or downwards for a vertical orientation.

        Args:
            start: Start cell as a :class:`Coordinate`, a zero-based
                ``(row, column)`` tuple, or algebraic notation such as
                ``"B2"``.
            orientation: An :class:`Orientation` or one of ``"h"``,
                ``"horizontal"``, ``"v"``, ``"vertical"`` (case-insensitive).
            length: Optional length of the ship to place. Defaults to the
                next unplaced length in :attr:`remaining_lengths`.
            decoy: Mark the ship as a mine/decoy (does not count toward win).

        Returns:
            The newly placed, immutable :class:`Ship`.

        Raises:
            ShipAlreadyPlacedError: If all ships in the fleet are placed.
            InvalidPlacementError: If the start cell, length or orientation
                is invalid, or if the ship leaves the board or overlaps an
                existing ship.
        """
        remaining = self.remaining_lengths
        if not remaining:
            raise ShipAlreadyPlacedError(
                "All ships in the fleet have already been placed."
            )
        if length is None:
            target_length = remaining[0]
        elif length not in remaining:
            raise InvalidPlacementError(
                f"No unplaced ship of length {length} remains in the fleet."
            )
        else:
            target_length = length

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
            target_length,
            decoy=decoy,
        )
        if any(not self.is_inside(cell) for cell in ship.cells):
            start_label = start_coordinate.to_algebraic(self._size)
            raise InvalidPlacementError(
                f"A {target_length}-cell "
                f"{normalized_orientation.value} ship starting at "
                f"{start_label} does not fit on a "
                f"{self._size}x{self._size} board."
            )
        if any(cell in self._ship_cells for cell in ship.cells):
            raise InvalidPlacementError(
                "Ship placement overlaps an already placed ship."
            )

        self._ships.append(ship)
        for cell in ship.cells:
            self._ship_cells[cell] = ship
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
        if not self.has_all_ships:
            raise InvalidShotError(
                "All ships must be placed before this board can receive shots."
            )
        coordinate = coerce_coordinate(target, self._size)
        if coordinate in self._shots:
            label = coordinate.to_algebraic(self._size)
            raise DuplicateShotError(
                f"Cell {label} has already been targeted on this board."
            )

        hit_ship = self._ship_cells.get(coordinate)
        if hit_ship is not None:
            other_cells_hit = all(
                cell == coordinate or cell in self._shots
                for cell in hit_ship.cells
            )
            if other_cells_hit and not hit_ship.decoy:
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
