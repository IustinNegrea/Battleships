"""Unit tests for ship placement, shot tracking and board inspection."""

from __future__ import annotations

import unittest

from battleships import (
    Board,
    CellState,
    Coordinate,
    DuplicateShotError,
    InvalidCoordinateError,
    InvalidPlacementError,
    InvalidShotError,
    Orientation,
    ShipAlreadyPlacedError,
    ShotResult,
)


class BoardSetupTests(unittest.TestCase):
    """Tests for board construction and empty-board inspection."""

    def test_default_configuration(self) -> None:
        """Test the default configuration."""
        board = Board()
        self.assertEqual(board.size, 10)
        self.assertEqual(board.ship_length, 5)
        self.assertEqual(board.ship_lengths, (5, 4, 3, 3, 2))
        self.assertIsNone(board.ship)
        self.assertFalse(board.has_ship)
        self.assertFalse(board.is_sunk)
        self.assertEqual(board.remaining_ship_cells, 0)
        self.assertEqual(dict(board.shots), {})
        self.assertEqual(board.hits, frozenset())
        self.assertEqual(board.misses, frozenset())

    def test_invalid_dimensions_are_rejected(self) -> None:
        """Test that invalid dimensions are rejected."""
        invalid = [
            {"size": 0},
            {"size": -5},
            {"size": True},
            {"size": 5, "ship_length": 0},
            {"size": 5, "ship_length": -1},
            {"size": 5, "ship_length": 6},
            {"size": 3, "ship_length": True},
        ]
        for arguments in invalid:
            with self.subTest(arguments=arguments):
                with self.assertRaises(ValueError):
                    Board(**arguments)  # type: ignore[arg-type]

    def test_render_empty_board(self) -> None:
        """Test rendering an empty board."""
        board = Board(ship_length=3)
        lines = board.render().splitlines()
        self.assertEqual(lines[0], "   A B C D E F G H I J")
        self.assertEqual(lines[1], " 1 . . . . . . . . . .")
        self.assertEqual(len(lines), 11)

    def test_fleet_overlap_and_individual_sinking(self) -> None:
        """Test multi-ship fleet placement, overlap rejection and sinking."""
        board = Board(size=10, ship_lengths=(3, 2))
        first = board.place_ship("A1", "horizontal", length=3)
        with self.assertRaises(InvalidPlacementError):
            board.place_ship("B1", "vertical", length=2)
        second = board.place_ship("A3", "horizontal", length=2)
        self.assertTrue(board.has_all_ships)
        self.assertIs(board.receive_shot("A3"), ShotResult.HIT)
        self.assertIs(board.receive_shot("B3"), ShotResult.SUNK)
        self.assertTrue(board.is_ship_sunk(second))
        self.assertFalse(board.is_ship_sunk(first))
        self.assertFalse(board.is_sunk)


