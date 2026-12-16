"""Tkinter interface for the complete Battleships match flow.

The window opens on a start menu with START, OPTIONS and EXIT actions. START
begins a fresh match: each player places one hidden ship, then players
alternate clicking cells on the opponent's board. Fired cells receive
persistent hit/miss markers and are locked. Sinking the enemy ship ends the
match and opens a modal winner dialog offering a restart or an exit.
"""

from __future__ import annotations

import math
import random
import tkinter as tk
import tkinter.font as tkfont
from typing import Callable, Dict, Optional, Set, Tuple

from .board import Board
from .errors import BattleshipError, DuplicateShotError
from .firing import FiringPhase, FiringSession
from .models import (
    CellState,
    Coordinate,
    Orientation,
    ShotResult,
    column_index_to_label,
)
from .placement import PlacementPhase, PlacementPreview, PlacementSession

WINDOW_BG = "#301909"
CARD_BG = "#b3935d"
HEADER_BG = CARD_BG
HEADER_FG = "#000000"
TEXT_FG = "#301909"
MUTED_FG = "#4a2c10"
COORD_FG = "#301909"
NOISE_COLOR = "#754d1c"
GRID_LINE = "#301909"
WATER_COLOR = "#754d1c"
SHIP_COLOR = "#301909"
MISS_COLOR = "#9a7a4f"
HIT_MARK_COLOR = "#e53935"
HIT_MARK_SHADOW = "#4a0d08"
PREVIEW_VALID = SHIP_COLOR
ACCENT_BG = "#301909"
ACCENT_ACTIVE_BG = "#4a2c10"
BUTTON_FG = "#f2e6cf"
SECONDARY_BG = "#754d1c"
SECONDARY_ACTIVE_BG = "#8a5f2b"
SECONDARY_FG = "#f2e6cf"

LABEL_GUTTER = 34
HOVER_LEAVE_DELAY_MS = 30
CARD_RADIUS = 10
BUTTON_RADIUS = 6
OUTER_MARGIN = 20
HEADER_TOP = 18
HEADER_HEIGHT = 88
SCREEN_GAP = 14
BOTTOM_MARGIN = 18
BACKGROUND_NOISE = WATER_COLOR
DISABLED_FG = "#b8a587"

TITLE_FONT = ("Segoe UI", 22, "bold")
SUBTITLE_FONT = ("Segoe UI", 11)
PLAYER_FONT = ("Segoe UI", 16, "bold")
BODY_FONT = ("Segoe UI", 10)
SMALL_FONT = ("Segoe UI", 9)
COORD_FONT = ("Segoe UI", 12, "bold")
CELL_FONT = ("Segoe UI", 11, "bold")
STATUS_FONT = ("Segoe UI", 11)
BUTTON_FONT = ("Segoe UI", 10, "bold")
MENU_TITLE_FONT = ("Segoe UI", 40, "bold")
MENU_SUBTITLE_FONT = ("Segoe UI", 13)
MENU_BUTTON_FONT = ("Segoe UI", 14, "bold")
DIALOG_TITLE_FONT = ("Segoe UI", 24, "bold")

MENU_TITLE_OFFSET = 0.26
DIALOG_WIDTH = 460
DIALOG_HEIGHT = 300


class NoiseCanvas(tk.Canvas):
    """Canvas that tiles a subtle noise texture on its background."""

    def __init__(
        self,
        master: tk.Misc,
        background: str,
        noise: str,
        *,
        tile_size: int = 64,
        density: int = 90,
        seed: int = 42,
        radius: int = 0,
        border: Optional[str] = None,
        outer_background: str = WINDOW_BG,
    ) -> None:
        """Create the noise tile and redraw it whenever the canvas resizes."""
        super().__init__(
            master,
            bg=outer_background if radius else background,
            bd=0,
            highlightthickness=0,
        )
        self._background = background
        self._noise = noise
        self._tile_size = tile_size
        self._radius = radius
        self._border = border
        self._outer_background = outer_background
        self._offset = (0, 0)
        self._tile = self._make_tile(
            background,
            noise,
            tile_size,
            density,
            seed,
        )
        self.bind("<Configure>", self._redraw)

    def _make_tile(
        self,
        background: str,
        noise: str,
        tile_size: int,
        density: int,
        seed: int,
    ) -> tk.PhotoImage:
        """Generate a repeatable noise tile as a PhotoImage."""
        tile = tk.PhotoImage(
            master=self,
            width=tile_size,
            height=tile_size,
        )
        tile.put(background, to=(0, 0, tile_size, tile_size))
        generator = random.Random(seed)
        for _ in range(density):
            x = generator.randrange(tile_size)
            y = generator.randrange(tile_size)
            tile.put(noise, to=(x, y, x + 1, y + 1))
        return tile

    def set_noise_offset(self, offset_x: int, offset_y: int) -> None:
        """Shift the tiled noise so adjacent canvases stay aligned."""
        size = self._tile_size
        self._offset = (offset_x % size, offset_y % size)
        width = max(self.winfo_width(), 1)
        height = max(self.winfo_height(), 1)
        self._redraw_values(width, height)

    @staticmethod
    def _arc_points(
        center_x: float,
        center_y: float,
        radius: float,
        start: float,
        end: float,
        steps: int = 6,
    ) -> list:
        """Return points along a circular arc in radians."""
        return [
            (
                center_x
                + radius * math.cos(start + (end - start) * i / steps),
                center_y
                + radius * math.sin(start + (end - start) * i / steps),
            )
            for i in range(steps + 1)
        ]

    @classmethod
    def _corner_polygons(
        cls,
        width: int,
        height: int,
        radius: int,
    ) -> Tuple[list, list, list, list]:
        """Build the four corner masks outside a rounded rectangle."""
        r = radius
        half_pi = math.pi / 2.0
        top_left = [(0, 0)] + cls._arc_points(
            r, r, r, -half_pi, -math.pi
        )
        top_right = [(width, 0)] + cls._arc_points(
            width - r, r, r, -half_pi, 0.0
        )
        bottom_right = [(width, height)] + cls._arc_points(
            width - r, height - r, r, 0.0, half_pi
        )
        bottom_left = [(0, height)] + cls._arc_points(
            r, height - r, r, half_pi, math.pi
        )
        return top_left, top_right, bottom_right, bottom_left

    @classmethod
    def _rounded_outline(
        cls,
        width: int,
        height: int,
        radius: int,
    ) -> list:
        """Build the closed point list for a rounded rectangle outline."""
        w = width - 1
        h = height - 1
        r = radius
        half_pi = math.pi / 2.0
        points = [(r, 0), (w - r, 0)]
        points += cls._arc_points(w - r, r, r, -half_pi, 0.0)
        points += [(w, r), (w, h - r)]
        points += cls._arc_points(w - r, h - r, r, 0.0, half_pi)
        points += [(w - r, h), (r, h)]
        points += cls._arc_points(r, h - r, r, half_pi, math.pi)
        points += [(0, h - r), (0, r)]
        points += cls._arc_points(r, r, r, math.pi, 3.0 * half_pi)
        points.append((r, 0))
        return points

    def _redraw(self, event: tk.Event) -> None:
        """Repaint the noise background for the new canvas size."""
        self._redraw_values(max(event.width, 1), max(event.height, 1))

    def _redraw_values(self, width: int, height: int) -> None:
        """Tile noise, clip rounded corners and keep content above them."""
        self.delete("noise")
        self.delete("frame")
        self.create_rectangle(
            0,
            0,
            width,
            height,
            fill=self._background,
            outline="",
            tags="noise",
        )
        offset_x, offset_y = self._offset
        start_x = -(offset_x % self._tile_size)
        start_y = -(offset_y % self._tile_size)
        for y in range(start_y, height, self._tile_size):
            for x in range(start_x, width, self._tile_size):
                self.create_image(
                    x,
                    y,
                    image=self._tile,
                    anchor="nw",
                    tags="noise",
                )
        if self._radius > 0:
            for polygon in self._corner_polygons(
                width, height, self._radius
            ):
                self.create_polygon(
                    polygon,
                    fill=self._outer_background,
                    outline="",
                    tags="frame",
                )
            if self._border:
                self.create_line(
                    self._rounded_outline(width, height, self._radius),
                    fill=self._border,
                    width=1,
                    tags="frame",
                )
        self.tag_raise("content")


