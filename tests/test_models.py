"""Unit tests for coordinates, orientations, ships and result helpers."""

from __future__ import annotations

import unittest

from battleships import (
    Coordinate,
    InvalidCoordinateError,
    Orientation,
    Ship,
    ShotResult,
)


class CoordinateTests(unittest.TestCase):
    """Tests for the zero-based Coordinate value object."""

    def test_stores_zero_based_row_and_column(self) -> None:
        """Test that zero-based row and column are stored."""
        coordinate = Coordinate(2, 3)
        self.assertEqual(coordinate.row, 2)
        self.assertEqual(coordinate.column, 3)
        self.assertEqual(coordinate.to_tuple(), (2, 3))

    def test_coordinates_are_hashable_and_compare_by_value(self) -> None:
        """Test that coordinates are hashable and compare by value."""
        self.assertEqual(Coordinate(1, 2), Coordinate(1, 2))
        self.assertNotEqual(Coordinate(1, 2), Coordinate(2, 1))
        mapping = {Coordinate(1, 2): "hit"}
        self.assertEqual(mapping[Coordinate(1, 2)], "hit")

    def test_negative_values_are_rejected(self) -> None:
        """Test that negative values are rejected."""
        with self.assertRaises(InvalidCoordinateError):
            Coordinate(-1, 0)
        with self.assertRaises(InvalidCoordinateError):
            Coordinate(0, -1)

    def test_non_integer_values_are_rejected(self) -> None:
        """Test that non-integer values are rejected."""
        invalid_values = [(True, 0), (0, False), (1.0, 0), ("1", 0)]
        for row, column in invalid_values:
            with self.subTest(row=row, column=column):
                with self.assertRaises(InvalidCoordinateError):
                    Coordinate(row, column)  # type: ignore[arg-type]

    def test_from_algebraic_maps_column_letter_and_row_number(self) -> None:
        """Test that from_algebraic maps a column letter and row number."""
        self.assertEqual(Coordinate.from_algebraic("A1"), Coordinate(0, 0))
        self.assertEqual(Coordinate.from_algebraic("B3"), Coordinate(2, 1))
        self.assertEqual(Coordinate.from_algebraic("J10"), Coordinate(9, 9))

    def test_from_algebraic_ignores_case_and_whitespace(self) -> None:
        """Test that from_algebraic ignores case and whitespace."""
        self.assertEqual(Coordinate.from_algebraic("  c4 "), Coordinate(3, 2))

    def test_from_algebraic_supports_multi_letter_columns(self) -> None:
        """Test that from_algebraic supports multi-letter columns."""
        self.assertEqual(
            Coordinate.from_algebraic("AA1", board_size=30),
            Coordinate(0, 26),
        )
        self.assertEqual(
            Coordinate.from_algebraic("AD30", board_size=30),
            Coordinate(29, 29),
        )

    def test_from_algebraic_rejects_malformed_notation(self) -> None:
        """Test that from_algebraic rejects malformed notation."""
        malformed = ["", "A", "1", "A0", "A-1", "A 1", "3B", "A1B", None]
        for notation in malformed:
            with self.subTest(notation=notation):
                with self.assertRaises(InvalidCoordinateError):
                    Coordinate.from_algebraic(  # type: ignore[arg-type]
                        notation
                    )

    def test_from_algebraic_rejects_positions_outside_the_board(self) -> None:
        """Test that from_algebraic rejects positions outside the board."""
        invalid = [("K1", 10), ("A11", 10), ("AA1", 10), ("A1", 0)]
        for notation, board_size in invalid:
            with self.subTest(notation=notation, board_size=board_size):
                with self.assertRaises((InvalidCoordinateError, ValueError)):
                    Coordinate.from_algebraic(notation, board_size=board_size)

    def test_to_algebraic_formats_known_positions(self) -> None:
        """Test that to_algebraic formats known positions."""
        self.assertEqual(Coordinate(0, 0).to_algebraic(), "A1")
        self.assertEqual(Coordinate(2, 1).to_algebraic(), "B3")
        self.assertEqual(Coordinate(9, 9).to_algebraic(), "J10")
        self.assertEqual(Coordinate(29, 29).to_algebraic(30), "AD30")

    def test_algebraic_round_trip(self) -> None:
        """Test that algebraic notation survives a round trip."""
        coordinates = (Coordinate(0, 0), Coordinate(2, 1), Coordinate(9, 9))
        for coordinate in coordinates:
            with self.subTest(coordinate=coordinate):
                notation = coordinate.to_algebraic()
                parsed = Coordinate.from_algebraic(notation)
                self.assertEqual(parsed, coordinate)

    def test_to_algebraic_rejects_position_outside_board(self) -> None:
        """Test that to_algebraic rejects a position outside the board."""
        with self.assertRaises(InvalidCoordinateError):
            Coordinate(10, 0).to_algebraic()
        with self.assertRaises(ValueError):
            Coordinate(0, 0).to_algebraic(0)

    def test_is_within_checks_both_axes(self) -> None:
        """Test that is_within checks both axes."""
        self.assertTrue(Coordinate(0, 0).is_within(10))
        self.assertTrue(Coordinate(9, 9).is_within(10))
        self.assertFalse(Coordinate(10, 0).is_within(10))
        self.assertFalse(Coordinate(0, 10).is_within(10))
        with self.assertRaises(ValueError):
            Coordinate(0, 0).is_within(-1)