class BoardPlacementTests(unittest.TestCase):
    """Tests for validation of the single ship placement."""

    def setUp(self) -> None:
        """Create the shared fixture used by each test."""
        self.board = Board(size=5, ship_length=3)

    def test_place_horizontal_ship_with_algebraic_coordinate(self) -> None:
        """Test placing a horizontal ship with an algebraic coordinate."""
        ship = self.board.place_ship("B2", "horizontal")
        self.assertIs(self.board.ship, ship)
        self.assertTrue(self.board.has_ship)
        self.assertIs(ship.orientation, Orientation.HORIZONTAL)
        self.assertEqual(
            ship.cells,
            (Coordinate(1, 1), Coordinate(1, 2), Coordinate(1, 3)),
        )
        for cell in ship.cells:
            self.assertTrue(self.board.has_ship_at(cell))
            self.assertEqual(self.board.cell_state(cell), CellState.SHIP)
        self.assertFalse(self.board.has_ship_at("A1"))
        self.assertEqual(self.board.cell_state("A1"), CellState.EMPTY)

    def test_place_vertical_ship_with_tuple_and_shorthand(self) -> None:
        """Test placing a vertical ship with a tuple and shorthand."""
        ship = self.board.place_ship((1, 2), "v")
        self.assertIs(ship.orientation, Orientation.VERTICAL)
        self.assertEqual(
            ship.cells,
            (Coordinate(1, 2), Coordinate(2, 2), Coordinate(3, 2)),
        )

    def test_ship_can_end_on_last_row_and_column(self) -> None:
        """Test that ship can end on last row and column."""
        horizontal = Board(size=5, ship_length=3)
        horizontal_ship = horizontal.place_ship(Coordinate(4, 2))
        self.assertEqual(
            horizontal_ship.cells,
            (Coordinate(4, 2), Coordinate(4, 3), Coordinate(4, 4)),
        )

        vertical = Board(size=5, ship_length=3)
        vertical_ship = vertical.place_ship(Coordinate(2, 4), "vertical")
        self.assertEqual(
            vertical_ship.cells,
            (Coordinate(2, 4), Coordinate(3, 4), Coordinate(4, 4)),
        )

    def test_horizontal_ship_that_does_not_fit_is_rejected(self) -> None:
        """Test that horizontal ship that does not fit is rejected."""
        with self.assertRaises(InvalidPlacementError):
            self.board.place_ship("D2", "horizontal")
        self.assertFalse(self.board.has_ship)
        self.assertIsNone(self.board.ship)

    def test_vertical_ship_that_does_not_fit_is_rejected(self) -> None:
        """Test that vertical ship that does not fit is rejected."""
        with self.assertRaises(InvalidPlacementError):
            self.board.place_ship("B4", "vertical")
        self.assertFalse(self.board.has_ship)

    def test_start_outside_board_is_invalid_placement(self) -> None:
        """Test that a start cell outside the board is invalid placement."""
        for start in ("F1", "A6", Coordinate(5, 0)):
            with self.subTest(start=start):
                with self.assertRaises(InvalidPlacementError):
                    self.board.place_ship(start)
        self.assertFalse(self.board.has_ship)

    def test_malformed_start_is_rejected_as_invalid_placement(self) -> None:
        """Test that a malformed start is invalid placement."""
        for start in ("not-a-cell", "A0", None):
            with self.subTest(start=start):
                with self.assertRaises(InvalidPlacementError):
                    self.board.place_ship(start)  # type: ignore[arg-type]
        self.assertFalse(self.board.has_ship)

    def test_unknown_orientation_is_invalid_placement(self) -> None:
        """Test that an unknown orientation is invalid placement."""
        with self.assertRaises(InvalidPlacementError):
            self.board.place_ship("A1", "diagonal")
        self.assertFalse(self.board.has_ship)

    def test_second_ship_is_rejected_and_first_one_is_kept(self) -> None:
        """Test that second ship is rejected and first one is kept."""
        first_ship = self.board.place_ship("A1", "horizontal")
        with self.assertRaises(ShipAlreadyPlacedError):
            self.board.place_ship("A5", "vertical")
        self.assertIs(self.board.ship, first_ship)
        self.assertEqual(
            first_ship.cells,
            (Coordinate(0, 0), Coordinate(0, 1), Coordinate(0, 2)),
        )

    def test_ship_longer_than_board_cannot_be_configured(self) -> None:
        """Test that a ship longer than the board cannot be configured."""
        with self.assertRaises(ValueError):
            Board(size=4, ship_length=5)