class PaperCanvas(NoiseCanvas):
    """Rounded beige paper card with noise visible behind its content."""

    def __init__(self, master: tk.Misc) -> None:
        """Create a paper card using the shared palette."""
        super().__init__(
            master,
            CARD_BG,
            NOISE_COLOR,
            radius=CARD_RADIUS,
            border=GRID_LINE,
            outer_background=WINDOW_BG,
        )


class RoundedButton(tk.Canvas):
    """Canvas-drawn button with subtly rounded corners."""

    def __init__(
        self,
        master: tk.Misc,
        text: str = "",
        command: Optional[Callable[[], None]] = None,
        *,
        bg: str = ACCENT_BG,
        fg: str = BUTTON_FG,
        activebackground: str = ACCENT_ACTIVE_BG,
        activeforeground: Optional[str] = None,
        font: Tuple = BUTTON_FONT,
        padx: int = 12,
        pady: int = 6,
        radius: int = BUTTON_RADIUS,
        surface: Optional[PaperCanvas] = None,
    ) -> None:
        """Store button state and bind pointer interactions."""
        super().__init__(
            master,
            highlightthickness=0,
            bd=0,
            bg=CARD_BG,
            cursor="hand2",
        )
        self._text = text
        self._command = command
        self._base_bg = bg
        self._base_fg = fg
        self._active_bg = activebackground
        self._active_fg = activeforeground or fg
        self._font = font
        self._padx = padx
        self._pady = pady
        self._radius = radius
        self._state = tk.NORMAL
        self._hover = False
        self._pressed = False
        self._surface = surface
        self._surface_bg = (
            surface._background if surface is not None else CARD_BG
        )
        self._surface_tile = (
            surface._tile if surface is not None else None
        )
        self._update_size()
        self.bind("<Configure>", self._on_configure)
        self.bind("<Enter>", self._on_enter)
        self.bind("<Leave>", self._on_leave)
        self.bind("<ButtonPress-1>", self._on_press)
        self.bind("<ButtonRelease-1>", self._on_release)

    def _update_size(self) -> None:
        """Resize the canvas to fit the current text and padding."""
        font = tkfont.Font(root=self, font=self._font)
        width = font.measure(self._text) + 2 * self._padx
        height = font.metrics("linespace") + 2 * self._pady
        self._fixed_width = max(width, 1)
        self._fixed_height = max(height, 1)
        super().configure(
            width=self._fixed_width,
            height=self._fixed_height,
        )

    @classmethod
    def _rounded_points(
        cls,
        width: int,
        height: int,
        radius: int,
    ) -> list:
        """Return points outlining a rounded rectangle."""
        w = max(width - 1, 1)
        h = max(height - 1, 1)
        r = min(radius, w / 2.0, h / 2.0)
        half_pi = math.pi / 2.0
        points = []
        points += cls._arc_points(
            w - r, r, r, -half_pi, 0.0
        )
        points += cls._arc_points(w - r, h - r, r, 0.0, half_pi)
        points += cls._arc_points(r, h - r, r, half_pi, math.pi)
        points += cls._arc_points(r, r, r, math.pi, 3.0 * half_pi)
        return points

    @staticmethod
    def _arc_points(
        center_x: float,
        center_y: float,
        radius: float,
        start: float,
        end: float,
        steps: int = 5,
    ) -> list:
        """Return points along a circular arc."""
        return [
            (
                center_x
                + radius * math.cos(start + (end - start) * i / steps),
                center_y
                + radius * math.sin(start + (end - start) * i / steps),
            )
            for i in range(steps + 1)
        ]

    def _on_configure(self, _event: tk.Event) -> None:
        """Repaint when the geometry manager assigns a new size."""
        self._redraw()

    def _redraw(self) -> None:
        """Draw the button surface, rounded body and label."""
        self.delete("all")
        width = max(self.winfo_width(), self._fixed_width)
        height = max(self.winfo_height(), self._fixed_height)
        self.create_rectangle(
            0,
            0,
            width,
            height,
            fill=self._surface_bg,
            outline="",
        )
        if self._surface_tile is not None:
            for y in range(0, height, 64):
                for x in range(0, width, 64):
                    self.create_image(
                        x,
                        y,
                        image=self._surface_tile,
                        anchor="nw",
                    )
        if self._state == tk.DISABLED:
            fill = self._base_bg
            foreground = DISABLED_FG
        elif self._pressed or self._hover:
            fill = self._active_bg
            foreground = self._active_fg
        else:
            fill = self._base_bg
            foreground = self._base_fg
        self.create_polygon(
            self._rounded_points(width, height, self._radius),
            fill=fill,
            outline="",
        )
        self.create_text(
            width / 2.0,
            height / 2.0,
            text=self._text,
            fill=foreground,
            font=self._font,
            anchor="center",
        )

    def _on_enter(self, _event: tk.Event) -> None:
        """Highlight the button while the pointer is over it."""
        if self._state != tk.DISABLED:
            self._hover = True
            self._redraw()

    def _on_leave(self, _event: tk.Event) -> None:
        """Remove hover and pressed states when the pointer leaves."""
        self._hover = False
        self._pressed = False
        self._redraw()

    def _on_press(self, _event: tk.Event) -> None:
        """Track a mouse press on an enabled button."""
        if self._state != tk.DISABLED:
            self._pressed = True
            self._redraw()

    def _on_release(self, event: tk.Event) -> None:
        """Invoke the command when released inside an enabled button."""
        if self._state == tk.DISABLED or not self._pressed:
            return
        self._pressed = False
        inside = (
            0 <= event.x < self.winfo_width()
            and 0 <= event.y < self.winfo_height()
        )
        self._redraw()
        if inside and self._command is not None:
            self._command()

    def configure(self, cnf: Optional[dict] = None, **kwargs) -> None:
        """Support the subset of button options used by the app."""
        if cnf:
            kwargs.update(cnf)
        changed = False
        if "text" in kwargs:
            self._text = str(kwargs["text"])
            changed = True
        if "state" in kwargs:
            self._state = str(kwargs["state"])
            self.cursor = "hand2" if self._state == tk.NORMAL else "arrow"
            changed = True
        if "font" in kwargs:
            self._font = kwargs["font"]
            changed = True
        if "padx" in kwargs:
            self._padx = int(kwargs["padx"])
            changed = True
        if "pady" in kwargs:
            self._pady = int(kwargs["pady"])
            changed = True
        if "bg" in kwargs:
            self._base_bg = kwargs["bg"]
            changed = True
        if "fg" in kwargs:
            self._base_fg = kwargs["fg"]
            changed = True
        if "activebackground" in kwargs:
            self._active_bg = kwargs["activebackground"]
            changed = True
        if "activeforeground" in kwargs:
            self._active_fg = kwargs["activeforeground"]
            changed = True
        if changed:
            self._update_size()
            self._redraw()

    config = configure

    def cget(self, key: str):
        """Return button options used by the application and checks."""
        if key == "text":
            return self._text
        if key == "state":
            return self._state
        if key == "font":
            return self._font
        if key == "bg":
            return self._base_bg
        if key == "fg":
            return self._base_fg
        return super().cget(key)

    def __getitem__(self, key: str):
        """Allow dictionary-style option lookup."""
        return self.cget(key)


