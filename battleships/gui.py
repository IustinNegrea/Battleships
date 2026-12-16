"""Tkinter interface for Phase 2: concealed ship placement.

The window creates two 10x10 board grids but shows only the active player's
grid. After the first placement, a privacy screen hides the board and asks
for the next player. The second placement ends the phase with both boards
still hidden.
"""

from __future__ import annotations

import math
import random
import tkinter as tk
import tkinter.font as tkfont
from typing import Callable, Dict, Optional, Tuple

from .board import Board
from .errors import BattleshipError
from .models import (
    CellState,
    Coordinate,
    Orientation,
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
WATER_ACTIVE = "#845925"
SHIP_COLOR = "#301909"
SHIP_TEXT = "#f2e6cf"
MISS_COLOR = "#9a7a4f"
HIT_COLOR = "#7a1f12"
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
BUTTON_FONT = ("Segoe UI", 10, "bold")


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

    Args:
        master: Parent Tk widget.
        size: Width and height of the square grid.
        on_click: Callback receiving the clicked coordinate.
        on_enter: Callback receiving the hovered coordinate.
        on_leave: Callback invoked when the pointer leaves a cell.
    """

    def __init__(
        self,
        master: tk.Misc,
        size: int,
        on_click: Callable[[Coordinate], None],
        on_enter: Callable[[Coordinate], None],
        on_leave: Callable[[], None],
    ) -> None:
        """Create the noise background, buttons and coordinate labels."""
        super().__init__(master, CARD_BG, NOISE_COLOR)
        self._size = size
        self._on_click = on_click
        self._on_enter = on_enter
        self._on_leave = on_leave
        self._buttons: Dict[Coordinate, tk.Button] = {}
        self._window_ids: Dict[Coordinate, int] = {}
        self._board: Optional[Board] = None
        self._preview_cells: Tuple[Coordinate, ...] = ()
        self._enabled = False
        self._build_buttons()

    def _build_buttons(self) -> None:
        """Create the cell buttons as canvas window items."""
        for row in range(self._size):
            for column in range(self._size):
                coordinate = Coordinate(row, column)
                button = tk.Button(
                    self,
                    text="",
                    width=1,
                    height=1,
                    font=CELL_FONT,
                    bg=WATER_COLOR,
                    fg=SHIP_TEXT,
                    activebackground=WATER_ACTIVE,
                    activeforeground=SHIP_TEXT,
                    relief="flat",
                    bd=0,
                    padx=0,
                    pady=0,
                    highlightthickness=1,
                    highlightbackground=GRID_LINE,
                    highlightcolor=GRID_LINE,
                    cursor="hand2",
                    command=lambda cell=coordinate: self._click(cell),
                )
                button.bind(
                    "<Enter>",
                    lambda _event, cell=coordinate: self._enter(cell),
                )
                button.bind("<Leave>", lambda _event: self._leave())
                window_id = self.create_window(
                    0,
                    0,
                    window=button,
                    anchor="nw",
                    width=1,
                    height=1,
                )
                self._buttons[coordinate] = button
                self._window_ids[coordinate] = window_id

    def _redraw(self, event: tk.Event) -> None:
        """Draw paper noise, then place labels and cell buttons."""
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

    def _layout_board(self, width: int, height: int) -> None:
        """Position labels and square buttons inside the square grid."""
        self.delete("labels")
        side = min(width, height)
        gutter = (
            min(LABEL_GUTTER, max(side // 4, 1))
            if side < 120
            else LABEL_GUTTER
        )
        cell = (side - gutter) / self._size
        origin_x = (width - side) / 2.0
        origin_y = (height - side) / 2.0
        for column in range(self._size):
            center_x = (
                origin_x + gutter + (column + 0.5) * cell
            )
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
            for column in range(self._size):
                coordinate = Coordinate(row, column)
                window_id = self._window_ids[coordinate]
                left = round(
                    origin_x + gutter + column * cell
                ) + 1
                right = round(
                    origin_x + gutter + (column + 1) * cell
                ) - 1
                top = round(
                    origin_y + gutter + row * cell
                ) + 1
                bottom = round(
                    origin_y + gutter + (row + 1) * cell
                ) - 1
                self.coords(window_id, left, top)
                self.itemconfigure(
                    window_id,
                    width=max(right - left, 1),
                    height=max(bottom - top, 1),
                )
        self.tag_raise("labels")

    def _click(self, coordinate: Coordinate) -> None:
        """Forward a click only while the grid is enabled."""
        if self._enabled:
            self._on_click(coordinate)

    def _enter(self, coordinate: Coordinate) -> None:
        """Forward a hover only while the grid is enabled."""
        if self._enabled:
            self._on_enter(coordinate)

    def _leave(self) -> None:
        """Forward a leave event only while the grid is enabled."""
        if self._enabled:
            self._on_leave()

    def set_enabled(self, enabled: bool) -> None:
        """Allow or ignore mouse interaction with the cells."""
        self._enabled = enabled
        cursor = "hand2" if enabled else "arrow"
        for button in self._buttons.values():
            button.configure(cursor=cursor)

    def render(self, board: Board, show_ship: bool = True) -> None:
        """Paint the grid from the current board state."""
        self._board = board
        self._preview_cells = ()
        for coordinate in self._buttons:
            self._paint(coordinate, show_ship=show_ship)

    def _paint(self, coordinate: Coordinate, show_ship: bool = True) -> None:
        """Paint one cell using the current board state."""
        button = self._buttons.get(coordinate)
        if button is None:
            return
        state = CellState.EMPTY
        if self._board is not None:
            state = self._board.cell_state(coordinate)

        if state is CellState.SHIP:
            background = SHIP_COLOR if show_ship else WATER_COLOR
            foreground = SHIP_TEXT if show_ship else TEXT_FG
            text = ""
        elif state is CellState.HIT:
            background = HIT_COLOR
            foreground = SHIP_TEXT
            text = "X"
        elif state is CellState.MISS:
            background = MISS_COLOR
            foreground = TEXT_FG
            text = "O"
        else:
            background = WATER_COLOR
            foreground = TEXT_FG
            text = ""

        button.configure(
            bg=background,
            fg=foreground,
            activebackground=background,
            activeforeground=foreground,
            text=text,
        )

    def show_preview(self, preview: PlacementPreview) -> None:
        """Update only the cells changed by the pending placement preview."""
        new_cells = tuple(
            coordinate
            for coordinate in preview.cells
            if coordinate in self._buttons
        )
        old_cells = self._preview_cells
        old_set = set(old_cells)
        new_set = set(new_cells)
        for coordinate in old_cells:
            if coordinate not in new_set:
                self._paint(coordinate)
        for coordinate in new_cells:
            if coordinate not in old_set:
                button = self._buttons[coordinate]
                button.configure(
                    bg=PREVIEW_VALID,
                    activebackground=PREVIEW_VALID,
                    text="",
                )
        self._preview_cells = new_cells

    def clear_preview(self) -> None:
        """Restore preview cells to the underlying board colors."""
        for coordinate in self._preview_cells:
            self._paint(coordinate)
        self._preview_cells = ()


class BattleshipApp(tk.Tk):
    """Main Tkinter application for Phase 2 placement."""

    def __init__(self) -> None:
        """Create the window, session and all screens."""
        super().__init__()
        self.title("Battleships — Phase 2")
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
        self._hide_button_visible = False
        self._controls_y = 88
        self._hide_button_x = 150
        self._board_top = 132

        self._build_ui()
        self.bind("<r>", self._handle_rotate_key)
        self.bind("<R>", self._handle_rotate_key)
        self._show_placement_screen()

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
        self._header.place(
            x=OUTER_MARGIN,
            y=HEADER_TOP,
            relwidth=1.0,
            width=-(2 * OUTER_MARGIN),
            height=HEADER_HEIGHT,
        )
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
            text="Phase 2 — plasarea navelor",
            anchor="nw",
            fill=HEADER_FG,
            font=SUBTITLE_FONT,
            tags="content",
        )

        self._placement_screen = self._build_placement_screen()
        self._privacy_screen = self._build_privacy_screen()
        self._complete_screen = self._build_complete_screen()
        screen_top = HEADER_TOP + HEADER_HEIGHT + SCREEN_GAP
        for screen in (
            self._placement_screen,
            self._privacy_screen,
            self._complete_screen,
        ):
            screen.place(
                x=OUTER_MARGIN,
                y=screen_top,
                relwidth=1.0,
                width=-(2 * OUTER_MARGIN),
                relheight=1.0,
                height=-(screen_top + BOTTOM_MARGIN),
            )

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
        self._orientation_button.place(x=18, y=self._controls_y)
        self._hide_button_x = (
            18 + self._orientation_button.winfo_reqwidth() + 12
        )
        self._hide_button = self._make_button(
            screen,
            "Hide screen / Next player",
            self._hide_board,
        )
        self._board_top = (
            self._controls_y
            + self._orientation_button.winfo_reqheight()
            + 12
        )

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
        """Show or hide the next-player action below the labels."""
        if self._hide_button is None:
            return
        if self._hide_button_visible:
            self._hide_button.place(
                x=self._hide_button_x,
                y=self._controls_y,
            )
        else:
            self._hide_button.place_forget()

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
        restart = self._make_button(
            screen,
            "Reîncepe plasarea",
            self._restart,
            secondary=True,
        )
        restart.place(
            relx=0.5,
            rely=0.5,
            anchor="center",
            y=10,
        )
        restart_height = restart.winfo_reqheight()
        close = self._make_button(
            screen,
            "Închide aplicația",
            self._exit_app,
        )
        close.place(
            relx=0.5,
            rely=0.5,
            anchor="center",
            y=10 + restart_height + 10,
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
                max(event.height, 1) / 2.0 - 50,
            )
        self._complete_screen.tag_raise("content")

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
        tk.Misc.tkraise(screen)
        self.update_idletasks()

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

    def _toggle_orientation(self) -> None:
        """Rotate the pending ship and refresh an active preview."""
        try:
            self._session.toggle_orientation()
        except BattleshipError:
            return
        self._cancel_leave_job()
        if self._hover_coordinate is not None:
            self._show_hover_preview(self._hover_coordinate)
        else:
            self._active_view().clear_preview()
            self._cells_var.set("")

    def _handle_rotate_key(self, _event: tk.Event) -> None:
        """Rotate the ship when R is pressed."""
        self._toggle_orientation()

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
                height / 2.0 - 50,
            )
        self._complete_screen.tag_raise("content")

    def _restart(self) -> None:
        """Reset the session and clear both board views."""
        self._session.reset()
        for player, view in self._board_views.items():
            view.render(self._session.game.board(player), show_ship=True)
            view.set_enabled(True)
        self._show_placement_screen()

    def _exit_app(self) -> None:
        """Close the Tkinter application."""
        self._cancel_leave_job()
        self.destroy()


def run() -> None:
    """Create and run the Phase 2 application."""
    app = BattleshipApp()
    app.mainloop()


if __name__ == "__main__":
    run()
