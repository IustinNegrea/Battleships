"""Tkinter interface for Phase 2: concealed ship placement.

The window creates two 10x10 board grids but shows only the active player's
grid. After the first placement, a privacy screen hides the board and asks
for the next player. The second placement ends the phase with both boards
still hidden.
"""

from __future__ import annotations

import random
import tkinter as tk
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

TITLE_FONT = ("Segoe UI", 22, "bold")
SUBTITLE_FONT = ("Segoe UI", 11)
PLAYER_FONT = ("Segoe UI", 16, "bold")
BODY_FONT = ("Segoe UI", 10)
SMALL_FONT = ("Segoe UI", 9)
COORD_FONT = ("Segoe UI", 12, "bold")
CELL_FONT = ("Segoe UI", 11, "bold")
BUTTON_FONT = ("Segoe UI", 10, "bold")


class NoiseCanvas(tk.Canvas):
    """Canvas that tiles a subtle paper-noise texture behind its content."""

    def __init__(
        self,
        master: tk.Misc,
        background: str,
        noise: str,
        *,
        tile_size: int = 64,
        density: int = 90,
        seed: int = 42,
    ) -> None:
        """Create the noise tile and tile it whenever the canvas resizes."""
        super().__init__(
            master,
            bg=background,
            bd=0,
            highlightthickness=0,
        )
        self._tile_size = tile_size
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

    def _redraw(self, event: tk.Event) -> None:
        """Repeat the noise tile over the visible canvas area."""
        self.delete("noise")
        width = max(event.width, 1)
        height = max(event.height, 1)
        for y in range(0, height, self._tile_size):
            for x in range(0, width, self._tile_size):
                self.create_image(
                    x,
                    y,
                    image=self._tile,
                    anchor="nw",
                    tags="noise",
                )


