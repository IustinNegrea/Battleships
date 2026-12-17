"""Two-player game coordinator for the Battleships core model.

The coordinator owns two :class:`~battleships.board.Board` instances and
applies the shared rules: both ships must be placed before firing starts,
each shot targets the opponent's board, and the game ends as soon as one
ship is sunk. It deliberately does not track an active player.
"""

from __future__ import annotations

from types import MappingProxyType
from typing import Dict, List, Mapping, Optional, Sequence, Tuple, Union

from .board import Board
from .errors import GameOverError, InvalidShotError, UnknownPlayerError
from .models import (
    DEFAULT_BOARD_SIZE,
    DEFAULT_SHIP_LENGTH,
    CoordinateLike,
    Orientation,
    ShotResult,
    Ship,
)

DEFAULT_PLAYER_NAMES: Tuple[str, str] = ("Player 1", "Player 2")


class BattleshipGame:
    """A two-player game with one fixed-length ship per player.

    The class is UI-agnostic and turn-neutral. It never stores whose turn it
    is and never rejects a shot because the same player fired previously.
    Callers such as a GUI, a CLI or a demo script decide the turn order and
    simply invoke :meth:`fire` with the chosen shooter.

    Args:
        player_names: Exactly two distinct, non-empty player names. Leading
            and trailing whitespace is removed. Defaults to
            ``("Player 1", "Player 2")``.
        board_size: Width and height of both boards. Defaults to 10.
        ship_length: Fixed length of each player's ship. Defaults to 3.

    Raises:
        ValueError: If the player names or board dimensions are invalid.
    """

    def __init__(
        self,
        player_names: Sequence[str] = DEFAULT_PLAYER_NAMES,
        *,
        board_size: int = DEFAULT_BOARD_SIZE,
        ship_length: Optional[int] = None,
        ship_lengths: Optional[Sequence[int]] = None,
    ) -> None:
        """Create the two boards and validate the shared configuration."""
        names = self._normalize_player_names(player_names)
        boards = {
            name: Board(
                size=board_size,
                ship_length=ship_length,
                ship_lengths=ship_lengths,
            )
            for name in names
        }
        self._players: Tuple[str, str] = names
        self._boards: Dict[str, Board] = boards
        self._boards_view: Mapping[str, Board] = MappingProxyType(self._boards)

    @staticmethod
    def _normalize_player_names(
        player_names: Sequence[str],
    ) -> Tuple[str, str]:
        """Validate and normalize the two player names."""
        if isinstance(player_names, (str, bytes)):
            raise ValueError(
                "player_names must be a sequence of exactly two names, "
                "not a single string."
            )
        try:
            raw_names = list(player_names)
        except TypeError as exc:
            raise ValueError(
                "player_names must be a sequence of exactly two names."
            ) from exc
        if len(raw_names) != 2:
            raise ValueError(
                "Battleships requires exactly two players; got "
                f"{len(raw_names)}."
            )

        normalized: List[str] = []
        for name in raw_names:
            if not isinstance(name, str) or not name.strip():
                raise ValueError(
                    "Each player name must be a non-empty string."
                )
            normalized.append(name.strip())
        if normalized[0] == normalized[1]:
            raise ValueError("Player names must be distinct.")
        return normalized[0], normalized[1]

    @property
    def players(self) -> Tuple[str, str]:
        """The two player names in the order they were supplied."""
        return self._players

    @property
    def board_size(self) -> int:
        """Width and height of both boards."""
        return self._boards[self._players[0]].size

    @property
    def ship_length(self) -> int:
        """Length of the first ship in each player's fleet."""
        return self._boards[self._players[0]].ship_length

    @property
    def ship_lengths(self) -> Tuple[int, ...]:
        """Configured ship lengths for each player's fleet."""
        return self._boards[self._players[0]].ship_lengths

    @property
    def boards(self) -> Mapping[str, Board]:
        """Read-only mapping from each player name to that player's board."""
        return self._boards_view

    @property
    def is_ready(self) -> bool:
        """Return whether both players have placed their ships."""
        return all(board.has_ship for board in self._boards.values())

    @property
    def is_game_over(self) -> bool:
        """Return whether a ship has been sunk after both were placed."""
        if not self.is_ready:
            return False
        return any(board.is_sunk for board in self._boards.values())

    @property
    def winner(self) -> Optional[str]:
        """Return the winner's name, or None while the game is undecided."""
        if not self.is_ready:
            return None
        for player, board in self._boards.items():
            if board.is_sunk:
                return self.opponent_of(player)
        return None

    def _require_board(self, player: str) -> Board:
        """Return player's board or raise UnknownPlayerError."""
        if not isinstance(player, str) or player not in self._boards:
            expected = " or ".join(repr(name) for name in self._players)
            raise UnknownPlayerError(
                f"Unknown player {player!r}; expected {expected}."
            )
        return self._boards[player]

    def opponent_of(self, player: str) -> str:
        """Return the other player's name.

        Raises:
            UnknownPlayerError: If player is not part of this game.
        """
        self._require_board(player)
        first, second = self._players
        return second if player == first else first

    def board(self, player: str) -> Board:
        """Return the board owned by player.

        Raises:
            UnknownPlayerError: If player is not part of this game.
        """
        return self._require_board(player)

    def ships(self, player: str) -> Tuple[Ship, ...]:
        """Return all ships placed by player."""
        return self._require_board(player).ships

    def ship(self, player: str) -> Optional[Ship]:
        """Return player's ship, or None if it has not been placed.

        Raises:
            UnknownPlayerError: If player is not part of this game.
        """
        return self._require_board(player).ship

    def is_sunk(self, player: str) -> bool:
        """Return whether player's ship has been sunk.

        Raises:
            UnknownPlayerError: If player is not part of this game.
        """
        return self._require_board(player).is_sunk

    def place_ship(
        self,
        player: str,
        start: CoordinateLike,
        orientation: Union[Orientation, str] = Orientation.HORIZONTAL,
        *,
        length: Optional[int] = None,
        decoy: bool = False,
    ) -> Ship:
        """Place one ship from player's fleet according to the board rules.

        Placement is independent of turn order; either player may place at
        any time before firing starts.

        Args:
            player: Name of the player placing the ship.
            start: Start cell in any form accepted by
                :meth:`~battleships.board.Board.place_ship`.
            orientation: Orientation in any accepted form.
            length: Optional length of the ship to place.
            decoy: Mark the ship as a mine/decoy.

        Returns:
            The newly placed :class:`~battleships.models.Ship`.

        Raises:
            UnknownPlayerError: If player is not part of this game.
            ShipAlreadyPlacedError: If player already placed their fleet.
            InvalidPlacementError: If the placement itself is invalid.
        """
        return self._require_board(player).place_ship(
            start,
            orientation,
            length=length,
            decoy=decoy,
        )

    def fire(self, shooter: str, target: CoordinateLike) -> ShotResult:
        """Fire at target on the opponent's board.

        This method is turn-neutral: it validates the shooter and the target
        but does not enforce alternating turns.

        Args:
            shooter: Name of the player firing the shot.
            target: Cell on the opponent's board, in any form accepted by
                :meth:`~battleships.board.Board.place_ship`.

        Returns:
            :attr:`ShotResult.MISS`, :attr:`ShotResult.HIT` or
            :attr:`ShotResult.SUNK`.

        Raises:
            UnknownPlayerError: If shooter is not part of this game.
            InvalidShotError: If either player has not placed a ship yet.
            GameOverError: If the game has already been decided.
            InvalidCoordinateError: If target is malformed or outside the
                opponent's board.
            DuplicateShotError: If target was already targeted; the recorded
                history is left unchanged.
        """
        self._require_board(shooter)
        if not self.is_ready:
            raise InvalidShotError(
                "Both players must place their ships before firing."
            )
        if self.is_game_over:
            raise GameOverError(
                "The game is already over; no more shots are allowed."
            )
        opponent = self.opponent_of(shooter)
        return self._boards[opponent].receive_shot(target)