class BoardShotTests(unittest.TestCase):
    """Tests for shot tracking, duplicate prevention and sunk detection."""

    def setUp(self) -> None:
        """Create the shared fixture used by each test."""
        self.board = Board(size=5, ship_length=3)
        self.board.place_ship((1, 1), Orientation.HORIZONTAL)

    def test_miss_is_recorded_and_inspectable(self) -> None:
        """Test that a miss is recorded and inspectable."""
        result = self.board.receive_shot("A1")
        self.assertIs(result, ShotResult.MISS)
        self.assertTrue(self.board.has_been_shot("A1"))
        self.assertEqual(self.board.cell_state("A1"), CellState.MISS)
        self.assertEqual(self.board.shots[Coordinate(0, 0)], ShotResult.MISS)
        self.assertEqual(self.board.misses, frozenset({Coordinate(0, 0)}))
        self.assertEqual(self.board.hits, frozenset())
        self.assertFalse(self.board.is_sunk)
        self.assertEqual(self.board.remaining_ship_cells, 3)

    def test_two_hits_then_sunk(self) -> None:
        """Test two hits followed by a sunk result."""
        self.assertIs(self.board.receive_shot("B2"), ShotResult.HIT)
        self.assertEqual(self.board.cell_state("B2"), CellState.HIT)
        self.assertEqual(self.board.remaining_ship_cells, 2)
        self.assertFalse(self.board.is_sunk)

        self.assertIs(self.board.receive_shot((1, 2)), ShotResult.HIT)
        self.assertEqual(self.board.remaining_ship_cells, 1)
        self.assertFalse(self.board.is_sunk)

        self.assertIs(
            self.board.receive_shot(Coordinate(1, 3)),
            ShotResult.SUNK,
        )
        self.assertTrue(self.board.is_sunk)
        self.assertEqual(self.board.remaining_ship_cells, 0)
        self.assertEqual(
            self.board.hits,
            frozenset(
                {Coordinate(1, 1), Coordinate(1, 2), Coordinate(1, 3)}
            ),
        )
        self.assertEqual(self.board.misses, frozenset())
        self.assertEqual(self.board.cell_state("C2"), CellState.HIT)
        self.assertIs(self.board.shots[Coordinate(1, 3)], ShotResult.SUNK)

    def test_sinking_order_does_not_matter(self) -> None:
        """Test that sinking order does not matter."""
        self.assertIs(self.board.receive_shot("D2"), ShotResult.HIT)
        self.assertIs(self.board.receive_shot("B2"), ShotResult.HIT)
        self.assertFalse(self.board.is_sunk)
        self.assertIs(self.board.receive_shot("C2"), ShotResult.SUNK)
        self.assertTrue(self.board.is_sunk)

    def test_duplicate_miss_is_rejected_without_changing_history(self) -> None:
        """Test that duplicate miss is rejected without changing history."""
        self.board.receive_shot("A1")
        before = dict(self.board.shots)
        with self.assertRaises(DuplicateShotError) as context:
            self.board.receive_shot(Coordinate(0, 0))
        self.assertIn("A1", str(context.exception))
        self.assertEqual(dict(self.board.shots), before)
        self.assertEqual(self.board.remaining_ship_cells, 3)

    def test_duplicate_hit_is_rejected_without_changing_history(self) -> None:
        """Test that duplicate hit is rejected without changing history."""
        self.board.receive_shot("B2")
        before = dict(self.board.shots)
        with self.assertRaises(DuplicateShotError):
            self.board.receive_shot((1, 1))
        self.assertEqual(dict(self.board.shots), before)
        self.assertEqual(len(self.board.hits), 1)
        self.assertEqual(self.board.remaining_ship_cells, 2)
        self.assertFalse(self.board.is_sunk)

    def test_board_cannot_receive_shots_before_placement(self) -> None:
        """Test that board cannot receive shots before placement."""
        empty_board = Board(size=5, ship_length=3)
        with self.assertRaises(InvalidShotError):
            empty_board.receive_shot("A1")
        self.assertEqual(dict(empty_board.shots), {})

    def test_invalid_targets_are_rejected_without_being_recorded(self) -> None:
        """Test that invalid targets are rejected without being recorded."""
        invalid_targets = ["F1", "A6", (-1, 0), "A0", None, (1, 2, 3)]
        for target in invalid_targets:
            with self.subTest(target=target):
                with self.assertRaises(InvalidCoordinateError):
                    self.board.receive_shot(target)  # type: ignore[arg-type]
        self.assertEqual(dict(self.board.shots), {})

    def test_single_cell_ship_sinks_on_first_hit(self) -> None:
        """Test that a single-cell ship sinks on the first hit."""
        board = Board(size=4, ship_length=1)
        board.place_ship("C3", "horizontal")
        self.assertIs(board.receive_shot("C3"), ShotResult.SUNK)
        self.assertTrue(board.is_sunk)
        self.assertEqual(board.remaining_ship_cells, 0)

    def test_shots_mapping_is_read_only_but_reflects_new_shots(self) -> None:
        """Test that the shots mapping is read-only but live."""
        view = self.board.shots
        with self.assertRaises(TypeError):
            view[Coordinate(0, 0)] = ShotResult.MISS  # type: ignore[index]
        self.board.receive_shot("A1")
        self.assertIs(view[Coordinate(0, 0)], ShotResult.MISS)