class BoardGrid(tk.Frame):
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
        """Create the labels and buttons for the grid."""
        super().__init__(master, bg=CARD_BG, bd=0, highlightthickness=0)
        self._size = size
        self._on_click = on_click
        self._on_enter = on_enter
        self._on_leave = on_leave
        self._buttons: Dict[Coordinate, tk.Button] = {}
        self._board: Optional[Board] = None
        self._preview_cells: Tuple[Coordinate, ...] = ()
        self._enabled = False
        self._build()

    def _build(self) -> None:
        """Build a square grid with fixed-size label gutters."""
        corner = tk.Frame(
            self,
            bg=CARD_BG,
            width=LABEL_GUTTER,
            height=LABEL_GUTTER,
        )
        corner.grid_propagate(False)
        corner.grid(row=0, column=0, sticky="nsew")
        self.grid_rowconfigure(0, weight=0, uniform="board_label")
        self.grid_columnconfigure(0, weight=0, uniform="board_label")

        for column in range(self._size):
            header = tk.Frame(
                self,
                bg=CARD_BG,
                width=1,
                height=LABEL_GUTTER,
            )
            header.grid_propagate(False)
            header.grid(row=0, column=column + 1, sticky="nsew")
            tk.Label(
                header,
                text=column_index_to_label(column),
                bg=CARD_BG,
                fg=COORD_FG,
                font=COORD_FONT,
            ).place(relx=0.5, rely=0.5, anchor="center")
            self.grid_columnconfigure(
                column + 1,
                weight=1,
                uniform="board_cell",
            )

        for row in range(self._size):
            row_header = tk.Frame(
                self,
                bg=CARD_BG,
                width=LABEL_GUTTER,
                height=1,
            )
            row_header.grid_propagate(False)
            row_header.grid(row=row + 1, column=0, sticky="nsew")
            tk.Label(
                row_header,
                text=str(row + 1),
                bg=CARD_BG,
                fg=COORD_FG,
                font=COORD_FONT,
            ).place(relx=0.5, rely=0.5, anchor="center")
            self.grid_rowconfigure(
                row + 1,
                weight=1,
                uniform="board_cell",
            )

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
                button.grid(
                    row=row + 1,
                    column=column + 1,
                    padx=1,
                    pady=1,
                    sticky="nsew",
                )
                button.bind(
                    "<Enter>",
                    lambda _event, cell=coordinate: self._enter(cell),
                )
                button.bind("<Leave>", lambda _event: self._leave())
                self._buttons[coordinate] = button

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
        self._hide_button: Optional[tk.Button] = None
        self._orientation_button: Optional[tk.Button] = None
        self._privacy_button: Optional[tk.Button] = None
        self._complete_label: Optional[tk.Label] = None

        self._build_ui()
        self.bind("<r>", self._handle_rotate_key)
        self.bind("<R>", self._handle_rotate_key)
        self._show_placement_screen()

    def _build_ui(self) -> None:
        """Build the header and the three switchable screens."""
        container = tk.Frame(self, bg=WINDOW_BG)
        container.pack(fill="both", expand=True, padx=20, pady=18)

        header = tk.Frame(container, bg=HEADER_BG, padx=18, pady=14)
        header.pack(fill="x")
        self._header_noise = NoiseCanvas(
            header,
            HEADER_BG,
            NOISE_COLOR,
        )
        self._header_noise.place(
            x=0,
            y=0,
            relwidth=1,
            relheight=1,
        )
        tk.Label(
            header,
            text="BATTLESHIPS",
            bg=HEADER_BG,
            fg=HEADER_FG,
            font=TITLE_FONT,
        ).pack(anchor="w")
        tk.Label(
            header,
            text="Phase 2 — plasarea navelor",
            bg=HEADER_BG,
            fg=HEADER_FG,
            font=SUBTITLE_FONT,
        ).pack(anchor="w")

        self._screen_container = tk.Frame(container, bg=WINDOW_BG)
        self._screen_container.pack(
            fill="both",
            expand=True,
            pady=(14, 0),
        )
        self._screen_container.grid_rowconfigure(0, weight=1)
        self._screen_container.grid_columnconfigure(0, weight=1)

        self._placement_screen = self._build_placement_screen()
        self._privacy_screen = self._build_privacy_screen()
        self._complete_screen = self._build_complete_screen()
        for screen in (
            self._placement_screen,
            self._privacy_screen,
            self._complete_screen,
        ):
            screen.grid(row=0, column=0, sticky="nsew")

    def _build_placement_screen(self) -> tk.Frame:
        """Build the screen used for the active player's placement."""
        screen = tk.Frame(
            self._screen_container,
            bg=CARD_BG,
            padx=18,
            pady=16,
            highlightthickness=1,
            highlightbackground=GRID_LINE,
        )

        tk.Label(
            screen,
            textvariable=self._player_var,
            bg=CARD_BG,
            fg=TEXT_FG,
            font=PLAYER_FONT,
        ).pack(anchor="w")
        tk.Label(
            screen,
            textvariable=self._cells_var,
            bg=CARD_BG,
            fg=TEXT_FG,
            font=CELL_FONT,
            anchor="w",
        ).pack(anchor="w", pady=(4, 12))

        controls = tk.Frame(screen, bg=CARD_BG)
        controls.pack(fill="x", pady=(0, 8))
        self._orientation_button = self._make_button(
            controls,
            "Rotate [R]",
            self._toggle_orientation,
            secondary=True,
        )
        self._orientation_button.grid(row=0, column=0)

        self._hide_button = self._make_button(
            controls,
            "Hide screen / Next player",
            self._hide_board,
        )
        self._hide_button.grid(row=0, column=1, padx=(12, 0))
        self._hide_button.grid_remove()

        self._board_host = NoiseCanvas(screen, CARD_BG, NOISE_COLOR)
        self._board_host.pack(fill="both", expand=True, pady=(4, 8))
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

    def _build_privacy_screen(self) -> tk.Frame:
        """Build the handoff screen with only the ready button."""
        screen = tk.Frame(
            self._screen_container,
            bg=CARD_BG,
            padx=24,
            pady=24,
            highlightthickness=1,
            highlightbackground=GRID_LINE,
        )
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

    def _build_complete_screen(self) -> tk.Frame:
        """Build the final screen shown after both ships are placed."""
        screen = tk.Frame(
            self._screen_container,
            bg=CARD_BG,
            padx=24,
            pady=24,
            highlightthickness=1,
            highlightbackground=GRID_LINE,
        )
        center = tk.Frame(screen, bg=CARD_BG)
        center.place(relx=0.5, rely=0.5, anchor="center")

        tk.Label(
            center,
            text="Strategising Complete!",
            bg=CARD_BG,
            fg=HEADER_FG,
            font=TITLE_FONT,
        ).pack(pady=(0, 12))
        self._complete_label = tk.Label(
            center,
            text="",
            bg=CARD_BG,
            fg=TEXT_FG,
            font=PLAYER_FONT,
            justify="center",
            wraplength=560,
        )
        self._complete_label.pack(pady=(0, 20))
        self._make_button(
            center,
            "Reîncepe plasarea",
            self._restart,
            secondary=True,
        ).pack(pady=(0, 8))
        self._make_button(center, "Închide aplicația", self._exit_app).pack()
        return screen

    def _make_button(
        self,
        master: tk.Misc,
        text: str,
        command: Callable[[], None],
        *,
        secondary: bool = False,
    ) -> tk.Button:
        """Create a consistently styled action button."""
        background = SECONDARY_BG if secondary else ACCENT_BG
        active_background = (
            SECONDARY_ACTIVE_BG if secondary else ACCENT_ACTIVE_BG
        )
        foreground = SECONDARY_FG if secondary else BUTTON_FG
        return tk.Button(
            master,
            text=text,
            command=command,
            bg=background,
            fg=foreground,
            activebackground=active_background,
            activeforeground=foreground,
            font=BUTTON_FONT,
            relief="flat",
            bd=0,
            padx=12,
            pady=6,
            cursor="hand2",
        )

    def _show_screen(self, screen: tk.Frame) -> None:
        """Raise the requested screen above the other stacked screens."""
        screen.tkraise()
        self.update_idletasks()

    def _layout_active_board(self) -> None:
        """Center the active board in its host and keep it square."""
        width = self._board_host.winfo_width()
        height = self._board_host.winfo_height()
        side = min(width, height)
        if side <= 1:
            side = 420
        active_view = self._active_view()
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
        if self._hide_button is not None:
            self._hide_button.grid_remove()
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
                text = "Hide screen / Finalizează"
            self._hide_button.configure(text=text)
            self._hide_button.grid()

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
        if self._complete_label is not None:
            self._complete_label.configure(
                text=(
                    "Ambele nave au fost plasate.\n"
                    "Tablele rămân ascunse până la următoarea etapă."
                )
            )
        self._show_screen(self._complete_screen)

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
