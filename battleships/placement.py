"""UI-agnostic placement flow for the Phase 2 graphical interface.

The session wraps a :class:`~battleships.game.BattleshipGame` and adds the
sequential phases needed by the GUI: Player A places a ship, the board is
hidden, Player B places a ship, and the placement stage completes. It does
not import Tkinter, so the flow can be tested without opening a window.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from typing import FrozenSet, Optional, Sequence, Set, Tuple

from .board import Board
from .errors import InvalidPlacementError
from .game import BattleshipGame
from .models import (
    DEFAULT_BOARD_SIZE,
    DEFAULT_FLEET,
    Coordinate,
    CoordinateLike,
    FleetShip,
    Orientation,
    Ship,
    coerce_coordinate,
)

DEFAULT_PLACEMENT_PLAYERS: Tuple[str, str] = ("Player A", "Player B")


class PlacementPhase(str, Enum):
    """Lifecycle of the two-player placement flow."""

    PLACING = "placing"
    PLACED = "placed"
    HANDOFF = "handoff"
    COMPLETE = "complete"


@dataclass(frozen=True)
class PlacementPreview:
    """A non-mutating preview of a potential ship placement.

    Attributes:
        start: Cell where the ship would start.
        orientation: Axis along which the ship would extend.
        cells: All cells the ship would occupy.
        is_valid: Whether the placement is currently legal.
        reason: Explanation of why the placement is invalid, or an empty
            string when it is valid.
    """

    start: Coordinate
    orientation: Orientation
    cells: Tuple[Coordinate, ...]
    is_valid: bool
    reason: str = ""


class PlacementSession:
    """Manage sequential ship placement for two players.

    Args:
        player_names: Exactly two distinct player names. Defaults to
            ``("Player A", "Player B")``.
        board_size: Width and height of both boards. Defaults to 10.
        ship_length: Fixed length of each ship. Defaults to 3.

    Raises:
        ValueError: If the player names or board dimensions are invalid.
    """

    def __init__(
        self,
        player_names: Tuple[str, str] = DEFAULT_PLACEMENT_PLAYERS,
        *,
        board_size: int = DEFAULT_BOARD_SIZE,
        ship_length: Optional[int] = None,
        fleet: Optional[Sequence[FleetShip]] = None,
    ) -> None:
        """Create an empty game and start with the first player."""
        if ship_length is not None and fleet is not None:
            raise ValueError("Provide either ship_length or fleet, not both.")
        if fleet is not None:
            resolved_fleet = tuple(fleet)
        elif ship_length is not None:
            resolved_fleet = (FleetShip("Ship", ship_length),)
        else:
            resolved_fleet = DEFAULT_FLEET
        if not resolved_fleet:
            raise ValueError("fleet must not be empty.")
        self._fleet: Tuple[FleetShip, ...] = resolved_fleet
        lengths = tuple(item.length for item in resolved_fleet)
        self._game = BattleshipGame(
            player_names,
            board_size=board_size,
            ship_lengths=lengths,
        )
        self._players = self._game.players
        self._board_size = self._game.board_size
        self._ship_length = self._game.ship_length
        self._active_index = 0
        self._phase = PlacementPhase.PLACING
        self._orientation = Orientation.HORIZONTAL
        self._placed_indices: Set[int] = set()
        self._selected_index: Optional[int] = 0

    @property
    def game(self) -> BattleshipGame:
        """The underlying turn-neutral game model."""
        return self._game

    @property
    def players(self) -> Tuple[str, str]:
        """The two player names in placement order."""
        return self._players

    @property
    def board_size(self) -> int:
        """Width and height of both boards."""
        return self._board_size

    @property
    def ship_length(self) -> int:
        """Length of the currently selected ship, or the first fleet ship."""
        selected = self.selected_ship
        if selected is not None:
            return selected.length
        return self._ship_length

    @property
    def fleet(self) -> Tuple[FleetShip, ...]:
        """Ordered fleet specification for each player."""
        return self._fleet

    @property
    def placed_indices(self) -> FrozenSet[int]:
        """Fleet indices already placed by the active player."""
        return frozenset(self._placed_indices)

    @property
    def selected_index(self) -> Optional[int]:
        """Index in :attr:`fleet` of the ship currently being placed."""
        return self._selected_index

    @property
    def selected_ship(self) -> Optional[FleetShip]:
        """Fleet specification of the ship currently being placed."""
        if self._selected_index is None:
            return None
        return self._fleet[self._selected_index]

    def select_ship(self, index: int) -> FleetShip:
        """Select an unplaced ship from the active player's fleet."""
        self._require_phase(PlacementPhase.PLACING, "select a ship")
        if index < 0 or index >= len(self._fleet):
            raise InvalidPlacementError(f"Invalid ship index {index}.")
        if index in self._placed_indices:
            raise InvalidPlacementError(
                f"{self._fleet[index].name} has already been placed."
            )
        self._selected_index = index
        return self._fleet[index]

    @property
    def phase(self) -> PlacementPhase:
        """Current phase of the placement flow."""
        return self._phase

    @property
    def orientation(self) -> Orientation:
        """Orientation currently selected for the next placement."""
        return self._orientation

    @property
    def active_player(self) -> str:
        """Name of the player whose board is currently active."""
        return self._players[self._active_index]

    @property
    def next_player(self) -> str:
        """Name of the player who will place after the active one."""
        return self._game.opponent_of(self.active_player)

    @property
    def board(self) -> Board:
        """Board owned by the active player."""
        return self._game.board(self.active_player)

    @property
    def is_complete(self) -> bool:
        """Return whether both players have finished placing."""
        return self._phase is PlacementPhase.COMPLETE

    @property
    def is_handoff(self) -> bool:
        """Return whether the screen is waiting for the next player."""
        return self._phase is PlacementPhase.HANDOFF

    def _require_phase(
        self,
        expected: PlacementPhase,
        action: str,
    ) -> None:
        """Raise InvalidPlacementError unless the session is in expected."""
        if self._phase is not expected:
            raise InvalidPlacementError(
                f"Cannot {action} while placement phase is "
                f"'{self._phase.value}'."
            )

    def preview(self, start: CoordinateLike) -> PlacementPreview:
        """Describe a placement without changing the game state.

        The preview checks board bounds and occupied cells. The current
        Phase 1 model has one ship per player, so overlap cannot occur in
        normal play; the occupied-cell check keeps the flow ready for a
        future multi-ship extension.

        Args:
            start: Start cell in any form accepted by
                :meth:`~battleships.board.Board.place_ship`.

        Returns:
            A :class:`PlacementPreview` with the cells and validity.

        Raises:
            InvalidPlacementError: If the session is not currently placing.
            InvalidCoordinateError: If start is malformed or outside the
                board.
        """
        self._require_phase(
            PlacementPhase.PLACING,
            "preview a ship placement",
        )
        coordinate = coerce_coordinate(start, self._board_size)
        selected = self.selected_ship
        target_length = (
            selected.length if selected is not None else self._ship_length
        )
        candidate = Ship(
            coordinate,
            self._orientation,
            target_length,
        )
        board = self.board
        reason = ""
        if board.has_all_ships or selected is None:
            reason = "All ships in the fleet have already been placed."
        elif any(not board.is_inside(cell) for cell in candidate.cells):
            label = coordinate.to_algebraic(self._board_size)
            reason = (
                f"A {target_length}-cell "
                f"{self._orientation.value} ship starting at {label} "
                f"does not fit on the {self._board_size}x"
                f"{self._board_size} board."
            )
        elif any(board.has_ship_at(cell) for cell in candidate.cells):
            reason = "The ship would overlap an existing ship."
        return PlacementPreview(
            start=coordinate,
            orientation=self._orientation,
            cells=candidate.cells,
            is_valid=not reason,
            reason=reason,
        )

    def place(self, start: CoordinateLike) -> Ship:
        """Place the selected ship and advance to the next unplaced ship.

        Args:
            start: Start cell in any accepted coordinate form.

        Returns:
            The newly placed :class:`~battleships.models.Ship`.

        Raises:
            InvalidPlacementError: If the session is not in the PLACING
                phase, or if the preview reports an invalid placement.
            InvalidCoordinateError: If start is malformed or outside the
                board.
        """
        self._require_phase(PlacementPhase.PLACING, "place a ship")
        preview = self.preview(start)
        if not preview.is_valid or self._selected_index is None:
            raise InvalidPlacementError(preview.reason)
        spec = self._fleet[self._selected_index]
        ship = self._game.place_ship(
            self.active_player,
            preview.start,
            preview.orientation,
            length=spec.length,
            decoy=spec.decoy,
        )
        self._placed_indices.add(self._selected_index)
        next_index = next(
            (
                index
                for index in range(len(self._fleet))
                if index not in self._placed_indices
            ),
            None,
        )
        self._selected_index = next_index
        if next_index is None:
            self._phase = PlacementPhase.PLACED
        return ship

    def toggle_orientation(self) -> Orientation:
        """Switch the next placement between horizontal and vertical.

        Returns:
            The newly selected orientation.

        Raises:
            InvalidPlacementError: If the session is not in the PLACING
                phase.
        """
        self._require_phase(
            PlacementPhase.PLACING,
            "change the orientation",
        )
        if self._orientation is Orientation.HORIZONTAL:
            self._orientation = Orientation.VERTICAL
        else:
            self._orientation = Orientation.HORIZONTAL
        return self._orientation

    def hide_screen(self) -> None:
        """Hide the active board after its ship has been placed.

        The first placement moves to HANDOFF, where the GUI shows a privacy
        screen. The second placement moves directly to COMPLETE.

        Raises:
            InvalidPlacementError: If the session is not in the PLACED
                phase.
        """
        self._require_phase(PlacementPhase.PLACED, "hide the screen")
        if self._active_index == 0:
            self._phase = PlacementPhase.HANDOFF
        else:
            self._phase = PlacementPhase.COMPLETE

    def begin_next_player(self) -> str:
        """Reveal the second player's board and start their placement.

        Returns:
            The name of the newly active player.

        Raises:
            InvalidPlacementError: If the session is not in the HANDOFF
                phase.
        """
        self._require_phase(
            PlacementPhase.HANDOFF,
            "start the next player",
        )
        self._active_index = 1
        self._phase = PlacementPhase.PLACING
        self._orientation = Orientation.HORIZONTAL
        self._placed_indices.clear()
        self._selected_index = 0
        return self.active_player

    def reset(self) -> None:
        """Return to Player A with two fresh, empty boards."""
        lengths = tuple(item.length for item in self._fleet)
        self._game = BattleshipGame(
            self._players,
            board_size=self._board_size,
            ship_lengths=lengths,
        )
        self._active_index = 0
        self._phase = PlacementPhase.PLACING
        self._orientation = Orientation.HORIZONTAL
        self._placed_indices.clear()
        self._selected_index = 0