class BoardInspectionTests(unittest.TestCase):
    """Tests for coordinate conversion, helper validation and rendering."""

    def setUp(self) -> None:
        """Create the shared fixture used by each test."""
        self.board = Board(size=5, ship_length=3)
        self.board.place_ship((1, 1), Orientation.HORIZONTAL)

    def test_is_inside_accepts_all_supported_forms(self) -> None:
        """Test that is_inside accepts all supported coordinate forms."""
        self.assertTrue(self.board.is_inside("A1"))
        self.assertTrue(self.board.is_inside("E5"))
        self.assertTrue(self.board.is_inside((4, 4)))
        self.assertTrue(self.board.is_inside(Coordinate(0, 4)))

    def test_is_inside_is_false_for_outside_or_malformed_values(self) -> None:
        """Test that is_inside is false for invalid values."""
        invalid = ["F1", "A6", "A0", "not-a-cell", (5, 0), (-1, 0), None]
        for target in invalid:
            with self.subTest(target=target):
                self.assertFalse(
                    self.board.is_inside(target)  # type: ignore[arg-type]
                )

    def test_inspection_helpers_reject_invalid_coordinates(self) -> None:
        """Test that inspection helpers reject invalid coordinates."""
        for helper in (
            self.board.has_been_shot,
            self.board.has_ship_at,
            self.board.cell_state,
        ):
            with self.subTest(helper=helper.__name__):
                with self.assertRaises(InvalidCoordinateError):
                    helper("F1")
                with self.assertRaises(InvalidCoordinateError):
                    helper((-1, 0))

    def test_render_hides_or_shows_unshot_ships(self) -> None:
        """Test that render hides or shows unshot ships."""
        board = Board(size=3, ship_length=2)
        board.place_ship("A1", "horizontal")
        self.assertEqual(
            board.render(),
            "  A B C\n1 . . .\n2 . . .\n3 . . .",
        )
        self.assertEqual(
            board.render(show_ships=True),
            "  A B C\n1 S S .\n2 . . .\n3 . . .",
        )

    def test_render_marks_hits_and_misses(self) -> None:
        """Test that render marks hits and misses."""
        board = Board(size=3, ship_length=2)
        board.place_ship("A1", "horizontal")
        board.receive_shot("A1")
        board.receive_shot("C3")
        self.assertEqual(
            board.render(show_ships=True),
            "  A B C\n1 X S .\n2 . . .\n3 . . O",
        )
        self.assertEqual(
            board.render(),
            "  A B C\n1 X . .\n2 . . .\n3 . . O",
        )
        board.receive_shot("B1")
        expected = "  A B C\n1 X X .\n2 . . .\n3 . . O"
        self.assertEqual(board.render(), expected)
        self.assertEqual(board.render(show_ships=True), expected)


if __name__ == "__main__":
    unittest.main()
