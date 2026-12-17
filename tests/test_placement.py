"""Unit tests for the UI-agnostic Phase 2 placement flow."""

from __future__ import annotations

import unittest

from battleships import (
    Coordinate,
    InvalidCoordinateError,
    InvalidPlacementError,
    Orientation,
    PlacementPhase,
    PlacementSession,
)


class PlacementSessionSetupTests(unittest.TestCase):
    """Tests for session construction and initial state."""

    def test_default_session_starts_with_player_a(self) -> None:
        """Test that a default session starts with Player A placing."""
        session = PlacementSession()
        self.assertEqual(session.players, ("Player A", "Player B"))
        self.assertEqual(session.active_player, "Player A")
        self.assertEqual(session.next_player, "Player B")
        self.assertEqual(session.board_size, 10)
        self.assertEqual(session.ship_length, 5)
        self.assertEqual(len(session.fleet), 5)
        self.assertIs(session.phase, PlacementPhase.PLACING)
        self.assertIs(session.orientation, Orientation.HORIZONTAL)
        self.assertFalse(session.is_complete)
        self.assertFalse(session.is_handoff)
        self.assertFalse(session.game.is_ready)
        self.assertFalse(session.board.has_ship)

    def test_custom_names_and_dimensions_are_used(self) -> None:
        """Test that custom names and board dimensions are propagated."""
        session = PlacementSession(
            (" Alice ", "Bob"),
            board_size=6,
            ship_length=2,
        )
        self.assertEqual(session.players, ("Alice", "Bob"))
        self.assertEqual(session.board_size, 6)
        self.assertEqual(session.ship_length, 2)
        self.assertEqual(session.game.board("Alice").size, 6)
        self.assertEqual(session.game.board("Bob").ship_length, 2)

    def test_invalid_configuration_is_rejected(self) -> None:
        """Test that invalid names or dimensions raise ValueError."""
        with self.assertRaises(ValueError):
            PlacementSession(("Alice", "Alice"))
        with self.assertRaises(ValueError):
            PlacementSession(board_size=0)
        with self.assertRaises(ValueError):
            PlacementSession(board_size=4, ship_length=5)

    def test_board_property_tracks_the_active_player(self) -> None:
        """Test that the exposed board belongs to the active player."""
        session = PlacementSession(ship_length=3)
        self.assertIs(session.board, session.game.board("Player A"))
        session.place("B2")
        session.hide_screen()
        session.begin_next_player()
        self.assertIs(session.board, session.game.board("Player B"))


class PlacementPreviewTests(unittest.TestCase):
    """Tests for non-mutating placement previews and orientation changes."""

    def setUp(self) -> None:
        """Create a fresh session for each preview test."""
        self.session = PlacementSession(ship_length=3)

    def test_horizontal_preview_lists_the_expected_cells(self) -> None:
        """Test that a horizontal preview occupies three cells to the right."""
        preview = self.session.preview("B2")
        self.assertEqual(preview.start, Coordinate(1, 1))
        self.assertIs(preview.orientation, Orientation.HORIZONTAL)
        self.assertEqual(
            preview.cells,
            (Coordinate(1, 1), Coordinate(1, 2), Coordinate(1, 3)),
        )
        self.assertTrue(preview.is_valid)
        self.assertEqual(preview.reason, "")
        self.assertFalse(self.session.board.has_ship)

    def test_toggle_orientation_changes_the_preview(self) -> None:
        """Test that toggling orientation makes the ship extend downwards."""
        self.assertIs(
            self.session.toggle_orientation(),
            Orientation.VERTICAL,
        )
        preview = self.session.preview("B2")
        self.assertIs(preview.orientation, Orientation.VERTICAL)
        self.assertEqual(
            preview.cells,
            (Coordinate(1, 1), Coordinate(2, 1), Coordinate(3, 1)),
        )
        self.assertTrue(preview.is_valid)
        self.assertIs(
            self.session.toggle_orientation(),
            Orientation.HORIZONTAL,
        )

    def test_horizontal_preview_outside_board_is_invalid(self) -> None:
        """Test that a horizontal ship running past the right edge fails."""
        preview = self.session.preview("I1")
        self.assertFalse(preview.is_valid)
        self.assertIn("does not fit", preview.reason)
        self.assertEqual(
            preview.cells,
            (Coordinate(0, 8), Coordinate(0, 9), Coordinate(0, 10)),
        )
        self.assertFalse(self.session.board.has_ship)

    def test_vertical_preview_outside_board_is_invalid(self) -> None:
        """Test that a vertical ship running past the bottom edge fails."""
        self.session.toggle_orientation()
        preview = self.session.preview("B10")
        self.assertFalse(preview.is_valid)
        self.assertIn("does not fit", preview.reason)
        self.assertFalse(self.session.board.has_ship)

    def test_preview_rejects_malformed_or_outside_coordinates(self) -> None:
        """Test that malformed and out-of-bounds starts raise an error."""
        for target in ("A0", "K1", None):
            with self.subTest(target=target):
                with self.assertRaises(InvalidCoordinateError):
                    self.session.preview(target)  # type: ignore[arg-type]
        self.assertFalse(self.session.board.has_ship)

    def test_preview_is_rejected_after_a_placement(self) -> None:
        """Test that previews are only available while placing."""
        self.session.place("B2")
        with self.assertRaises(InvalidPlacementError):
            self.session.preview("A1")

    def test_orientation_cannot_change_after_a_placement(self) -> None:
        """Test that the orientation is locked once the ship is placed."""
        self.session.place("B2")
        with self.assertRaises(InvalidPlacementError):
            self.session.toggle_orientation()


