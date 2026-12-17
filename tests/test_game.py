"""Unit tests for the turn-neutral BattleshipGame coordinator."""

from __future__ import annotations

import unittest

from battleships import (
    BattleshipGame,
    Coordinate,
    DuplicateShotError,
    GameOverError,
    InvalidCoordinateError,
    InvalidShotError,
    Orientation,
    ShipAlreadyPlacedError,
    ShotResult,
    UnknownPlayerError,
)


class GameSetupTests(unittest.TestCase):
    """Tests for game configuration and player lookup."""

    def test_default_configuration(self) -> None:
        """Test the default configuration."""
        game = BattleshipGame()
        self.assertEqual(game.players, ("Player 1", "Player 2"))
        self.assertEqual(game.board_size, 10)
        self.assertEqual(game.ship_length, 5)
        self.assertEqual(game.ship_lengths, (5, 4, 3, 3, 2))
        self.assertEqual(set(game.boards), {"Player 1", "Player 2"})
        self.assertFalse(game.is_ready)
        self.assertFalse(game.is_game_over)
        self.assertIsNone(game.winner)
        self.assertIsNone(game.ship("Player 1"))

    def test_custom_configuration_and_name_normalization(self) -> None:
        """Test custom configuration and player-name normalization."""
        game = BattleshipGame(
            (" Alice ", "Bob"),
            board_size=6,
            ship_length=2,
        )
        self.assertEqual(game.players, ("Alice", "Bob"))
        self.assertEqual(game.board_size, 6)
        self.assertEqual(game.ship_length, 2)
        self.assertEqual(game.board("Alice").size, 6)
        self.assertEqual(game.board("Bob").ship_length, 2)
        self.assertEqual(game.opponent_of("Alice"), "Bob")
        self.assertEqual(game.opponent_of("Bob"), "Alice")

    def test_invalid_player_names_are_rejected(self) -> None:
        """Test that invalid player names are rejected."""
        invalid = [
            (),
            ("Alice",),
            ("Alice", "Bob", "Carol"),
            "AB",
            ("", "Bob"),
            ("Alice", "   "),
            ("Alice", "Alice"),
            (" Alice ", "Alice"),
            (1, "Bob"),
            None,
        ]
        for names in invalid:
            with self.subTest(names=names):
                with self.assertRaises(ValueError):
                    BattleshipGame(names)  # type: ignore[arg-type]

    def test_invalid_dimensions_are_rejected(self) -> None:
        """Test that invalid dimensions are rejected."""
        invalid = [
            {"board_size": 0},
            {"board_size": True},
            {"board_size": 5, "ship_length": 0},
            {"board_size": 5, "ship_length": 6},
            {"board_size": 2},
        ]
        for arguments in invalid:
            with self.subTest(arguments=arguments):
                with self.assertRaises(ValueError):
                    BattleshipGame(**arguments)  # type: ignore[arg-type]

    def test_boards_mapping_is_read_only(self) -> None:
        """Test that the boards mapping is read-only."""
        game = BattleshipGame()
        with self.assertRaises(TypeError):
            game.boards["Intruder"] = game.board(  # type: ignore[index]
                "Player 1"
            )

    def test_unknown_player_is_rejected_by_every_lookup(self) -> None:
        """Test that unknown player is rejected by every lookup."""
        game = BattleshipGame()
        calls = [
            lambda: game.opponent_of("Nobody"),
            lambda: game.board("Nobody"),
            lambda: game.ship("Nobody"),
            lambda: game.is_sunk("Nobody"),
            lambda: game.place_ship("Nobody", "A1"),
            lambda: game.fire("Nobody", "A1"),
            lambda: game.board(123),
        ]
        for call in calls:
            with self.subTest(call=call):
                with self.assertRaises(UnknownPlayerError):
                    call()