class OrientationTests(unittest.TestCase):
    """Tests for orientation parsing."""

    def test_parse_accepts_full_names_and_shorthand(self) -> None:
        """Test that Orientation.parse accepts full names and shorthand."""
        cases = {
            "h": Orientation.HORIZONTAL,
            "H": Orientation.HORIZONTAL,
            " horizontal ": Orientation.HORIZONTAL,
            "v": Orientation.VERTICAL,
            "V": Orientation.VERTICAL,
            "Vertical": Orientation.VERTICAL,
        }
        for raw_value, expected in cases.items():
            with self.subTest(raw_value=raw_value):
                self.assertIs(Orientation.parse(raw_value), expected)

    def test_parse_returns_existing_enum_member(self) -> None:
        """Test that Orientation.parse returns an existing member."""
        self.assertIs(
            Orientation.parse(Orientation.VERTICAL),
            Orientation.VERTICAL,
        )

    def test_parse_rejects_unknown_orientation(self) -> None:
        """Test that Orientation.parse rejects unknown orientations."""
        for invalid in ("diagonal", "", None, 1):
            with self.subTest(invalid=invalid):
                with self.assertRaises(ValueError):
                    Orientation.parse(invalid)  # type: ignore[arg-type]


class ShipTests(unittest.TestCase):
    """Tests for the immutable Ship geometry value object."""

    def test_horizontal_ship_extends_to_the_right(self) -> None:
        """Test that horizontal ship extends to the right."""
        ship = Ship(Coordinate(2, 1), Orientation.HORIZONTAL, 3)
        self.assertEqual(
            ship.cells,
            (Coordinate(2, 1), Coordinate(2, 2), Coordinate(2, 3)),
        )

    def test_vertical_ship_extends_downwards(self) -> None:
        """Test that vertical ship extends downwards."""
        ship = Ship(Coordinate(2, 1), Orientation.VERTICAL, 3)
        self.assertEqual(
            ship.cells,
            (Coordinate(2, 1), Coordinate(3, 1), Coordinate(4, 1)),
        )

    def test_single_cell_ship(self) -> None:
        """Test a single-cell ship."""
        ship = Ship(Coordinate(0, 0), Orientation.HORIZONTAL, 1)
        self.assertEqual(ship.cells, (Coordinate(0, 0),))
        self.assertTrue(ship.occupies(Coordinate(0, 0)))
        self.assertFalse(ship.occupies(Coordinate(0, 1)))

    def test_occupies_checks_all_ship_cells(self) -> None:
        """Test that occupies checks all cells of the ship."""
        ship = Ship(Coordinate(1, 1), Orientation.VERTICAL, 3)
        self.assertTrue(ship.occupies(Coordinate(1, 1)))
        self.assertTrue(ship.occupies(Coordinate(2, 1)))
        self.assertTrue(ship.occupies(Coordinate(3, 1)))
        self.assertFalse(ship.occupies(Coordinate(1, 2)))

    def test_invalid_length_is_rejected(self) -> None:
        """Test that invalid length is rejected."""
        for length in (0, -1, True, 1.5):
            with self.subTest(length=length):
                with self.assertRaises(ValueError):
                    Ship(
                        Coordinate(0, 0),
                        Orientation.HORIZONTAL,
                        length,  # type: ignore[arg-type]
                    )

    def test_wrong_component_types_are_rejected(self) -> None:
        """Test that wrong component types are rejected."""
        with self.assertRaises(TypeError):
            Ship((0, 0), Orientation.HORIZONTAL, 3)  # type: ignore[arg-type]
        with self.assertRaises(TypeError):
            Ship(Coordinate(0, 0), "horizontal", 3)  # type: ignore[arg-type]


class ShotResultTests(unittest.TestCase):
    """Tests for the result helper properties."""

    def test_is_hit_is_true_for_hit_and_sunk(self) -> None:
        """Test that is_hit is true for HIT and SUNK."""
        self.assertFalse(ShotResult.MISS.is_hit)
        self.assertTrue(ShotResult.HIT.is_hit)
        self.assertTrue(ShotResult.SUNK.is_hit)

    def test_is_sunk_is_true_only_for_sunk(self) -> None:
        """Test that is_sunk is true only for SUNK."""
        self.assertFalse(ShotResult.MISS.is_sunk)
        self.assertFalse(ShotResult.HIT.is_sunk)
        self.assertTrue(ShotResult.SUNK.is_sunk)


if __name__ == "__main__":
    unittest.main()