class BoardGrid(NoiseCanvas):
    """Clickable grid used to display one player's board.

    Cells are rounded rectangles drawn directly on the canvas, so hit marks
    can be drawn on top of them.

    Args:
        master: Parent Tk widget.
        size: Width and height of the square grid.
        on_click: Callback receiving the clicked coordinate.
        on_enter: Callback receiving the hovered coordinate.
        on_leave: Callback invoked when the pointer leaves the grid.
    """

    def __init__(
        self,
        master: tk.Misc,
        size: int,
        on_click: Callable[[Coordinate], None],
        on_enter: Callable[[Coordinate], None],
        on_leave: Callable[[], None],
    ) -> None:
        """Create the noise background, cell state and pointer bindings."""
        super().__init__(master, CARD_BG, NOISE_COLOR)
        self._size = size
        self._on_click = on_click
        self._on_enter = on_enter
        self._on_leave = on_leave
        self._board: Optional[Board] = None
        self._show_ship = True
        self._preview_cells: Tuple[Coordinate, ...] = ()
        self._locked_cells: Set[Coordinate] = set()
        self._enabled = False
        self._hovered: Optional[Coordinate] = None
        self._cells: Dict[Coordinate, int] = {}
        self._marks: Dict[Coordinate, Tuple[int, ...]] = {}
        self._origin_x = 0.0
        self._origin_y = 0.0
        self._gutter = float(LABEL_GUTTER)
        self._cell = 1.0
        self.bind("<Button-1>", self._on_click_event)
        self.bind("<Motion>", self._on_motion)
        self.bind("<Leave>", self._on_leave_event)

    @staticmethod
    def _rounded_rect_points(
        left: float,
        top: float,
        right: float,
        bottom: float,
        radius: float,
    ) -> list:
        """Return a closed polygon approximating a rounded rectangle."""
        r = max(
            min(radius, (right - left) / 2.0, (bottom - top) / 2.0),
            0.0,
        )
        if r <= 0:
            return [
                (left, top),
                (right, top),
                (right, bottom),
                (left, bottom),
            ]
        points = []
        points += NoiseCanvas._arc_points(
            right - r,
            top + r,
            r,
            -math.pi / 2.0,
            0.0,
            steps=4,
        )
        points += NoiseCanvas._arc_points(
            right - r,
            bottom - r,
            r,
            0.0,
            math.pi / 2.0,
            steps=4,
        )
        points += NoiseCanvas._arc_points(
            left + r,
            bottom - r,
            r,
            math.pi / 2.0,
            math.pi,
            steps=4,
        )
        points += NoiseCanvas._arc_points(
            left + r,
            top + r,
            r,
            math.pi,
            3.0 * math.pi / 2.0,
            steps=4,
        )
        return points

    def _redraw(self, event: tk.Event) -> None:
        """Draw paper noise, then rounded cells, labels and hit marks."""
        super()._redraw(event)
        width = max(event.width, 1)
        height = max(event.height, 1)
        self._layout_board(width, height)

    def set_noise_offset(self, offset_x: int, offset_y: int) -> None:
        """Keep the grid noise aligned with the surrounding paper host."""
        super().set_noise_offset(offset_x, offset_y)
        width = max(self.winfo_width(), 1)
        height = max(self.winfo_height(), 1)
        self._layout_board(width, height)

    def _cell_box(
        self,
        coordinate: Coordinate,
    ) -> Tuple[float, float, float, float]:
        """Return the rounded cell's outer left, top, right and bottom."""
        gap = 2.0
        left = (
            self._origin_x
            + self._gutter
            + coordinate.column * self._cell
            + gap
        )
        top = (
            self._origin_y
            + self._gutter
            + coordinate.row * self._cell
            + gap
        )
        return (
            left,
            top,
            left + self._cell - 2.0 * gap,
            top + self._cell - 2.0 * gap,
        )

    def _layout_board(self, width: int, height: int) -> None:
        """Position rounded cells, coordinate labels and hit marks."""
        self.delete("labels")
        self.delete("cells")
        self.delete("marks")
        self._marks = {}
        side = min(width, height)
        gutter = (
            min(LABEL_GUTTER, max(side // 4, 1))
            if side < 120
            else LABEL_GUTTER
        )
        cell = (side - gutter) / self._size
        origin_x = (width - side) / 2.0
        origin_y = (height - side) / 2.0
        self._origin_x = origin_x
        self._origin_y = origin_y
        self._gutter = float(gutter)
        self._cell = cell
        tile = max(cell - 4.0, 1.0)
        radius = max(3.0, min(7.0, tile * 0.14))
        for row in range(self._size):
            for column in range(self._size):
                coordinate = Coordinate(row, column)
                left, top, right, bottom = self._cell_box(coordinate)
                item = self.create_polygon(
                    self._rounded_rect_points(
                        left,
                        top,
                        right,
                        bottom,
                        radius,
                    ),
                    fill=WATER_COLOR,
                    outline="",
                    tags="cells",
                )
                self._cells[coordinate] = item
        self._paint_all()
        for column in range(self._size):
            center_x = origin_x + gutter + (column + 0.5) * cell
            self.create_text(
                center_x,
                origin_y + gutter / 2.0,
                text=column_index_to_label(column),
                fill=COORD_FG,
                font=COORD_FONT,
                tags="labels",
            )
        for row in range(self._size):
            center_y = origin_y + gutter + (row + 0.5) * cell
            self.create_text(
                origin_x + gutter / 2.0,
                center_y,
                text=str(row + 1),
                fill=COORD_FG,
                font=COORD_FONT,
                tags="labels",
            )
        self.tag_raise("labels")

    def _cell_at(self, x: int, y: int) -> Optional[Coordinate]:
        """Return the cell under a canvas point, or None outside the grid."""
        if self._cell <= 0:
            return None
        grid_left = self._origin_x + self._gutter
        grid_top = self._origin_y + self._gutter
        grid_size = self._cell * self._size
        if not (grid_left <= x < grid_left + grid_size):
            return None
        if not (grid_top <= y < grid_top + grid_size):
            return None
        column = int((x - grid_left) // self._cell)
        row = int((y - grid_top) // self._cell)
        if 0 <= row < self._size and 0 <= column < self._size:
            return Coordinate(row, column)
        return None

    def _on_click_event(self, event: tk.Event) -> None:
        """Forward a canvas click to the cell under the pointer."""
        coordinate = self._cell_at(event.x, event.y)
        if coordinate is not None:
            self._click(coordinate)

    def _on_motion(self, event: tk.Event) -> None:
        """Track hovered cells and update the pointer cursor."""
        coordinate = self._cell_at(event.x, event.y)
        if coordinate == self._hovered:
            return
        previous = self._hovered
        self._hovered = coordinate
        if (
            coordinate is not None
            and self._enabled
            and coordinate not in self._locked_cells
        ):
            self.configure(cursor="hand2")
            self._enter(coordinate)
            return
        self.configure(cursor="arrow")
        if previous is not None and previous not in self._locked_cells:
            self._leave()

    def _on_leave_event(self, _event: tk.Event) -> None:
        """Clear hover state when the pointer leaves the canvas."""
        self._hovered = None
        self.configure(cursor="arrow")
        self._leave()

    def _paint_all(self) -> None:
        """Repaint every cell from the current board state."""
        for coordinate in self._cells:
            self._paint(coordinate)

    def _clear_mark(self, coordinate: Coordinate) -> None:
        """Remove any hit mark previously drawn over a cell."""
        for item in self._marks.pop(coordinate, ()):
            self.delete(item)

    def _draw_hit_mark(self, coordinate: Coordinate) -> None:
        """Draw a large red X over a hit cell."""
        left, top, right, bottom = self._cell_box(coordinate)
        tile = right - left
        inset = tile * 0.17
        x1 = left + inset
        x2 = right - inset
        y1 = top + inset
        y2 = bottom - inset
        width = max(3.5, tile * 0.125)
        items = []
        for color, line_width in (
            (HIT_MARK_SHADOW, width + 2.0),
            (HIT_MARK_COLOR, width),
        ):
            items.append(
                self.create_line(
                    x1,
                    y1,
                    x2,
                    y2,
                    fill=color,
                    width=line_width,
                    capstyle=tk.ROUND,
                    tags="marks",
                )
            )
            items.append(
                self.create_line(
                    x1,
                    y2,
                    x2,
                    y1,
                    fill=color,
                    width=line_width,
                    capstyle=tk.ROUND,
                    tags="marks",
                )
            )
        self._marks[coordinate] = tuple(items)
        self.tag_raise("marks")

    def _refresh_cursor(self) -> None:
        """Use a hand cursor only over an enabled, unlocked cell."""
        if (
            self._enabled
            and self._hovered is not None
            and self._hovered not in self._locked_cells
        ):
            self.configure(cursor="hand2")
        else:
            self.configure(cursor="arrow")

    def _click(self, coordinate: Coordinate) -> None:
        """Forward a click only for an enabled, unlocked cell."""
        if self._enabled and coordinate not in self._locked_cells:
            self._on_click(coordinate)

    def _enter(self, coordinate: Coordinate) -> None:
        """Forward a hover only for an enabled, unlocked cell."""
        if self._enabled and coordinate not in self._locked_cells:
            self._on_enter(coordinate)

    def _leave(self) -> None:
        """Forward a leave event only while the grid is enabled."""
        if self._enabled:
            self._on_leave()

    def set_enabled(self, enabled: bool) -> None:
        """Allow or ignore mouse interaction with unlocked cells."""
        self._enabled = enabled
        self._refresh_cursor()

    def _lock_cell(self, coordinate: Coordinate) -> None:
        """Mark one fired cell as locked against future clicks."""
        self._locked_cells.add(coordinate)
        self._refresh_cursor()

    def render(
        self,
        board: Board,
        show_ship: bool = True,
        lock_shots: bool = False,
    ) -> None:
        """Paint the grid and optionally lock every already-fired cell."""
        self._board = board
        self._show_ship = show_ship
        self._preview_cells = ()
        self._locked_cells.clear()
        if lock_shots:
            self._locked_cells.update(board.shots)
        self._paint_all()
        self._refresh_cursor()

    def _paint(
        self,
        coordinate: Coordinate,
        show_ship: Optional[bool] = None,
    ) -> None:
        """Paint one rounded cell and its hit mark when applicable."""
        item = self._cells.get(coordinate)
        if item is None:
            return
        if show_ship is None:
            show_ship = self._show_ship
        state = CellState.EMPTY
        if self._board is not None:
            state = self._board.cell_state(coordinate)
        self._clear_mark(coordinate)
        if state is CellState.SHIP:
            background = SHIP_COLOR if show_ship else WATER_COLOR
        elif state in (CellState.HIT, CellState.MISS):
            background = MISS_COLOR
        else:
            background = WATER_COLOR
        self.itemconfigure(item, fill=background, outline="")
        if state is CellState.HIT:
            self._draw_hit_mark(coordinate)

    def show_preview(self, preview: PlacementPreview) -> None:
        """Update only the cells changed by the pending placement preview."""
        new_cells = tuple(
            coordinate
            for coordinate in preview.cells
            if coordinate in self._cells
        )
        old_cells = self._preview_cells
        old_set = set(old_cells)
        new_set = set(new_cells)
        for coordinate in old_cells:
            if coordinate not in new_set:
                self._paint(coordinate)
        for coordinate in new_cells:
            if coordinate not in old_set:
                item = self._cells[coordinate]
                self._clear_mark(coordinate)
                self.itemconfigure(item, fill=PREVIEW_VALID, outline="")
        self._preview_cells = new_cells

    def clear_preview(self) -> None:
        """Restore preview cells to the underlying board colors."""
        for coordinate in self._preview_cells:
            self._paint(coordinate)
        self._preview_cells = ()


class BattleshipApp(tk.Tk):
    """Main Tkinter application for placement and turn-based firing."""

    def __init__(self) -> None:
        """Create the window, sessions and all screens."""
        super().__init__()
        self.title("Battleships — Phase 4")
        self.geometry("780x860")
        self.minsize(700, 780)
        self.configure(bg=WINDOW_BG)

        self._session = PlacementSession()
        self._player_var = tk.StringVar()
        self._cells_var = tk.StringVar()
        self._hover_coordinate: Optional[Coordinate] = None
        self._leave_job: Optional[str] = None
        self._board_views: Dict[str, BoardGrid] = {}
        self._hide_button: Optional[RoundedButton] = None
        self._orientation_button: Optional[RoundedButton] = None
        self._privacy_button: Optional[RoundedButton] = None
        self._complete_title_item: Optional[int] = None
        self._firing: Optional[FiringSession] = None
        self._fire_views: Dict[str, BoardGrid] = {}
        self._turn_item: Optional[int] = None
        self._fire_status_item: Optional[int] = None
        self._ready_button: Optional[RoundedButton] = None
        self._surrender_button: Optional[RoundedButton] = None
        self._current_screen: Optional[PaperCanvas] = None
        self._menu_title_item: Optional[int] = None
        self._menu_subtitle_item: Optional[int] = None
        self._menu_rule_item: Optional[int] = None
        self._menu_footer_item: Optional[int] = None
        self._options_title_item: Optional[int] = None
        self._options_rules_item: Optional[int] = None
        self._fullscreen_button: Optional[RoundedButton] = None
        self._fullscreen = False
        self._winner_dialog: Optional[tk.Toplevel] = None
        self._winner_restart_button: Optional[RoundedButton] = None
        self._winner_quit_button: Optional[RoundedButton] = None
        self._hide_button_visible = False
        self._complete_title_offset = 85
        self._board_top = 96
        self._fire_board_top = 96

        self._build_ui()
        self.bind("<r>", self._handle_rotate_key)
        self.bind("<R>", self._handle_rotate_key)
        self.bind("<Return>", self._handle_enter_key)
        self.bind("<KP_Enter>", self._handle_enter_key)
        self.bind("<F11>", self._handle_fullscreen_key)
        self.bind("<Escape>", self._handle_escape_key)
        self._show_menu()

    def _build_ui(self) -> None:
        """Build the noisy background, header and switchable screens."""
        self._background = NoiseCanvas(
            self,
            WINDOW_BG,
            BACKGROUND_NOISE,
        )
        self._background.pack(fill="both", expand=True)
        self._screen_container = self._background

        self._header = PaperCanvas(self._background)
        self._header.create_text(
            18,
            12,
            text="BATTLESHIPS",
            anchor="nw",
            fill=HEADER_FG,
            font=TITLE_FONT,
            tags="content",
        )
        self._header.create_text(
            18,
            52,
            text="Phase 4 — Sink the enemy ship to win",
            anchor="nw",
            fill=HEADER_FG,
            font=SUBTITLE_FONT,
            tags="content",
        )

        self._menu_screen = self._build_menu_screen()
        self._options_screen = self._build_options_screen()
        self._placement_screen = self._build_placement_screen()
        self._privacy_screen = self._build_privacy_screen()
        self._complete_screen = self._build_complete_screen()
        self._firing_screen = self._build_firing_screen()

        for screen in (self._menu_screen, self._options_screen):
            screen.place(
                x=OUTER_MARGIN,
                y=HEADER_TOP,
                relwidth=1.0,
                width=-(2 * OUTER_MARGIN),
                relheight=1.0,
                height=-(HEADER_TOP + BOTTOM_MARGIN),
            )

        screen_top = HEADER_TOP + HEADER_HEIGHT + SCREEN_GAP
        for screen in (
            self._placement_screen,
            self._privacy_screen,
            self._complete_screen,
            self._firing_screen,
        ):
            screen.place(
                x=OUTER_MARGIN,
                y=screen_top,
                relwidth=1.0,
                width=-(2 * OUTER_MARGIN),
                relheight=1.0,
                height=-(screen_top + BOTTOM_MARGIN),
            )

    def _place_header(self) -> None:
        """Place the game header above the play screens."""
        self._header.place(
            x=OUTER_MARGIN,
            y=HEADER_TOP,
            relwidth=1.0,
            width=-(2 * OUTER_MARGIN),
            height=HEADER_HEIGHT,
        )
        tk.Misc.tkraise(self._header)

    def _build_menu_screen(self) -> PaperCanvas:
        """Build the start menu with START, OPTIONS and EXIT actions."""
        screen = PaperCanvas(self._background)
        self._menu_title_item = screen.create_text(
            0,
            0,
            text="BATTLESHIPS",
            anchor="center",
            fill=HEADER_FG,
            font=MENU_TITLE_FONT,
            tags="content",
        )
        self._menu_subtitle_item = screen.create_text(
            0,
            0,
            text="Two players. One screen. No mercy.",
            anchor="center",
            fill=MUTED_FG,
            font=MENU_SUBTITLE_FONT,
            tags="content",
        )
        self._menu_rule_item = screen.create_line(
            0,
            0,
            0,
            0,
            fill=MUTED_FG,
            width=1,
            tags="content",
        )
        self._menu_footer_item = screen.create_text(
            0,
            0,
            text="Hide your ship. Hunt the enemy.",
            anchor="center",
            fill=MUTED_FG,
            font=SMALL_FONT,
            tags="content",
        )
        start = self._make_button(
            screen,
            "START",
            self._start_game,
        )
        start.configure(font=MENU_BUTTON_FONT, padx=42, pady=10)
        options = self._make_button(
            screen,
            "OPTIONS",
            self._show_options,
            secondary=True,
        )
        options.configure(font=MENU_BUTTON_FONT, padx=42, pady=10)
        exit_button = self._make_button(
            screen,
            "EXIT",
            self._exit_app,
            secondary=True,
        )
        exit_button.configure(font=MENU_BUTTON_FONT, padx=42, pady=10)
        start_height = start.winfo_reqheight()
        spacing = 12
        start.place(relx=0.5, rely=0.5, anchor="center", y=8)
        options.place(
            relx=0.5,
            rely=0.5,
            anchor="center",
            y=8 + start_height + spacing,
        )
        exit_button.place(
            relx=0.5,
            rely=0.5,
            anchor="center",
            y=8 + 2 * (start_height + spacing),
        )
        screen.bind("<Configure>", self._on_menu_configure, add="+")
        return screen

    def _on_menu_configure(self, event: tk.Event) -> None:
        """Center the menu title, tagline, rule and footer."""
        width = max(event.width, 1)
        height = max(event.height, 1)
        title_y = height * MENU_TITLE_OFFSET
        center_x = width / 2.0
        if self._menu_title_item is not None:
            self._menu_screen.coords(
                self._menu_title_item,
                center_x,
                title_y,
            )
        if self._menu_subtitle_item is not None:
            self._menu_screen.coords(
                self._menu_subtitle_item,
                center_x,
                title_y + 48,
            )
        if self._menu_rule_item is not None:
            self._menu_screen.coords(
                self._menu_rule_item,
                center_x - 110,
                title_y + 78,
                center_x + 110,
                title_y + 78,
            )
        if self._menu_footer_item is not None:
            self._menu_screen.coords(
                self._menu_footer_item,
                center_x,
                height - 28,
            )
        self._menu_screen.tag_raise("content")

    def _build_options_screen(self) -> PaperCanvas:
        """Build a small options screen with a display toggle and rules."""
        screen = PaperCanvas(self._background)
        self._options_title_item = screen.create_text(
            0,
            56,
            text="OPTIONS",
            anchor="center",
            fill=HEADER_FG,
            font=TITLE_FONT,
            tags="content",
        )
        self._fullscreen_button = self._make_button(
            screen,
            "Fullscreen: Off",
            self._toggle_fullscreen,
        )
        self._fullscreen_button.place(
            relx=0.5,
            rely=0.44,
            anchor="center",
        )
        self._options_rules_item = screen.create_text(
            0,
            0,
            text=(
                "Each player hides one ship on a 10 × 10 board.\n"
                "Players alternate shots. Sink the enemy ship to win."
            ),
            anchor="center",
            justify="center",
            width=520,
            fill=TEXT_FG,
            font=BODY_FONT,
            tags="content",
        )
        back = self._make_button(
            screen,
            "Back",
            self._show_menu,
            secondary=True,
        )
        back.place(relx=0.5, rely=0.82, anchor="center")
        screen.bind("<Configure>", self._on_options_configure, add="+")
        return screen

    def _on_options_configure(self, event: tk.Event) -> None:
        """Center the options title and rules text."""
        width = max(event.width, 1)
        height = max(event.height, 1)
        if self._options_title_item is not None:
            self._options_screen.coords(
                self._options_title_item,
                width / 2.0,
                56,
            )
        if self._options_rules_item is not None:
            self._options_screen.coords(
                self._options_rules_item,
                width / 2.0,
                height * 0.62,
            )
        self._options_screen.tag_raise("content")

    def _build_placement_screen(self) -> PaperCanvas:
        """Build the screen used for the active player's placement."""
        screen = PaperCanvas(self._background)
        player_item = screen.create_text(
            18,
            16,
            text="",
            anchor="nw",
            fill=TEXT_FG,
            font=PLAYER_FONT,
            tags="content",
        )
        cells_item = screen.create_text(
            18,
            52,
            text="",
            anchor="nw",
            fill=TEXT_FG,
            font=CELL_FONT,
            tags="content",
        )

        def sync_text(*_args) -> None:
            """Mirror StringVar updates onto the canvas text items."""
            screen.itemconfigure(
                player_item,
                text=self._player_var.get(),
            )
            screen.itemconfigure(
                cells_item,
                text=self._cells_var.get(),
            )

        self._player_var.trace_add("write", sync_text)
        self._cells_var.trace_add("write", sync_text)

        self._orientation_button = self._make_button(
            screen,
            "Rotate [R]",
            self._toggle_orientation,
            secondary=True,
        )
        self._hide_button = self._make_button(
            screen,
            "Hide screen / Next player",
            self._hide_board,
        )
        self._place_hide_button()

        self._board_host = NoiseCanvas(screen, CARD_BG, NOISE_COLOR)
        screen.bind(
            "<Configure>",
            self._on_placement_screen_configure,
            add="+",
        )
        self._board_host.bind(
            "<Configure>",
            self._on_board_host_configure,
            add="+",
        )
        for player in self._session.players:
            view = BoardGrid(
                self._board_host,
                self._session.board_size,
                self._on_cell_click,
                self._on_cell_enter,
                self._on_cell_leave,
            )
            self._board_views[player] = view
        return screen

    def _on_placement_screen_configure(self, event: tk.Event) -> None:
        """Resize the board host and keep controls positioned."""
        width = max(event.width, 1)
        height = max(event.height, 1)
        self._board_host.place(
            x=18,
            y=self._board_top,
            width=max(width - 36, 1),
            height=max(height - self._board_top - 16, 1),
        )
        self._place_hide_button()

    def _place_hide_button(self) -> None:
        """Position placement actions in the top row, like the firing UI."""
        if self._orientation_button is None:
            return
        if self._hide_button is not None and self._hide_button_visible:
            self._hide_button.place(
                relx=1.0,
                x=-18,
                y=14,
                anchor="ne",
            )
            hide_width = self._hide_button.winfo_reqwidth()
            self._orientation_button.place(
                relx=1.0,
                x=-18 - hide_width - 10,
                y=14,
                anchor="ne",
            )
        else:
            if self._hide_button is not None:
                self._hide_button.place_forget()
            self._orientation_button.place(
                relx=1.0,
                x=-18,
                y=14,
                anchor="ne",
            )

    def _build_privacy_screen(self) -> PaperCanvas:
        """Build the handoff screen with only the ready button."""
        screen = PaperCanvas(self._background)
        self._privacy_button = self._make_button(
            screen,
            "",
            self._begin_next_player,
        )
        self._privacy_button.configure(
            font=PLAYER_FONT,
            padx=24,
            pady=12,
        )
        self._privacy_button.place(relx=0.5, rely=0.5, anchor="center")
        return screen

    def _build_complete_screen(self) -> PaperCanvas:
        """Build the final screen shown after both ships are placed."""
        screen = PaperCanvas(self._background)
        self._complete_title_item = screen.create_text(
            0,
            0,
            text="Strategising Complete!",
            anchor="center",
            fill=HEADER_FG,
            font=TITLE_FONT,
            tags="content",
        )
        start = self._make_button(
            screen,
            "Start firing",
            self._start_firing,
        )
        start_height = start.winfo_reqheight()
        start.place(
            relx=0.5,
            rely=0.5,
            anchor="center",
            y=-24,
        )
        restart = self._make_button(
            screen,
            "Restart placement",
            self._restart,
            secondary=True,
        )
        restart_height = restart.winfo_reqheight()
        restart.place(
            relx=0.5,
            rely=0.5,
            anchor="center",
            y=-24 + start_height + 10,
        )
        close = self._make_button(
            screen,
            "Close application",
            self._exit_app,
        )
        close.place(
            relx=0.5,
            rely=0.5,
            anchor="center",
            y=-24 + start_height + 10 + restart_height + 10,
        )
        screen.bind(
            "<Configure>",
            self._on_complete_screen_configure,
            add="+",
        )
        return screen

    def _on_complete_screen_configure(self, event: tk.Event) -> None:
        """Center the completion title and redraw the paper noise."""
        if self._complete_title_item is not None:
            self._complete_screen.coords(
                self._complete_title_item,
                max(event.width, 1) / 2.0,
                max(event.height, 1) / 2.0 - self._complete_title_offset,
            )
        self._complete_screen.tag_raise("content")

    def _build_firing_screen(self) -> PaperCanvas:
        """Build the firing screen with turn status and opponent board."""
        screen = PaperCanvas(self._background)
        self._turn_item = screen.create_text(
            18,
            16,
            text="",
            anchor="nw",
            fill=TEXT_FG,
            font=PLAYER_FONT,
            tags="content",
        )
        self._fire_status_item = screen.create_text(
            18,
            52,
            text="",
            anchor="nw",
            fill=TEXT_FG,
            font=STATUS_FONT,
            tags="content",
        )
        self._ready_button = self._make_button(
            screen,
            "",
            self._begin_next_firing_turn,
        )
        self._surrender_button = self._make_button(
            screen,
            "Surrender",
            self._surrender_match,
            secondary=True,
        )
        self._fire_board_host = NoiseCanvas(
            screen,
            CARD_BG,
            NOISE_COLOR,
        )
        self._fire_board_host.bind(
            "<Configure>",
            self._on_fire_board_host_configure,
            add="+",
        )
        screen.bind(
            "<Configure>",
            self._on_firing_screen_configure,
            add="+",
        )
        for player in self._session.players:
            view = BoardGrid(
                self._fire_board_host,
                self._session.board_size,
                self._on_fire_cell,
                self._ignore_cell_hover,
                self._ignore_cell_leave,
            )
            self._fire_views[player] = view
        return screen

    def _on_firing_screen_configure(self, event: tk.Event) -> None:
        """Resize the firing board host and reposition action buttons."""
        width = max(event.width, 1)
        height = max(event.height, 1)
        self._fire_board_host.place(
            x=18,
            y=self._fire_board_top,
            width=max(width - 36, 1),
            height=max(height - self._fire_board_top - 16, 1),
        )
        self._place_firing_actions()

    def _on_fire_board_host_configure(self, _event: tk.Event) -> None:
        """Resize the square firing board when its host changes."""
        if self._firing is not None:
            self._layout_active_fire_board()

    def _place_firing_actions(self) -> None:
        """Show the active firing action button above the firing board."""
        if self._ready_button is not None:
            self._ready_button.place_forget()
        if self._surrender_button is not None:
            self._surrender_button.place_forget()
        if self._firing is None:
            return
        if (
            self._firing.phase is FiringPhase.FIRING
            and self._surrender_button is not None
        ):
            self._surrender_button.place(
                relx=1.0,
                x=-18,
                y=14,
                anchor="ne",
            )
        elif (
            self._firing.phase is FiringPhase.HANDOFF
            and self._ready_button is not None
        ):
            self._ready_button.configure(
                text=f"{self._firing.active_player} - READY"
            )
            self._ready_button.place(
                relx=1.0,
                x=-18,
                y=14,
                anchor="ne",
            )

    def _start_firing(self) -> None:
        """Create the firing session after both ships were placed."""
        if not self._session.is_complete or not self._session.game.is_ready:
            return
        self._firing = FiringSession(self._session.game)
        self._cancel_leave_job()
        for view in self._fire_views.values():
            view.place_forget()
        self._render_firing_board()
        self._update_firing_header()
        self._show_screen(self._firing_screen)
        self._layout_active_fire_board()

    def _displayed_fire_owner(self) -> str:
        """Return whose board stays visible in the current firing phase."""
        if self._firing is None:
            raise RuntimeError("The firing session has not started.")
        if (
            self._firing.phase is FiringPhase.HANDOFF
            and self._firing.last_shot is not None
        ):
            return self._firing.last_shot.board_owner
        return self._firing.opponent

    def _active_fire_view(self) -> BoardGrid:
        """Return the board view currently shown on the firing screen."""
        return self._fire_views[self._displayed_fire_owner()]

    def _render_firing_board(self) -> None:
        """Paint the target board hidden ships and lock fired shots."""
        if self._firing is None:
            return
        owner = self._displayed_fire_owner()
        view = self._fire_views[owner]
        board = self._firing.game.board(owner)
        view.render(board, show_ship=False, lock_shots=True)
        view.set_enabled(self._firing.phase is FiringPhase.FIRING)
        for other in self._fire_views.values():
            if other is not view:
                other.place_forget()
        self._layout_active_fire_board()

    def _layout_active_fire_board(self) -> None:
        """Center the active firing board in its host and keep it square."""
        if self._firing is None:
            return
        width = self._fire_board_host.winfo_width()
        height = self._fire_board_host.winfo_height()
        side = min(width, height)
        if side <= 1:
            side = 420
        active_view = self._active_fire_view()
        active_view.set_noise_offset(
            max((width - side) // 2, 0),
            max((height - side) // 2, 0),
        )
        for view in self._fire_views.values():
            if view is not active_view:
                view.place_forget()
        active_view.place(
            relx=0.5,
            rely=0.5,
            anchor="center",
            width=side,
            height=side,
        )

    def _update_firing_header(self) -> None:
        """Update the turn indicator, feedback label and action buttons."""
        if (
            self._firing is None
            or self._turn_item is None
            or self._fire_status_item is None
        ):
            return
        firing = self._firing
        last = firing.last_shot
        if firing.phase is FiringPhase.FIRING:
            turn_text = f"{firing.active_player}'s turn"
            status_text = (
                f"Click a cell on {firing.opponent}'s board to fire."
            )
        elif firing.phase is FiringPhase.HANDOFF and last is not None:
            turn_text = f"{firing.active_player}'s turn"
            label = last.target.to_algebraic(firing.board_size)
            if last.result is ShotResult.MISS:
                result_word = "MISS"
            else:
                result_word = "HIT"
            status_text = (
                f"{last.shooter}: {result_word} at {label}! "
                "Press READY to continue."
            )
        elif firing.phase is FiringPhase.GAME_OVER:
            winner = firing.winner or (
                last.shooter if last is not None else firing.active_player
            )
            loser = firing.game.opponent_of(winner)
            turn_text = f"{winner} wins!"
            if firing.surrendered_by is not None:
                status_text = f"{firing.surrendered_by} surrendered!"
            elif last is not None:
                label = last.target.to_algebraic(firing.board_size)
                status_text = (
                    f"{last.shooter} sank {loser}'s ship at {label}!"
                )
            else:
                status_text = ""
        else:
            turn_text = ""
            status_text = ""
        self._firing_screen.itemconfigure(
            self._turn_item,
            text=turn_text,
        )
        self._firing_screen.itemconfigure(
            self._fire_status_item,
            text=status_text,
        )
        self._firing_screen.tag_raise("content")
        self._place_firing_actions()

    def _on_fire_cell(self, coordinate: Coordinate) -> None:
        """Fire at the clicked cell and show immediate HIT/MISS feedback."""
        if self._firing is None or not self._firing.is_firing:
            return
        try:
            self._firing.fire(coordinate)
        except DuplicateShotError:
            self.bell()
            self._update_firing_header()
            return
        except BattleshipError:
            self.bell()
            return
        self._render_firing_board()
        self._update_firing_header()
        if self._firing.phase is FiringPhase.GAME_OVER:
            self._show_winner_dialog()

    def _begin_next_firing_turn(self) -> None:
        """Reveal the next player's target board after a handoff."""
        if self._firing is None:
            return
        try:
            self._firing.begin_turn()
        except BattleshipError:
            self.bell()
            return
        self._render_firing_board()
        self._update_firing_header()

    def _surrender_match(self) -> None:
        """End the match early when the active player surrenders."""
        if self._firing is None or not self._firing.is_firing:
            return
        try:
            self._firing.surrender()
        except BattleshipError:
            self.bell()
            return
        self._render_firing_board()
        self._update_firing_header()
        self._show_winner_dialog()

    def _ignore_cell_hover(self, _coordinate: Coordinate) -> None:
        """Ignore hover events on the firing board."""

    def _ignore_cell_leave(self) -> None:
        """Ignore leave events on the firing board."""

    def _make_button(
        self,
        master: tk.Misc,
        text: str,
        command: Callable[[], None],
        *,
        secondary: bool = False,
    ) -> RoundedButton:
        """Create a consistently styled rounded action button."""
        background = SECONDARY_BG if secondary else ACCENT_BG
        active_background = (
            SECONDARY_ACTIVE_BG if secondary else ACCENT_ACTIVE_BG
        )
        foreground = SECONDARY_FG if secondary else BUTTON_FG
        surface = master if isinstance(master, PaperCanvas) else None
        return RoundedButton(
            master,
            text=text,
            command=command,
            bg=background,
            fg=foreground,
            activebackground=active_background,
            activeforeground=foreground,
            font=BUTTON_FONT,
            padx=12,
            pady=6,
            surface=surface,
        )

    def _show_screen(self, screen: PaperCanvas) -> None:
        """Raise the requested screen above the other stacked screens."""
        self._current_screen = screen
        tk.Misc.tkraise(screen)
        self.focus_set()
        self.update_idletasks()

    def _show_menu(self) -> None:
        """Hide the game header and raise the start menu."""
        self._close_winner_dialog()
        self._header.place_forget()
        self._show_screen(self._menu_screen)

    def _show_options(self) -> None:
        """Raise the options screen and refresh its toggle label."""
        self._update_fullscreen_button()
        self._show_screen(self._options_screen)

    def _start_game(self) -> None:
        """Start a fresh match from the menu."""
        self._place_header()
        self._restart()

    def _toggle_fullscreen(self) -> None:
        """Switch the window between windowed and fullscreen mode."""
        self._fullscreen = not self._fullscreen
        self.attributes("-fullscreen", self._fullscreen)
        self._update_fullscreen_button()

    def _update_fullscreen_button(self) -> None:
        """Keep the fullscreen toggle label in sync with the window state."""
        if self._fullscreen_button is None:
            return
        state = "On" if self._fullscreen else "Off"
        self._fullscreen_button.configure(text=f"Fullscreen: {state}")

    def _handle_fullscreen_key(self, _event: tk.Event) -> None:
        """Toggle fullscreen mode with F11."""
        self._toggle_fullscreen()

    def _handle_escape_key(self, _event: tk.Event) -> None:
        """Leave fullscreen mode when Escape is pressed."""
        if self._fullscreen:
            self._toggle_fullscreen()

    def _show_winner_dialog(self) -> None:
        """Open a modal dialog announcing the winner."""
        if (
            self._firing is None
            or self._firing.winner is None
            or self._winner_dialog is not None
        ):
            return
        winner = self._firing.winner
        loser = self._firing.game.opponent_of(winner)
        dialog = tk.Toplevel(self)
        dialog.withdraw()
        dialog.title("Match over")
        dialog.configure(bg=WINDOW_BG)
        dialog.transient(self)
        dialog.overrideredirect(True)
        dialog.resizable(False, False)

        paper = PaperCanvas(dialog)
        paper.pack(fill="both", expand=True)
        paper.create_text(
            DIALOG_WIDTH / 2.0,
            62,
            text=f"{winner} wins!",
            anchor="center",
            fill=HEADER_FG,
            font=DIALOG_TITLE_FONT,
            tags="content",
        )
        if self._firing.surrendered_by is not None:
            message = (
                f"{self._firing.surrendered_by} surrendered after "
                f"{self._firing.shots_fired} shots."
            )
        else:
            message = (
                f"{winner} sank {loser}'s ship after "
                f"{self._firing.shots_fired} shots."
            )
        paper.create_text(
            DIALOG_WIDTH / 2.0,
            118,
            text=message,
            anchor="center",
            justify="center",
            width=DIALOG_WIDTH - 60,
            fill=TEXT_FG,
            font=STATUS_FONT,
            tags="content",
        )
        paper.create_text(
            DIALOG_WIDTH / 2.0,
            152,
            text="The sea is yours — for now.",
            anchor="center",
            fill=MUTED_FG,
            font=SMALL_FONT,
            tags="content",
        )
        restart = self._make_button(
            paper,
            "Restart match",
            self._restart,
        )
        restart.place(
            relx=0.5,
            rely=1.0,
            y=-64,
            anchor="center",
        )
        quit_button = self._make_button(
            paper,
            "Quit",
            self._exit_app,
            secondary=True,
        )
        quit_button.place(
            relx=0.5,
            rely=1.0,
            y=-20,
            anchor="center",
        )
        self._winner_restart_button = restart
        self._winner_quit_button = quit_button
        paper.tag_raise("content")
        dialog.update_idletasks()
        root_x = self.winfo_rootx()
        root_y = self.winfo_rooty()
        offset_x = root_x + (self.winfo_width() - DIALOG_WIDTH) // 2
        offset_y = root_y + (self.winfo_height() - DIALOG_HEIGHT) // 2
        dialog.geometry(
            f"{DIALOG_WIDTH}x{DIALOG_HEIGHT}+{offset_x}+{offset_y}"
        )
        self._winner_dialog = dialog
        dialog.deiconify()
        dialog.lift()
        try:
            dialog.focus_force()
            dialog.grab_set()
        except tk.TclError:
            pass
        dialog.protocol("WM_DELETE_WINDOW", self._exit_app)
        paper.tag_raise("content")

    def _close_winner_dialog(self) -> None:
        """Release and destroy the winner dialog when it is open."""
        dialog = self._winner_dialog
        if dialog is None:
            return
        self._winner_dialog = None
        self._winner_restart_button = None
        self._winner_quit_button = None
        try:
            dialog.grab_release()
        except tk.TclError:
            pass
        try:
            dialog.destroy()
        except tk.TclError:
            pass
        try:
            self.focus_set()
        except tk.TclError:
            pass

    def _layout_active_board(self) -> None:
        """Center the active board in its host and keep it square."""
        width = self._board_host.winfo_width()
        height = self._board_host.winfo_height()
        side = min(width, height)
        if side <= 1:
            side = 420
        active_view = self._active_view()
        active_view.set_noise_offset(
            max((width - side) // 2, 0),
            max((height - side) // 2, 0),
        )
        for view in self._board_views.values():
            if view is not active_view:
                view.place_forget()
        active_view.place(
            relx=0.5,
            rely=0.5,
            anchor="center",
            width=side,
            height=side,
        )

    def _on_board_host_configure(self, _event: tk.Event) -> None:
        """Resize the square board whenever its host area changes."""
        self._layout_active_board()

    def _active_view(self) -> BoardGrid:
        """Return the board view for the active player."""
        return self._board_views[self._session.active_player]

    def _clamp_start(self, coordinate: Coordinate) -> Coordinate:
        """Clamp a cell so the whole ship stays inside the board.

        Moving the pointer past the right or bottom edge keeps the pending
        ship anchored at the last valid start cell instead of showing an
        invalid red preview.
        """
        max_start = (
            self._session.board_size - self._session.ship_length
        )
        if self._session.orientation is Orientation.HORIZONTAL:
            return Coordinate(
                coordinate.row,
                min(coordinate.column, max_start),
            )
        return Coordinate(
            min(coordinate.row, max_start),
            coordinate.column,
        )

    def _format_cells(self, cells: Tuple[Coordinate, ...]) -> str:
        """Format ship cells as space-separated algebraic coordinates."""
        return " ".join(
            cell.to_algebraic(self._session.board_size) for cell in cells
        )

    def _cancel_leave_job(self) -> None:
        """Cancel a pending delayed hover-clear callback."""
        if self._leave_job is not None:
            self.after_cancel(self._leave_job)
            self._leave_job = None

    def _finish_hover_leave(self) -> None:
        """Clear the preview after the pointer has really left the board."""
        self._leave_job = None
        if (
            self._session.phase is PlacementPhase.PLACING
            and self._hover_coordinate is None
        ):
            self._clear_hover_preview()

    def _clear_hover_preview(self) -> None:
        """Remove the unplaced ship preview and its cell list."""
        self._hover_coordinate = None
        self._active_view().clear_preview()
        self._cells_var.set("")

    def _show_hover_preview(self, coordinate: Coordinate) -> None:
        """Show the clamped ship preview for a hovered cell."""
        if self._session.phase is not PlacementPhase.PLACING:
            return
        self._hover_coordinate = coordinate
        clamped = self._clamp_start(coordinate)
        try:
            preview = self._session.preview(clamped)
        except BattleshipError:
            self._clear_hover_preview()
            return
        if not preview.is_valid:
            self._active_view().clear_preview()
            self._cells_var.set("")
            return
        self._active_view().show_preview(preview)
        self._cells_var.set(self._format_cells(preview.cells))

    def _show_placement_screen(self) -> None:
        """Show the active player's board and reset the placement controls."""
        self._cancel_leave_job()
        self._hide_button_visible = False
        self._place_hide_button()
        if self._orientation_button is not None:
            self._orientation_button.configure(state=tk.NORMAL)
            self._update_orientation_button()
        for view in self._board_views.values():
            view.place_forget()
        self._hover_coordinate = None

        player = self._session.active_player
        self._player_var.set(f"{player}: Place your ship")
        self._cells_var.set("")
        active_view = self._board_views[player]
        active_view.render(self._session.board, show_ship=True)
        active_view.set_enabled(True)
        self._layout_active_board()
        self._show_screen(self._placement_screen)

    def _on_cell_enter(self, coordinate: Coordinate) -> None:
        """Show the placement preview under the pointer."""
        self._cancel_leave_job()
        self._show_hover_preview(coordinate)

    def _on_cell_leave(self) -> None:
        """Delay clearing so moving between cells does not flicker."""
        if self._session.phase is not PlacementPhase.PLACING:
            return
        self._hover_coordinate = None
        self._cancel_leave_job()
        self._leave_job = self.after(
            HOVER_LEAVE_DELAY_MS,
            self._finish_hover_leave,
        )

    def _on_cell_click(self, coordinate: Coordinate) -> None:
        """Place the active player's ship at the clamped clicked cell."""
        if self._session.phase is not PlacementPhase.PLACING:
            return
        self._cancel_leave_job()
        clamped = self._clamp_start(coordinate)
        try:
            ship = self._session.place(clamped)
        except BattleshipError:
            self.bell()
            return

        self._hover_coordinate = None
        active_view = self._active_view()
        active_view.clear_preview()
        active_view.render(self._session.board, show_ship=True)
        active_view.set_enabled(False)
        self._cells_var.set(self._format_cells(ship.cells))
        if self._orientation_button is not None:
            self._orientation_button.configure(state=tk.DISABLED)
        if self._hide_button is not None:
            if self._session.active_player == self._session.players[0]:
                text = "Hide screen / Next player"
            else:
                text = "Next Step"
            self._hide_button.configure(text=text)
            self._hide_button_visible = True
            self._place_hide_button()

    def _update_orientation_button(self) -> None:
        """Show the current ship orientation on the Rotate button."""
        if self._orientation_button is None:
            return
        suffix = (
            "H"
            if self._session.orientation is Orientation.HORIZONTAL
            else "V"
        )
        self._orientation_button.configure(text=f"Rotate [R] ({suffix})")

    def _toggle_orientation(self) -> None:
        """Rotate the pending ship and refresh an active preview."""
        try:
            self._session.toggle_orientation()
        except BattleshipError:
            return
        self._update_orientation_button()
        self._cancel_leave_job()
        if self._hover_coordinate is not None:
            self._show_hover_preview(self._hover_coordinate)
        else:
            self._active_view().clear_preview()
            self._cells_var.set("")

    def _handle_rotate_key(self, _event: tk.Event) -> None:
        """Rotate the ship when R is pressed on the placement screen."""
        if self._current_screen is not self._placement_screen:
            return
        self._toggle_orientation()

    def _handle_enter_key(self, _event: tk.Event) -> None:
        """Advance handoff and transition screens when Enter is pressed."""
        if self._winner_dialog is not None:
            return
        if (
            self._current_screen is self._placement_screen
            and self._session.phase is PlacementPhase.PLACED
        ):
            self._hide_board()
        elif (
            self._current_screen is self._privacy_screen
            and self._session.phase is PlacementPhase.HANDOFF
        ):
            self._begin_next_player()
        elif (
            self._current_screen is self._complete_screen
            and self._session.phase is PlacementPhase.COMPLETE
        ):
            self._start_firing()
        elif (
            self._current_screen is self._firing_screen
            and self._firing is not None
            and self._firing.phase is FiringPhase.HANDOFF
        ):
            self._begin_next_firing_turn()

    def _hide_board(self) -> None:
        """Hide the board and advance to the privacy or completion screen."""
        self._cancel_leave_job()
        try:
            self._session.hide_screen()
        except BattleshipError:
            self.bell()
            return
        if self._session.phase is PlacementPhase.HANDOFF:
            self._show_privacy_screen()
        else:
            self._show_complete_screen()

    def _show_privacy_screen(self) -> None:
        """Display only the ready button for the next player."""
        if self._privacy_button is not None:
            self._privacy_button.configure(
                text=f"{self._session.next_player} - READY"
            )
        self._show_screen(self._privacy_screen)

    def _begin_next_player(self) -> None:
        """Reveal the second player's board after the handoff."""
        try:
            self._session.begin_next_player()
        except BattleshipError:
            self.bell()
            return
        self._show_placement_screen()

    def _show_complete_screen(self) -> None:
        """Display the completion screen with both boards still hidden."""
        self._show_screen(self._complete_screen)
        width = max(self._complete_screen.winfo_width(), 1)
        height = max(self._complete_screen.winfo_height(), 1)
        if self._complete_title_item is not None:
            self._complete_screen.coords(
                self._complete_title_item,
                width / 2.0,
                height / 2.0 - self._complete_title_offset,
            )
        self._complete_screen.tag_raise("content")

    def _restart(self) -> None:
        """Reset both sessions and clear all board views."""
        self._close_winner_dialog()
        self._cancel_leave_job()
        self._session.reset()
        self._firing = None
        for player, view in self._board_views.items():
            view.render(self._session.game.board(player), show_ship=True)
            view.set_enabled(True)
        for player, view in self._fire_views.items():
            view.render(self._session.game.board(player), show_ship=False)
            view.set_enabled(False)
            view.place_forget()
        self._place_firing_actions()
        self._show_placement_screen()

    def _exit_app(self) -> None:
        """Close the Tkinter application."""
        self._close_winner_dialog()
        self._cancel_leave_job()
        self.destroy()


def run() -> None:
    """Create and run the Battleships application."""
    app = BattleshipApp()
    app.mainloop()


if __name__ == "__main__":
    run()