class GameFireTests(unittest.TestCase):
    """Tests for firing rules, state tracking and turn neutrality."""

    def setUp(self) -> None:
        """Create the shared fixture used by each test."""
        self.game = BattleshipGame(
            ("Alice", "Bob"),
            board_size=5,
            ship_length=3,
        )
        # Alice's ship: B2, C2, D2. Bob's ship: A3, A4, A5.
        self.alice_ship = self.game.place_ship(
            "Alice",
            "B2",
            Orientation.HORIZONTAL,
        )
        self.bob_ship = self.game.place_ship("Bob", (2, 0), "v")

    def test_placement_exposes_ships_and_ready_state(self) -> None:
        """Test that placement exposes ships and the ready state."""
        self.assertTrue(self.game.is_ready)
        self.assertFalse(self.game.is_game_over)
        self.assertIs(self.game.ship("Alice"), self.alice_ship)
        self.assertIs(self.game.ship("Bob"), self.bob_ship)
        self.assertTrue(self.game.board("Bob").has_ship_at("A5"))

    def test_duplicate_placement_through_game_is_rejected(self) -> None:
        """Test that duplicate placement through the game is rejected."""
        with self.assertRaises(ShipAlreadyPlacedError):
            self.game.place_ship("Alice", "E5")
        self.assertIs(self.game.ship("Alice"), self.alice_ship)

    def test_cannot_fire_before_both_ships_are_placed(self) -> None:
        """Test that firing is rejected until both ships are placed."""
        game = BattleshipGame(("Alice", "Bob"), board_size=5, ship_length=3)
        with self.assertRaises(InvalidShotError):
            game.fire("Alice", "A1")
        game.place_ship("Alice", "B2")
        with self.assertRaises(InvalidShotError):
            game.fire("Alice", "A1")
        self.assertEqual(dict(game.board("Bob").shots), {})
        self.assertFalse(game.is_game_over)
        self.assertIsNone(game.winner)

        game.place_ship("Bob", "C4")
        self.assertTrue(game.is_ready)
        self.assertIs(game.fire("Alice", "A1"), ShotResult.MISS)

    def test_is_game_over_stays_false_until_ready(self) -> None:
        """Test that is_game_over stays false until both ships are placed."""
        game = BattleshipGame(("Alice", "Bob"), board_size=5, ship_length=3)
        game.place_ship("Alice", "B2")
        self.assertFalse(game.is_ready)
        self.assertFalse(game.is_game_over)
        game.place_ship("Bob", "C4")
        self.assertTrue(game.is_ready)
        self.assertFalse(game.is_game_over)

    def test_hit_miss_sunk_and_turn_neutral_sequence(self) -> None:
        """Test hit, miss, sunk and turn-neutral firing in sequence."""
        # Alice fires twice in a row: no active-turn check exists.
        self.assertIs(self.game.fire("Alice", "A3"), ShotResult.HIT)
        self.assertEqual(self.game.board("Bob").remaining_ship_cells, 2)
        self.assertFalse(self.game.is_game_over)
        self.assertIsNone(self.game.winner)

        self.assertIs(self.game.fire("Alice", "A1"), ShotResult.MISS)
        self.assertEqual(self.game.board("Bob").cell_state("A1").value, "miss")

        # Bob may fire immediately after Alice, and then again.
        self.assertIs(self.game.fire("Bob", "E5"), ShotResult.MISS)
        self.assertIs(self.game.fire("Bob", "B2"), ShotResult.HIT)
        self.assertIs(self.game.fire("Alice", "A4"), ShotResult.HIT)
        self.assertFalse(self.game.is_game_over)
        self.assertEqual(self.game.board("Bob").remaining_ship_cells, 1)
        self.assertFalse(self.game.is_sunk("Bob"))

        self.assertIs(self.game.fire("Alice", "A5"), ShotResult.SUNK)
        self.assertTrue(self.game.is_sunk("Bob"))
        self.assertFalse(self.game.is_sunk("Alice"))
        self.assertTrue(self.game.is_game_over)
        self.assertEqual(self.game.winner, "Alice")

        self.assertEqual(
            dict(self.game.board("Bob").shots),
            {
                self.bob_ship.cells[0]: ShotResult.HIT,
                self.bob_ship.cells[1]: ShotResult.HIT,
                self.bob_ship.cells[2]: ShotResult.SUNK,
                Coordinate(0, 0): ShotResult.MISS,
            },
        )

    def test_second_player_can_win(self) -> None:
        """Test that second player can win."""
        self.assertIs(self.game.fire("Bob", "B2"), ShotResult.HIT)
        self.assertIs(self.game.fire("Bob", "C2"), ShotResult.HIT)
        self.assertFalse(self.game.is_game_over)
        self.assertIsNone(self.game.winner)
        self.assertIs(self.game.fire("Bob", "D2"), ShotResult.SUNK)
        self.assertTrue(self.game.is_sunk("Alice"))
        self.assertFalse(self.game.is_sunk("Bob"))
        self.assertTrue(self.game.is_game_over)
        self.assertEqual(self.game.winner, "Bob")

    def test_fire_always_targets_the_opponent_board(self) -> None:
        """Test that fire always targets the opponent board."""
        # B2 is Alice's own ship cell, so firing at it must check Bob's board.
        self.assertIs(self.game.fire("Alice", "B2"), ShotResult.MISS)
        self.assertTrue(self.game.board("Bob").has_been_shot("B2"))
        self.assertFalse(self.game.board("Alice").has_been_shot("B2"))
        self.assertEqual(dict(self.game.board("Alice").shots), {})

    def test_duplicate_target_is_rejected_without_changing_state(self) -> None:
        """Test that duplicate target is rejected without changing state."""
        self.assertIs(self.game.fire("Alice", "A3"), ShotResult.HIT)
        before = dict(self.game.board("Bob").shots)
        with self.assertRaises(DuplicateShotError):
            self.game.fire("Alice", "A3")
        self.assertEqual(dict(self.game.board("Bob").shots), before)
        self.assertEqual(self.game.board("Bob").remaining_ship_cells, 2)
        self.assertFalse(self.game.is_game_over)

        # The rejected duplicate must not prevent a different valid shot.
        self.assertIs(self.game.fire("Alice", "A4"), ShotResult.HIT)

    def test_invalid_targets_are_rejected_without_changing_state(self) -> None:
        """Test that invalid targets are rejected without changing state."""
        for target in ("F1", "A6", "A0", "not-a-cell", None):
            with self.subTest(target=target):
                with self.assertRaises(InvalidCoordinateError):
                    self.game.fire("Alice", target)  # type: ignore[arg-type]
        self.assertEqual(dict(self.game.board("Bob").shots), {})
        self.assertEqual(self.game.board("Bob").remaining_ship_cells, 3)
        self.assertFalse(self.game.is_game_over)

    def test_fire_after_game_over_is_rejected(self) -> None:
        """Test that fire after game over is rejected."""
        self.game.fire("Alice", "A3")
        self.game.fire("Alice", "A4")
        self.assertIs(self.game.fire("Alice", "A5"), ShotResult.SUNK)
        before = dict(self.game.board("Bob").shots)

        for shooter, target in (
            ("Alice", "A1"),
            ("Bob", "A1"),
            ("Alice", "A3"),
        ):
            with self.subTest(shooter=shooter, target=target):
                with self.assertRaises(GameOverError):
                    self.game.fire(shooter, target)
        self.assertEqual(dict(self.game.board("Bob").shots), before)
        self.assertEqual(dict(self.game.board("Alice").shots), {})
        self.assertEqual(self.game.winner, "Alice")

    def test_one_cell_ship_sinks_on_first_shot(self) -> None:
        """Test that a one-cell ship sinks on the first shot."""
        game = BattleshipGame(("Alice", "Bob"), board_size=4, ship_length=1)
        game.place_ship("Alice", "A1")
        game.place_ship("Bob", "D4")
        self.assertIs(game.fire("Alice", "D4"), ShotResult.SUNK)
        self.assertTrue(game.is_game_over)
        self.assertEqual(game.winner, "Alice")

    def test_functional_phase_one_scenario_on_default_board(self) -> None:
        """Test the full Phase 1 scenario on the default board."""
        game = BattleshipGame(ship_length=3)
        player_one, player_two = game.players
        game.place_ship(player_one, "B2", "horizontal")
        game.place_ship(player_two, "G7", "vertical")

        self.assertIs(game.fire(player_one, "G7"), ShotResult.HIT)
        with self.assertRaises(DuplicateShotError):
            game.fire(player_one, "G7")
        self.assertIs(game.fire(player_two, "A1"), ShotResult.MISS)
        self.assertIs(game.fire(player_two, "B2"), ShotResult.HIT)
        self.assertIs(game.fire(player_one, "G8"), ShotResult.HIT)
        self.assertFalse(game.is_game_over)
        self.assertIs(game.fire(player_one, "G9"), ShotResult.SUNK)

        self.assertTrue(game.is_game_over)
        self.assertEqual(game.winner, player_one)
        self.assertTrue(game.is_sunk(player_two))
        self.assertFalse(game.is_sunk(player_one))


if __name__ == "__main__":
    unittest.main()