class PlacementFlowTests(unittest.TestCase):
    """Tests for the sequential Player A to Player B flow."""

    def setUp(self) -> None:
        """Create a fresh session for each flow test."""
        self.session = PlacementSession(ship_length=3)

    def test_first_placement_moves_to_placed_phase(self) -> None:
        """Test that placing Player A's ship enters the PLACED phase."""
        ship = self.session.place("B2")
        self.assertIs(self.session.phase, PlacementPhase.PLACED)
        self.assertEqual(self.session.active_player, "Player A")
        self.assertTrue(self.session.board.has_ship)
        self.assertTrue(self.session.game.board("Player A").has_ship)
        self.assertFalse(self.session.game.board("Player B").has_ship)
        self.assertFalse(self.session.game.is_ready)
        self.assertFalse(self.session.is_complete)
        self.assertEqual(
            ship.cells,
            (Coordinate(1, 1), Coordinate(1, 2), Coordinate(1, 3)),
        )

    def test_invalid_placement_leaves_the_session_placing(self) -> None:
        """Test that a rejected placement does not change the board."""
        with self.assertRaises(InvalidPlacementError):
            self.session.place("I1")
        self.assertIs(self.session.phase, PlacementPhase.PLACING)
        self.assertFalse(self.session.board.has_ship)
        self.assertFalse(self.session.game.is_ready)

    def test_cannot_place_twice_in_the_same_phase(self) -> None:
        """Test that a second click after placement is rejected."""
        self.session.place("B2")
        with self.assertRaises(InvalidPlacementError):
            self.session.place("A1")

    def test_hide_screen_requires_a_placed_ship(self) -> None:
        """Test that hiding is only possible after placement."""
        with self.assertRaises(InvalidPlacementError):
            self.session.hide_screen()

    def test_begin_next_player_requires_handoff(self) -> None:
        """Test that the second player starts only after the handoff."""
        with self.assertRaises(InvalidPlacementError):
            self.session.begin_next_player()
        self.session.place("B2")
        with self.assertRaises(InvalidPlacementError):
            self.session.begin_next_player()

    def test_handoff_reveals_the_second_player(self) -> None:
        """Test that the handoff keeps A's board and starts B empty."""
        self.session.place("B2")
        self.session.hide_screen()
        self.assertIs(self.session.phase, PlacementPhase.HANDOFF)
        self.assertTrue(self.session.is_handoff)
        self.assertEqual(self.session.active_player, "Player A")
        self.assertEqual(self.session.next_player, "Player B")

        self.assertEqual(self.session.begin_next_player(), "Player B")
        self.assertIs(self.session.phase, PlacementPhase.PLACING)
        self.assertEqual(self.session.active_player, "Player B")
        self.assertEqual(self.session.next_player, "Player A")
        self.assertIs(self.session.orientation, Orientation.HORIZONTAL)
        self.assertTrue(self.session.game.board("Player A").has_ship)
        self.assertFalse(self.session.game.board("Player B").has_ship)

    def test_second_placement_completes_the_flow(self) -> None:
        """Test that B's placement and hide complete the placement phase."""
        self.session.place("B2")
        self.session.hide_screen()
        self.session.begin_next_player()
        self.session.toggle_orientation()
        self.session.place("G7")
        self.assertIs(self.session.phase, PlacementPhase.PLACED)
        self.assertFalse(self.session.is_complete)

        self.session.hide_screen()
        self.assertIs(self.session.phase, PlacementPhase.COMPLETE)
        self.assertTrue(self.session.is_complete)
        self.assertTrue(self.session.game.is_ready)
        self.assertTrue(self.session.game.board("Player A").has_ship)
        self.assertTrue(self.session.game.board("Player B").has_ship)
        self.assertFalse(self.session.game.is_game_over)
        self.assertIsNone(self.session.game.winner)

    def test_invalid_second_placement_keeps_phase_placing(self) -> None:
        """Test that B's invalid placement leaves B's board empty."""
        self.session.place("B2")
        self.session.hide_screen()
        self.session.begin_next_player()
        with self.assertRaises(InvalidPlacementError):
            self.session.place("J10")
        self.assertIs(self.session.phase, PlacementPhase.PLACING)
        self.assertFalse(self.session.game.board("Player B").has_ship)

    def test_orientation_resets_for_the_second_player(self) -> None:
        """Test that B starts horizontally even if A chose vertical."""
        self.session.toggle_orientation()
        self.session.place("B2")
        self.session.hide_screen()
        self.session.begin_next_player()
        self.assertIs(self.session.orientation, Orientation.HORIZONTAL)
        preview = self.session.preview("B2")
        self.assertIs(preview.orientation, Orientation.HORIZONTAL)

    def test_actions_are_rejected_after_completion(self) -> None:
        """Test that completed placement rejects further flow actions."""
        self.session.place("B2")
        self.session.hide_screen()
        self.session.begin_next_player()
        self.session.place("G7")
        self.session.hide_screen()

        actions = [
            lambda: self.session.place("A1"),
            lambda: self.session.hide_screen(),
            lambda: self.session.begin_next_player(),
            lambda: self.session.toggle_orientation(),
        ]
        for action in actions:
            with self.subTest(action=action):
                with self.assertRaises(InvalidPlacementError):
                    action()

    def test_full_flow_preserves_both_ship_positions(self) -> None:
        """Test the complete A-to-B sequence and both final ships."""
        first_ship = self.session.place("B2")
        self.session.hide_screen()
        self.session.begin_next_player()
        self.session.toggle_orientation()
        second_ship = self.session.place("G7")
        self.session.hide_screen()

        self.assertEqual(
            first_ship.cells,
            (Coordinate(1, 1), Coordinate(1, 2), Coordinate(1, 3)),
        )
        self.assertEqual(
            second_ship.cells,
            (Coordinate(6, 6), Coordinate(7, 6), Coordinate(8, 6)),
        )
        self.assertTrue(self.session.is_complete)
        self.assertTrue(self.session.game.is_ready)

    def test_reset_returns_to_a_fresh_session(self) -> None:
        """Test that reset clears both ships and starts with Player A."""
        self.session.place("B2")
        self.session.hide_screen()
        self.session.begin_next_player()
        self.session.place("G7")
        self.session.hide_screen()
        self.assertTrue(self.session.is_complete)

        self.session.reset()
        self.assertIs(self.session.phase, PlacementPhase.PLACING)
        self.assertEqual(self.session.active_player, "Player A")
        self.assertIs(self.session.orientation, Orientation.HORIZONTAL)
        self.assertFalse(self.session.game.is_ready)
        self.assertFalse(self.session.game.board("Player A").has_ship)
        self.assertFalse(self.session.game.board("Player B").has_ship)

    def test_multi_ship_fleet_selection_and_placement(self) -> None:
        """Test placing all 5 ships with manual ship selection."""
        session = PlacementSession()
        session.select_ship(4)
        self.assertEqual(session.selected_ship.name, "Destroyer")
        session.place("A1")
        self.assertIs(session.phase, PlacementPhase.PLACING)
        self.assertEqual(session.placed_indices, frozenset({4}))
        self.assertEqual(session.selected_index, 0)
        for row, coord in enumerate(("A2", "A3", "A4", "A5"), start=2):
            session.place(coord)
        self.assertIs(session.phase, PlacementPhase.PLACED)
        self.assertEqual(len(session.board.ships), 5)


if __name__ == "__main__":
    unittest.main()
