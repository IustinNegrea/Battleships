"""Unit tests for the UI-agnostic Phase 3 firing session."""

from __future__ import annotations

import unittest

from battleships import (
    BattleshipGame,
    CellState,
    Coordinate,
    DuplicateShotError,
    FiringPhase,
    FiringSession,
    GameOverError,
    InvalidCoordinateError,
    InvalidShotError,
    ShotResult,
    UnknownPlayerError,
)


def make_ready_game() -> BattleshipGame:
    """Return a game with A's ship on B2-D2 and B's ship on E5-E7."""
    game = BattleshipGame(("Player A", "Player B"), ship_length=3)
    game.place_ship("Player A", "B2", "horizontal")
    game.place_ship("Player B", "E5", "vertical")
    return game


class FiringSessionSetupTests(unittest.TestCase):
    """Tests for session construction and initial turn state."""

    def test_default_session_starts_with_player_a(self) -> None:
        """Test that Player A starts firing at Player B's board."""
        game = make_ready_game()
        session = FiringSession(game)
        self.assertIs(session.game, game)
        self.assertEqual(session.players, ("Player A", "Player B"))
        self.assertIs(session.phase, FiringPhase.FIRING)
        self.assertEqual(session.active_player, "Player A")
        self.assertEqual(session.opponent, "Player B")
        self.assertIs(session.target_board, game.board("Player B"))
        self.assertIsNone(session.last_shot)
        self.assertEqual(session.shots_fired, 0)
        self.assertIsNone(session.winner)
        self.assertTrue(session.is_firing)
        self.assertFalse(session.is_handoff)
        self.assertFalse(session.is_game_over)

    def test_custom_starting_player_is_supported(self) -> None:
        """Test that either player can be selected to fire first."""
        session = FiringSession(
            make_ready_game(),
            starting_player="Player B",
        )
        self.assertEqual(session.active_player, "Player B")
        self.assertEqual(session.opponent, "Player A")
        self.assertIs(session.target_board, session.game.board("Player A"))

    def test_unknown_starting_player_is_rejected(self) -> None:
        """Test that a name outside the game cannot start firing."""
        with self.assertRaises(UnknownPlayerError):
            FiringSession(make_ready_game(), starting_player="Player C")

    def test_game_must_be_ready(self) -> None:
        """Test that firing cannot start before both ships are placed."""
        game = BattleshipGame(("Player A", "Player B"))
        game.place_ship("Player A", "B2")
        with self.assertRaises(InvalidShotError):
            FiringSession(game)


class FiringTurnTests(unittest.TestCase):
    """Tests for alternating turns, feedback and duplicate rejection."""

    def setUp(self) -> None:
        """Create a ready game and a fresh firing session."""
        self.game = make_ready_game()
        self.session = FiringSession(self.game)

    def test_hit_marks_board_and_enters_handoff(self) -> None:
        """Test that a hit is recorded and the next player is selected."""
        result = self.session.fire("E5")
        self.assertIs(result, ShotResult.HIT)
        self.assertIs(self.session.phase, FiringPhase.HANDOFF)
        self.assertEqual(self.session.active_player, "Player B")
        self.assertEqual(self.session.opponent, "Player A")
        self.assertEqual(self.session.shots_fired, 1)
        self.assertEqual(
            self.game.board("Player B").cell_state("E5"),
            CellState.HIT,
        )
        outcome = self.session.last_shot
        self.assertIsNotNone(outcome)
        self.assertEqual(outcome.shooter, "Player A")
        self.assertEqual(outcome.target, Coordinate(4, 4))
        self.assertIs(outcome.result, ShotResult.HIT)
        self.assertEqual(outcome.board_owner, "Player B")
        self.assertEqual(outcome.next_player, "Player B")
        self.assertFalse(self.session.is_game_over)

    def test_miss_marks_board_and_turns_alternate(self) -> None:
        """Test that misses are marked and turns switch between players."""
        self.assertIs(self.session.fire("A1"), ShotResult.MISS)
        self.assertEqual(
            self.game.board("Player B").cell_state("A1"),
            CellState.MISS,
        )
        self.assertIs(self.session.phase, FiringPhase.HANDOFF)
        self.assertEqual(self.session.begin_turn(), "Player B")
        self.assertIs(self.session.phase, FiringPhase.FIRING)
        self.assertEqual(self.session.active_player, "Player B")
        self.assertEqual(self.session.opponent, "Player A")

        self.assertIs(self.session.fire("A1"), ShotResult.MISS)
        self.assertEqual(
            self.game.board("Player A").cell_state("A1"),
            CellState.MISS,
        )
        self.assertIn(Coordinate(0, 0), self.game.board("Player A").misses)
        self.assertEqual(self.session.active_player, "Player A")
        self.assertEqual(self.session.begin_turn(), "Player A")
        self.assertIs(self.session.phase, FiringPhase.FIRING)
        self.assertEqual(self.session.shots_fired, 2)
        self.assertEqual(self.session.last_shot.next_player, "Player A")

    def test_fire_requires_handoff_confirmation(self) -> None:
        """Test that the next player confirms readiness after a shot."""
        with self.assertRaises(InvalidShotError):
            self.session.begin_turn()
        self.session.fire("A1")
        with self.assertRaises(InvalidShotError):
            self.session.fire("A2")
        self.assertIs(self.session.phase, FiringPhase.HANDOFF)
        self.assertEqual(self.session.active_player, "Player B")
        self.assertEqual(self.session.shots_fired, 1)
        self.assertEqual(self.session.begin_turn(), "Player B")
        self.assertIs(self.session.fire("A2"), ShotResult.MISS)

    def test_duplicate_shot_is_rejected_without_changing_turn(self) -> None:
        """Test that firing the same cell twice keeps the state intact."""
        self.session.fire("A1")
        self.session.begin_turn()
        self.session.fire("A2")
        self.session.begin_turn()
        before = self.session.last_shot
        with self.assertRaises(DuplicateShotError):
            self.session.fire("A1")
        self.assertIs(self.session.phase, FiringPhase.FIRING)
        self.assertEqual(self.session.active_player, "Player A")
        self.assertEqual(self.session.shots_fired, 2)
        self.assertIs(self.session.last_shot, before)
        self.assertEqual(
            self.game.board("Player B").shots,
            {Coordinate(0, 0): ShotResult.MISS},
        )
        self.assertIs(self.session.fire("A3"), ShotResult.MISS)
        self.assertEqual(self.session.active_player, "Player B")

    def test_invalid_coordinate_leaves_turn_unchanged(self) -> None:
        """Test that an out-of-bounds shot changes nothing."""
        with self.assertRaises(InvalidCoordinateError):
            self.session.fire("K1")
        self.assertIs(self.session.phase, FiringPhase.FIRING)
        self.assertEqual(self.session.active_player, "Player A")
        self.assertIsNone(self.session.last_shot)
        self.assertEqual(self.session.shots_fired, 0)


