"""Tkinter interface for Phase 2: concealed ship placement.

The window creates two 10x10 board grids but shows only the active player's
grid. After the first placement, a privacy screen hides the board and asks
for the next player. The second placement ends the phase with both boards
still hidden.
"""

from __future__ import annotations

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

WINDOW_BG = "#eef3f7"
CARD_BG = "#ffffff"
HEADER_BG = "#173b57"
HEADER_FG = "#ffffff"
TEXT_FG = "#1c2b36"
MUTED_FG = "#5c6b78"
GRID_LINE = "#9fb6c4"
WATER_COLOR = "#dff1f8"
WATER_ACTIVE = "#c7e7f4"
SHIP_COLOR = "#2d6f8e"
SHIP_TEXT = "#ffffff"
MISS_COLOR = "#c9d4dc"
HIT_COLOR = "#d9534f"
PREVIEW_VALID = "#a8d5a2"
PREVIEW_INVALID = "#f1a7a7"
ACCENT_BG = "#1f6f8b"
ACCENT_ACTIVE_BG = "#185a72"
BUTTON_FG = "#ffffff"
SECONDARY_BG = "#d9e5eb"
SECONDARY_ACTIVE_BG = "#c4d6df"
SECONDARY_FG = "#173b57"

TITLE_FONT = ("Segoe UI", 22, "bold")
SUBTITLE_FONT = ("Segoe UI", 11)
PLAYER_FONT = ("Segoe UI", 16, "bold")
BODY_FONT = ("Segoe UI", 10)
SMALL_FONT = ("Segoe UI", 9)
CELL_FONT = ("Segoe UI", 11, "bold")
BUTTON_FONT = ("Segoe UI", 10, "bold")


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
        """Build column labels, row labels and cell buttons."""
        for column in range(self._size):
            label = tk.Label(
                self,
                text=column_index_to_label(column),
                bg=CARD_BG,
                fg=MUTED_FG,
                font=SMALL_FONT,
            )
            label.grid(
                row=0,
                column=column + 1,
                padx=1,
                pady=(0, 4),
                sticky="nsew",
            )
            self.grid_columnconfigure(column + 1, weight=1)

        for row in range(self._size):
            row_label = tk.Label(
                self,
                text=str(row + 1),
                bg=CARD_BG,
                fg=MUTED_FG,
                font=SMALL_FONT,
            )
            row_label.grid(
                row=row + 1,
                column=0,
                padx=(0, 4),
                pady=1,
                sticky="nsew",
            )
            self.grid_rowconfigure(row + 1, weight=1)

            for column in range(self._size):
                coordinate = Coordinate(row, column)
                button = tk.Button(
                    self,
                    text="",
                    width=3,
                    height=1,
                    font=CELL_FONT,
                    bg=WATER_COLOR,
                    fg=SHIP_TEXT,
                    activebackground=WATER_ACTIVE,
                    activeforeground=SHIP_TEXT,
                    relief="flat",
                    bd=0,
                    highlightthickness=1,
                    highlightbackground=GRID_LINE,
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
            text = "S" if show_ship else ""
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
        """Color the cells that would be occupied by a pending placement."""
        self.clear_preview()
        background = PREVIEW_VALID if preview.is_valid else PREVIEW_INVALID
        for coordinate in preview.cells:
            button = self._buttons.get(coordinate)
            if button is not None:
                button.configure(
                    bg=background,
                    activebackground=background,
                    text="",
                )
        self._preview_cells = preview.cells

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
        self._status_var = tk.StringVar()
        self._player_var = tk.StringVar()
        self._orientation_var = tk.StringVar()
        self._board_views: Dict[str, BoardGrid] = {}
        self._hide_button: Optional[tk.Button] = None
        self._orientation_button: Optional[tk.Button] = None
        self._privacy_label: Optional[tk.Label] = None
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
            fg="#cfe3ee",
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
            text=(
                "Alege celula de start. Click plasează nava; "
                "butonul Rotește schimbă orientarea."
            ),
            bg=CARD_BG,
            fg=MUTED_FG,
            font=BODY_FONT,
        ).pack(anchor="w", pady=(4, 12))

        controls = tk.Frame(screen, bg=CARD_BG)
        controls.pack(fill="x", pady=(0, 8))
        tk.Label(
            controls,
            textvariable=self._orientation_var,
            bg=CARD_BG,
            fg=TEXT_FG,
            font=BODY_FONT,
        ).grid(row=0, column=0, sticky="w")

        self._orientation_button = self._make_button(
            controls,
            "Rotește nava (R)",
            self._toggle_orientation,
            secondary=True,
        )
        self._orientation_button.grid(row=0, column=1, padx=(12, 0))

        self._hide_button = self._make_button(
            controls,
            "Hide screen / Next player",
            self._hide_board,
        )
        self._hide_button.grid(row=0, column=2, padx=(12, 0))
        self._hide_button.grid_remove()

        board_container = tk.Frame(screen, bg=CARD_BG)
        board_container.pack(fill="both", expand=True, pady=(4, 8))
        board_container.grid_rowconfigure(0, weight=1)
        board_container.grid_columnconfigure(0, weight=1)
        for player in self._session.players:
            view = BoardGrid(
                board_container,
                self._session.board_size,
                self._on_cell_click,
                self._on_cell_enter,
                self._on_cell_leave,
            )
            view.grid(row=0, column=0, sticky="nsew")
            view.grid_remove()
            self._board_views[player] = view

        legend = tk.Frame(screen, bg=CARD_BG)
        legend.pack(fill="x", pady=(2, 8))
        self._add_legend(legend, "Apă", WATER_COLOR)
        self._add_legend(legend, "Navă", SHIP_COLOR)
        self._add_legend(legend, "Previzualizare validă", PREVIEW_VALID)
        self._add_legend(legend, "Previzualizare invalidă", PREVIEW_INVALID)

        tk.Label(
            screen,
            textvariable=self._status_var,
            bg=CARD_BG,
            fg=TEXT_FG,
            font=BODY_FONT,
            justify="left",
            anchor="w",
            wraplength=680,
        ).pack(fill="x")
        return screen

    def _build_privacy_screen(self) -> tk.Frame:
        """Build the screen that hides the previous player's board."""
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
            text="ECRAN ASCUNS",
            bg=CARD_BG,
            fg=HEADER_BG,
            font=TITLE_FONT,
        ).pack(pady=(0, 12))
        self._privacy_label = tk.Label(
            center,
            text="",
            bg=CARD_BG,
            fg=TEXT_FG,
            font=PLAYER_FONT,
            justify="center",
            wraplength=560,
        )
        self._privacy_label.pack(pady=(0, 8))
        tk.Label(
            center,
            text=(
                "Tabla precedentă nu este afișată. "
                "Continuați doar când calculatorul este la jucătorul corect."
            ),
            bg=CARD_BG,
            fg=MUTED_FG,
            font=BODY_FONT,
            justify="center",
            wraplength=560,
        ).pack(pady=(0, 20))
        self._privacy_button = self._make_button(
            center,
            "",
            self._begin_next_player,
        )
        self._privacy_button.pack()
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
            text="PLASARE COMPLETĂ",
            bg=CARD_BG,
            fg=HEADER_BG,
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

    def _add_legend(self, parent: tk.Misc, text: str, color: str) -> None:
        """Add one colored legend entry to the placement screen."""
        item = tk.Frame(parent, bg=CARD_BG)
        item.pack(side="left", padx=(0, 14))
        tk.Label(
            item,
            bg=color,
            width=2,
            height=1,
            relief="flat",
        ).pack(side="left")
        tk.Label(
            item,
            text=text,
            bg=CARD_BG,
            fg=MUTED_FG,
            font=SMALL_FONT,
        ).pack(side="left", padx=(4, 0))

    def _show_screen(self, screen: tk.Frame) -> None:
        """Hide every screen and raise the requested one."""
        for child in self._screen_container.winfo_children():
            child.grid_remove()
        screen.grid(row=0, column=0, sticky="nsew")

    def _active_view(self) -> BoardGrid:
        """Return the board view for the active player."""
        return self._board_views[self._session.active_player]

    def _orientation_text(self) -> str:
        """Return a human-readable orientation label."""
        if self._session.orientation is Orientation.HORIZONTAL:
            return "Orientare: orizontală"
        return "Orientare: verticală"

    def _format_cells(self, cells: Tuple[Coordinate, ...]) -> str:
        """Format ship cells as algebraic coordinates."""
        return ", ".join(
            cell.to_algebraic(self._session.board_size) for cell in cells
        )

    def _show_placement_screen(self) -> None:
        """Show the active player's board and reset the placement controls."""
        if self._hide_button is not None:
            self._hide_button.grid_remove()
        if self._orientation_button is not None:
            self._orientation_button.configure(state=tk.NORMAL)
        for view in self._board_views.values():
            view.grid_remove()

        player = self._session.active_player
        self._player_var.set(f"{player} — plasează-ți nava")
        self._orientation_var.set(self._orientation_text())
        self._status_var.set(
            "Alege o celulă pentru capătul navei. "
            "Click confirmă plasarea."
        )
        active_view = self._board_views[player]
        active_view.render(self._session.board, show_ship=True)
        active_view.set_enabled(True)
        active_view.grid(row=0, column=0, sticky="nsew")
        self._show_screen(self._placement_screen)

    def _on_cell_enter(self, coordinate: Coordinate) -> None:
        """Preview the ship placement under the pointer."""
        if self._session.phase is not PlacementPhase.PLACING:
            return
        try:
            preview = self._session.preview(coordinate)
        except BattleshipError as error:
            self._status_var.set(str(error))
            return
        self._active_view().show_preview(preview)
        if preview.is_valid:
            cells = self._format_cells(preview.cells)
            self._status_var.set(
                f"Plasare validă: {cells}. Click pentru confirmare."
            )
        else:
            self._status_var.set(preview.reason)

    def _on_cell_leave(self) -> None:
        """Remove the hover preview when the pointer leaves the grid."""
        if self._session.phase is not PlacementPhase.PLACING:
            return
        self._active_view().clear_preview()
        self._status_var.set(
            "Alege o celulă pentru capătul navei. "
            "Click confirmă plasarea."
        )

    def _on_cell_click(self, coordinate: Coordinate) -> None:
        """Place the active player's ship at the clicked cell."""
        if self._session.phase is not PlacementPhase.PLACING:
            return
        try:
            ship = self._session.place(coordinate)
        except BattleshipError as error:
            self._status_var.set(str(error))
            self.bell()
            return

        active_view = self._active_view()
        active_view.clear_preview()
        active_view.render(self._session.board, show_ship=True)
        active_view.set_enabled(False)
        if self._orientation_button is not None:
            self._orientation_button.configure(state=tk.DISABLED)
        if self._hide_button is not None:
            if self._session.active_player == self._session.players[0]:
                text = "Hide screen / Next player"
            else:
                text = "Hide screen / Finalizează"
            self._hide_button.configure(text=text)
            self._hide_button.grid()
        self._status_var.set(
            f"Navă plasată: {self._format_cells(ship.cells)}. "
            "Ascunde tabla înainte de a continua."
        )

    def _toggle_orientation(self) -> None:
        """Rotate the pending ship and refresh the preview controls."""
        try:
            self._session.toggle_orientation()
        except BattleshipError:
            return
        self._orientation_var.set(self._orientation_text())
        self._active_view().clear_preview()
        self._status_var.set(
            "Orientare schimbată. Alege o celulă pentru noul capăt."
        )

    def _handle_rotate_key(self, _event: tk.Event) -> None:
        """Rotate the ship when R is pressed."""
        self._toggle_orientation()

    def _hide_board(self) -> None:
        """Hide the board and advance to the privacy or completion screen."""
        try:
            self._session.hide_screen()
        except BattleshipError as error:
            self._status_var.set(str(error))
            return
        if self._session.phase is PlacementPhase.HANDOFF:
            self._show_privacy_screen()
        else:
            self._show_complete_screen()

    def _show_privacy_screen(self) -> None:
        """Display the handoff prompt without any board visible."""
        if self._privacy_label is not None:
            self._privacy_label.configure(
                text=(
                    f"Tabla lui {self._session.active_player} este ascunsă.\n"
                    f"Predă calculatorul lui {self._session.next_player}."
                )
            )
        if self._privacy_button is not None:
            self._privacy_button.configure(
                text=(
                    f"Sunt {self._session.next_player} — "
                    "arată tabla mea"
                )
            )
        self._show_screen(self._privacy_screen)

    def _begin_next_player(self) -> None:
        """Reveal the second player's board after the handoff."""
        try:
            self._session.begin_next_player()
        except BattleshipError as error:
            self._status_var.set(str(error))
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
            view.grid_remove()
        self._show_placement_screen()

    def _exit_app(self) -> None:
        """Close the Tkinter application."""
        self.destroy()


def run() -> None:
    """Create and run the Phase 2 application."""
    app = BattleshipApp()
    app.mainloop()


if __name__ == "__main__":
    run()
