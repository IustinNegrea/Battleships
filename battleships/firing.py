"""UI-agnostic turn manager for the Phase 3 firing stage.

The session wraps a ready :class:`~battleships.game.BattleshipGame` and
enforces alternation between the two players. After every non-winning shot
the active player changes immediately, while the phase moves to ``HANDOFF``
so the interface can keep showing the marked result until the next player
confirms readiness. The module does not import Tkinter.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from typing import Dict, Optional, Tuple

from .board import Board
from .errors import GameOverError, InvalidShotError, UnknownPlayerError
from .game import BattleshipGame
from .models import (
    Coordinate,
    CoordinateLike,
    ShotResult,
    coerce_coordinate,
)


class FiringPhase(str, Enum):
    """Lifecycle of the alternating firing stage."""

    FIRING = "firing"
    HANDOFF = "handoff"
    GAME_OVER = "game_over"


@dataclass(frozen=True)
class ShotOutcome:
    """Details of the most recent shot fired in a session.

    Attributes:
        shooter: Name of the player who fired.
        target: Cell that was targeted on the opponent's board.
        result: Result reported by the board.
        board_owner: Owner of the targeted board.
        next_player: Player who fires next, or None after game over.
    """

    shooter: str
    target: Coordinate
    result: ShotResult
    board_owner: str
    next_player: Optional[str]


class FiringSession:
    """Manage alternating turns between two players.

    Args:
        game: A ready game with both ships already placed.
        starting_player: Player who fires first. Defaults to the first
            player of the game.

    Raises:
        InvalidShotError: If the game is not ready for firing.
        UnknownPlayerError: If starting_player is not part of the game.
    """

    def __init__(
        self,
        game: BattleshipGame,
        starting_player: Optional[str] = None,
    ) -> None:
        """Create the firing state and select the first shooter."""
        if not game.is_ready:
            raise InvalidShotError(
                "Both players must place their ships before firing starts."
            )
        first_player, second_player = game.players
        if starting_player is None:
            starting_player = first_player
        elif starting_player not in game.players:
            raise UnknownPlayerError(
                f"Unknown player {starting_player!r}; expected "
                f"{first_player!r} or {second_player!r}."
            )
        self._game = game
        self._players: Tuple[str, str] = game.players
        self._board_size = game.board_size
        self._active_index = (
            0 if starting_player == first_player else 1
        )
        self._phase = FiringPhase.FIRING
        self._last_shot: Optional[ShotOutcome] = None
        self._shots_fired = 0
        self._shots_by_player: Dict[str, int] = {
            first_player: 0,
            second_player: 0,
        }
        self._winner: Optional[str] = None
        self._surrendered_by: Optional[str] = None

    @property
    def game(self) -> BattleshipGame:
        """The underlying game model."""
        return self._game

    @property
    def players(self) -> Tuple[str, str]:
        """The two player names in game order."""
        return self._players

    @property
    def board_size(self) -> int:
        """Width and height of both boards."""
        return self._board_size

    @property
    def phase(self) -> FiringPhase:
        """Current phase of the firing stage."""
        return self._phase

    @property
    def active_player(self) -> str:
        """Player who fires next, or the winner after game over.

        After a non-winning shot the active player switches immediately,
        even while the session waits in the ``HANDOFF`` phase for that
        player to confirm readiness.
        """
        return self._players[self._active_index]

    @property
    def opponent(self) -> str:
        """Player whose board the active player is targeting."""
        return self._game.opponent_of(self.active_player)

    @property
    def target_board(self) -> Board:
        """Board of the active player's opponent."""
        return self._game.board(self.opponent)

    @property
    def last_shot(self) -> Optional[ShotOutcome]:
        """Details of the most recent successful shot, if any."""
        return self._last_shot

    @property
    def shots_fired(self) -> int:
        """Total number of successful shots fired in this session."""
        return self._shots_fired

    def shots_by_player(self, player: str) -> int:
        """Return the number of shots fired by a specific player."""
        if player not in self._shots_by_player:
            first_player, second_player = self._players
            raise UnknownPlayerError(
                f"Unknown player {player!r}; expected "
                f"{first_player!r} or {second_player!r}."
            )
        return self._shots_by_player[player]

    @property
    def is_firing(self) -> bool:
        """Return whether the active player may fire right now."""
        return self._phase is FiringPhase.FIRING

    @property
    def is_handoff(self) -> bool:
        """Return whether the next player must confirm readiness."""
        return self._phase is FiringPhase.HANDOFF

    @property
    def is_game_over(self) -> bool:
        """Return whether a ship has been sunk."""
        return self._phase is FiringPhase.GAME_OVER

    @property
    def winner(self) -> Optional[str]:
        """Winner's name, or None while the game is still running."""
        if self._winner is not None:
            return self._winner
        return self._game.winner

    @property
    def surrendered_by(self) -> Optional[str]:
        """Name of the player who surrendered, if the match ended early."""
        return self._surrendered_by

    def fire(self, target: CoordinateLike) -> ShotResult:
        """Fire at the opponent's board and advance the turn order.

        On a non-winning shot the active player switches to the opponent
        and the phase becomes ``HANDOFF``. Call :meth:`begin_turn` to let
        that player start firing. Invalid, duplicate or post-game shots
        raise the corresponding game error without changing the session.

        Args:
            target: Cell on the opponent's board in any accepted
                coordinate form.

        Returns:
            :attr:`ShotResult.MISS`, :attr:`ShotResult.HIT` or
            :attr:`ShotResult.SUNK`.

        Raises:
            GameOverError: If the game is already over.
            InvalidCoordinateError: If target is malformed or outside.
            DuplicateShotError: If target was already targeted.
        """
        if self._phase is FiringPhase.GAME_OVER:
            raise GameOverError(
                "The game is already over; no more shots are allowed."
            )
        if self._phase is not FiringPhase.FIRING:
            raise InvalidShotError(
                "The next player must confirm readiness before firing."
            )
        shooter = self.active_player
        result = self._game.fire(shooter, target)
        coordinate = coerce_coordinate(target, self._board_size)
        board_owner = self._game.opponent_of(shooter)
        if self._game.is_game_over:
            next_player: Optional[str] = None
            self._phase = FiringPhase.GAME_OVER
            self._winner = self._game.winner
        else:
            next_player = board_owner
            self._active_index = 1 - self._active_index
            self._phase = FiringPhase.HANDOFF
        self._last_shot = ShotOutcome(
            shooter=shooter,
            target=coordinate,
            result=result,
            board_owner=board_owner,
            next_player=next_player,
        )
        self._shots_fired += 1
        self._shots_by_player[shooter] += 1
        return result

    def begin_turn(self) -> str:
        """Let the next player start firing after a handoff.

        Returns:
            The name of the player whose turn begins.

        Raises:
            InvalidShotError: If the session is not in the ``HANDOFF``
                phase.
        """
        if self._phase is not FiringPhase.HANDOFF:
            raise InvalidShotError(
                "A new turn can start only after a completed shot."
            )
        self._phase = FiringPhase.FIRING
        return self.active_player

    def surrender(self) -> str:
        """End the match early by surrendering the active player's turn.

        Returns:
            The opponent's name, who wins the match.

        Raises:
            GameOverError: If the match is already over.
            InvalidShotError: If the session is waiting in ``HANDOFF``.
        """
        if self._phase is FiringPhase.GAME_OVER:
            raise GameOverError("The game is already over.")
        if self._phase is not FiringPhase.FIRING:
            raise InvalidShotError(
                "Only the active player can surrender during their turn."
            )
        loser = self.active_player
        winner = self.opponent
        self._surrendered_by = loser
        self._winner = winner
        self._phase = FiringPhase.GAME_OVER
        return winner