class FiringGameOverTests(unittest.TestCase):
    """Tests for winning, post-game blocking and winner turns."""

    def test_player_a_wins_after_sinking_ship(self) -> None:
        """Test that A's third hit ends the game and blocks more shots."""
        game = make_ready_game()
        session = FiringSession(game)
        self.assertIs(session.fire("E5"), ShotResult.HIT)
        session.begin_turn()
        session.fire("A1")
        session.begin_turn()
        self.assertIs(session.fire("E6"), ShotResult.HIT)
        session.begin_turn()
        session.fire("A2")
        session.begin_turn()
        self.assertIs(session.fire("E7"), ShotResult.SUNK)
        self.assertIs(session.phase, FiringPhase.GAME_OVER)
        self.assertTrue(session.is_game_over)
        self.assertTrue(game.is_game_over)
        self.assertEqual(session.winner, "Player A")
        self.assertEqual(game.winner, "Player A")
        self.assertEqual(session.active_player, "Player A")
        self.assertEqual(session.shots_fired, 5)
        self.assertEqual(session.shots_by_player("Player A"), 3)
        self.assertEqual(session.shots_by_player("Player B"), 2)
        outcome = session.last_shot
        self.assertIs(outcome.result, ShotResult.SUNK)
        self.assertEqual(outcome.shooter, "Player A")
        self.assertEqual(outcome.target, Coordinate(6, 4))
        self.assertIsNone(outcome.next_player)
        self.assertTrue(session.target_board.is_sunk)
        with self.assertRaises(GameOverError):
            session.fire("A3")
        with self.assertRaises(InvalidShotError):
            session.begin_turn()
        self.assertEqual(session.shots_fired, 5)

    def test_player_b_can_win_on_their_turn(self) -> None:
        """Test that the second player can also win after alternating."""
        game = make_ready_game()
        session = FiringSession(game)
        for shooter, target, expected in (
            ("Player A", "A1", ShotResult.MISS),
            ("Player B", "B2", ShotResult.HIT),
            ("Player A", "A2", ShotResult.MISS),
            ("Player B", "C2", ShotResult.HIT),
            ("Player A", "A3", ShotResult.MISS),
            ("Player B", "D2", ShotResult.SUNK),
        ):
            self.assertEqual(session.active_player, shooter)
            self.assertIs(session.fire(target), expected)
            if expected is not ShotResult.SUNK:
                session.begin_turn()
        self.assertIs(session.phase, FiringPhase.GAME_OVER)
        self.assertEqual(session.winner, "Player B")
        self.assertEqual(session.active_player, "Player B")
        self.assertEqual(session.shots_fired, 6)

    def test_active_player_can_surrender_during_turn(self) -> None:
        """Test that surrendering ends the match in favor of the opponent."""
        game = make_ready_game()
        session = FiringSession(game)
        session.fire("A1")
        session.begin_turn()
        winner = session.surrender()
        self.assertEqual(winner, "Player A")
        self.assertIs(session.phase, FiringPhase.GAME_OVER)
        self.assertTrue(session.is_game_over)
        self.assertEqual(session.winner, "Player A")
        self.assertEqual(session.surrendered_by, "Player B")
        with self.assertRaises(GameOverError):
            session.surrender()
        with self.assertRaises(GameOverError):
            session.fire("B2")

    def test_surrender_requires_firing_phase(self) -> None:
        """Test that surrender is rejected during handoff."""
        game = make_ready_game()
        session = FiringSession(game)
        session.fire("A1")
        self.assertIs(session.phase, FiringPhase.HANDOFF)
        with self.assertRaises(InvalidShotError):
            session.surrender()


if __name__ == "__main__":
    unittest.main()
