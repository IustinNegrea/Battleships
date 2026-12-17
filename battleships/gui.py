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

from PIL import Image, ImageTk

from .board import Board
from .errors import BattleshipError, DuplicateShotError
from .firing import FiringPhase, FiringSession
from .models import (
    CellState,
    Coordinate,
    DEFAULT_FLEET,
    FleetShip,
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
HEADER_HEIGHT = 102
SCREEN_GAP = 14
BOTTOM_MARGIN = 18
BACKGROUND_NOISE = WATER_COLOR
DISABLED_FG = "#b8a587"

FONT_FAMILY = "Arcade Normal"

TITLE_FONT = (FONT_FAMILY, 18, "bold")
SUBTITLE_FONT = (FONT_FAMILY, 10)
PLAYER_FONT = (FONT_FAMILY, 12, "bold")
BODY_FONT = (FONT_FAMILY, 10)
SMALL_FONT = (FONT_FAMILY, 10)
COORD_FONT = (FONT_FAMILY, 11, "bold")
CELL_FONT = (FONT_FAMILY, 10, "bold")
STATUS_FONT = (FONT_FAMILY, 10)
BUTTON_FONT = (FONT_FAMILY, 10, "bold")
MENU_TITLE_FONT = (FONT_FAMILY, 26, "bold")
MENU_SUBTITLE_FONT = (FONT_FAMILY, 11)
MENU_BUTTON_FONT = (FONT_FAMILY, 12, "bold")
DIALOG_TITLE_FONT = (FONT_FAMILY, 18, "bold")

FLEET_PANEL_WIDTH = 268
STRIKE_COLOR = "#000000"
MENU_TITLE_OFFSET = 0.24
DIALOG_WIDTH = 560
DIALOG_HEIGHT = 380

GAME_MODES = (
    {
        "key": "classic",
        "label": "Classic 10x10",
        "board_size": 10,
        "fleet": DEFAULT_FLEET,
    },
    {
        "key": "mines",
        "label": "Mines 15x15",
        "board_size": 15,
        "fleet": DEFAULT_FLEET + (
            FleetShip("Destroyer", 5),
            FleetShip("Mine", 1, decoy=True),
            FleetShip("Mine", 1, decoy=True),
            FleetShip("Mine", 1, decoy=True),
        ),
    },
)


class NoiseCanvas(tk.Canvas):
    """Canvas that tiles a procedural wood, paper or noise texture."""

    def __init__(
        self,
        master: tk.Misc,
        background: str,
        noise: str,
        *,
        tile_size: int = 128,
        density: int = 90,
        seed: int = 42,
        radius: int = 0,
        border: Optional[str] = None,
        outer_background: str = WINDOW_BG,
        texture: str = "noise",
        burnt_edges: bool = False,
    ) -> None:
        """Create the texture tile and redraw on canvas resize."""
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
        self._texture = texture
        self._burnt_edges = burnt_edges
        self._paper_tiles: Tuple[ImageTk.PhotoImage, ...] = ()
        if texture == "wood":
            self._tile = self._make_wood_tile(tile_size, seed)
        elif texture == "paper":
            self._paper_tiles = self._make_paper_tiles(tile_size, seed)
            self._tile = self._paper_tiles[0]
        else:
            self._tile = self._make_tile(
                background,
                noise,
                tile_size,
                density,
                seed,
            )
        self.bind("<Configure>", self._redraw)

    def _make_wood_tile(
        self,
        tile_size: int,
        seed: int,
    ) -> ImageTk.PhotoImage:
        """Generate a pixel-art wooden plank table texture with Pillow."""
        grid = 48
        rng = random.Random(seed)
        palette = (
            (32, 15, 4),
            (44, 22, 7),
            (56, 29, 10),
            (68, 36, 13),
            (82, 45, 17),
        )
        image = Image.new("RGB", (grid, grid))
        pixels = image.load()
        plank_height = 24
        for y in range(grid):
            plank = y // plank_height
            local_y = y % plank_height
            seam_x = (plank * 24 + 11) % grid
            row_bias = rng.choice((-1, 0, 0, 1))
            for x in range(grid):
                if local_y == 0 or x == seam_x:
                    pixels[x, y] = palette[0]
                    continue
                idx = 2 + row_bias
                if rng.random() < 0.28:
                    idx += rng.choice((-1, 1))
                if local_y in (1, plank_height - 1) and rng.random() < 0.6:
                    idx -= 1
                idx = max(0, min(len(palette) - 1, idx))
                pixels[x, y] = palette[idx]
        for _ in range(5):
            kx = rng.randrange(grid)
            ky = rng.randrange(grid)
            for dx in range(-2, 3):
                pixels[(kx + dx) % grid, ky] = palette[0]
        scaled = image.resize((tile_size, tile_size), Image.NEAREST)
        return ImageTk.PhotoImage(scaled, master=self)

    def _make_paper_tiles(
        self,
        tile_size: int,
        seed: int,
    ) -> Tuple[ImageTk.PhotoImage, ...]:
        """Generate 8 rotated/flipped pixel-art parchment tile variants."""
        grid = 48
        rng = random.Random(seed + 101)
        palette = (
            (164, 130, 76),
            (176, 144, 90),
            (188, 156, 102),
            (200, 172, 118),
            (212, 186, 132),
        )
        levels = [[2 for _ in range(grid)] for _ in range(grid)]
        for _ in range(18):
            cx = rng.randrange(grid)
            cy = rng.randrange(grid)
            radius = rng.randint(3, 7)
            delta = rng.choice((-1, 1))
            for dy in range(-radius, radius + 1):
                for dx in range(-radius, radius + 1):
                    if dx * dx + dy * dy <= radius * radius:
                        if rng.random() < 0.65:
                            levels[(cy + dy) % grid][(cx + dx) % grid] += delta
        image = Image.new("RGB", (grid, grid))
        pixels = image.load()
        for y in range(grid):
            for x in range(grid):
                idx = levels[y][x]
                if rng.random() < 0.22:
                    idx += rng.choice((-1, 1))
                idx = max(0, min(len(palette) - 1, idx))
                pixels[x, y] = palette[idx]
        base = image.resize((tile_size, tile_size), Image.NEAREST)
        flipped = base.transpose(Image.FLIP_LEFT_RIGHT)
        variants = []
        for source in (base, flipped):
            for angle in (0, 90, 180, 270):
                rotated = source.rotate(angle) if angle else source
                variants.append(ImageTk.PhotoImage(rotated, master=self))
        return tuple(variants)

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
        y_values = range(start_y, height, self._tile_size)
        x_values = range(start_x, width, self._tile_size)
        for row_idx, y in enumerate(y_values):
            for col_idx, x in enumerate(x_values):
                if self._paper_tiles:
                    variant = (
                        row_idx * 73856093 ^ col_idx * 19349663
                    ) % len(self._paper_tiles)
                    tile = self._paper_tiles[variant]
                else:
                    tile = self._tile
                self.create_image(
                    x,
                    y,
                    image=tile,
                    anchor="nw",
                    tags="noise",
                )
        if self._burnt_edges:
            self._draw_burnt_edges(width, height)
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

    def _draw_burnt_edges(self, width: int, height: int) -> None:
        """Draw pixel-art charred and singed edges around parchment."""
        step = 4
        rng = random.Random(99)
        shades = ("#221004", "#3b200c", "#5c3718", "#7d5126")
        for x in range(0, width, step):
            depth_top = rng.randint(1, 3)
            depth_bot = rng.randint(1, 3)
            for layer in range(depth_top):
                color = shades[min(layer, len(shades) - 1)]
                self.create_rectangle(
                    x,
                    layer * step,
                    x + step,
                    (layer + 1) * step,
                    fill=color,
                    outline="",
                    tags="frame",
                )
            for layer in range(depth_bot):
                color = shades[min(layer, len(shades) - 1)]
                self.create_rectangle(
                    x,
                    height - (layer + 1) * step,
                    x + step,
                    height - layer * step,
                    fill=color,
                    outline="",
                    tags="frame",
                )
        for y in range(0, height, step):
            depth_left = rng.randint(1, 3)
            depth_right = rng.randint(1, 3)
            for layer in range(depth_left):
                color = shades[min(layer, len(shades) - 1)]
                self.create_rectangle(
                    layer * step,
                    y,
                    (layer + 1) * step,
                    y + step,
                    fill=color,
                    outline="",
                    tags="frame",
                )
            for layer in range(depth_right):
                color = shades[min(layer, len(shades) - 1)]
                self.create_rectangle(
                    width - (layer + 1) * step,
                    y,
                    width - layer * step,
                    y + step,
                    fill=color,
                    outline="",
                    tags="frame",
                )


class PaperCanvas(NoiseCanvas):
    """Rounded vintage paper card with procedural paper grain."""

    def __init__(self, master: tk.Misc) -> None:
        """Create a paper card using the procedural paper texture."""
        super().__init__(
            master,
            CARD_BG,
            NOISE_COLOR,
            radius=CARD_RADIUS,
            border=GRID_LINE,
            outer_background=WINDOW_BG,
            texture="paper",
            burnt_edges=True,
        )


class RoundedButton(tk.Canvas):
    """Canvas-drawn button with subtly rounded corners and wood texture."""

    _WOOD_TILE_CACHE: Dict[Tuple[str, int, int], ImageTk.PhotoImage] = {}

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
        self._wood_tile = self._get_wood_tile(self._base_bg)
        self._wood_tile_active = self._get_wood_tile(self._active_bg)
        self._update_size()
        self.bind("<Configure>", self._on_configure)
        self.bind("<Enter>", self._on_enter)
        self.bind("<Leave>", self._on_leave)
        self.bind("<ButtonPress-1>", self._on_press)
        self.bind("<ButtonRelease-1>", self._on_release)

    @classmethod
    def _get_wood_tile(
        cls,
        base_color: str,
        tile_size: int = 128,
        seed: int = 42,
    ) -> ImageTk.PhotoImage:
        """Return a cached wood-texture tile tinted for a button color."""
        key = (base_color, tile_size, seed)
        cached = cls._WOOD_TILE_CACHE.get(key)
        if cached is not None:
            return cached
        tile = cls._make_wood_tile(base_color, tile_size, seed)
        cls._WOOD_TILE_CACHE[key] = tile
        return tile

    @staticmethod
    def _hex_to_rgb(color: str) -> Tuple[int, int, int]:
        """Convert a #rrggbb color string to an RGB tuple."""
        value = color.lstrip("#")
        return (int(value[0:2], 16), int(value[2:4], 16), int(value[4:6], 16))

    @classmethod
    def _make_wood_tile(
        cls,
        base_color: str,
        tile_size: int = 128,
        seed: int = 42,
    ) -> ImageTk.PhotoImage:
        """Generate a wood plank tile tinted toward the given base color."""
        grid = 48
        rng = random.Random(seed + sum(cls._hex_to_rgb(base_color)))
        base_r, base_g, base_b = cls._hex_to_rgb(base_color)
        # Build a small palette around the base color.
        factors = (0.55, 0.78, 1.0, 1.22, 1.42)
        palette = []
        for factor in factors:
            palette.append(
                (
                    max(0, min(255, int(base_r * factor))),
                    max(0, min(255, int(base_g * factor))),
                    max(0, min(255, int(base_b * factor))),
                )
            )
        image = Image.new("RGB", (grid, grid))
        pixels = image.load()
        plank_height = 24
        for y in range(grid):
            plank = y // plank_height
            local_y = y % plank_height
            seam_x = (plank * 24 + 11) % grid
            row_bias = rng.choice((-1, 0, 0, 1))
            for x in range(grid):
                if local_y == 0 or x == seam_x:
                    pixels[x, y] = palette[0]
                    continue
                idx = 2 + row_bias
                if rng.random() < 0.28:
                    idx += rng.choice((-1, 1))
                if local_y in (1, plank_height - 1) and rng.random() < 0.6:
                    idx -= 1
                idx = max(0, min(len(palette) - 1, idx))
                pixels[x, y] = palette[idx]
        for _ in range(5):
            kx = rng.randrange(grid)
            ky = rng.randrange(grid)
            for dx in range(-2, 3):
                pixels[(kx + dx) % grid, ky] = palette[0]
        scaled = image.resize((tile_size, tile_size), Image.NEAREST)
        return ImageTk.PhotoImage(scaled)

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
        """Draw the button surface, wood body and label."""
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
        if self._state == tk.DISABLED:
            fill = self._base_bg
            foreground = DISABLED_FG
            tile = self._wood_tile
            border = "#4a2c10"
        elif self._pressed or self._hover:
            fill = self._active_bg
            foreground = self._active_fg
            tile = self._wood_tile_active
            border = "#d2b07a"
        else:
            fill = self._base_bg
            foreground = self._base_fg
            tile = self._wood_tile
            border = "#8a5f2b"
        self.create_polygon(
            self._rounded_points(width, height, self._radius),
            fill=fill,
            outline="",
        )
        tile_size = 128
        for y in range(0, height, tile_size):
            for x in range(0, width, tile_size):
                self.create_image(
                    x,
                    y,
                    image=tile,
                    anchor="nw",
                )
        for polygon in NoiseCanvas._corner_polygons(
            width, height, self._radius
        ):
            self.create_polygon(
                polygon,
                fill=self._surface_bg,
                outline="",
            )
        self.create_line(
            NoiseCanvas._rounded_outline(width, height, self._radius),
            fill=border,
            width=1,
        )
        self.create_text(
            width / 2.0,
            height / 2.0,
            text=self._text,
            fill=foreground,
            font=self._font,
            anchor="center",
        )

    @classmethod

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
        super().__init__(master, CARD_BG, NOISE_COLOR, texture="paper")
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
        self._cell_noises: Dict[Coordinate, Tuple[int, ...]] = {}
        self._marks: Dict[Coordinate, Tuple[int, ...]] = {}
        self._origin_x = 0.0
        self._origin_y = 0.0
        self._gutter = float(LABEL_GUTTER)
        self._cell = 1.0
        self.bind("<Button-1>", self._on_click_event)
        self.bind("<Motion>", self._on_motion)
        self.bind("<Leave>", self._on_leave_event)

    @staticmethod
    def _jittered_cell_points(
        coordinate: Coordinate,
        left: float,
        top: float,
        right: float,
        bottom: float,
    ) -> list:
        """Return a cell polygon with organic random edge variations."""
        rng = random.Random(
            coordinate.row * 31 + coordinate.column * 97 + 7
        )
        amp = max(1.0, min(2.2, (right - left) * 0.04))
        steps = 4
        points = []
        for i in range(steps):
            t = i / steps
            jx = rng.uniform(-amp * 0.4, amp * 0.4) if i else 0.0
            jy = rng.uniform(-amp, amp) if i else 0.0
            points.append((left + (right - left) * t + jx, top + jy))
        for i in range(steps):
            t = i / steps
            jx = rng.uniform(-amp, amp) if i else 0.0
            jy = rng.uniform(-amp * 0.4, amp * 0.4) if i else 0.0
            points.append((right + jx, top + (bottom - top) * t + jy))
        for i in range(steps):
            t = i / steps
            jx = rng.uniform(-amp * 0.4, amp * 0.4) if i else 0.0
            jy = rng.uniform(-amp, amp) if i else 0.0
            points.append((right - (right - left) * t + jx, bottom + jy))
        for i in range(steps):
            t = i / steps
            jx = rng.uniform(-amp, amp) if i else 0.0
            jy = rng.uniform(-amp * 0.4, amp * 0.4) if i else 0.0
            points.append((left + jx, bottom - (bottom - top) * t + jy))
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
        """Position jittered cells, noise, ships, labels and hit marks."""
        self.delete("labels")
        self.delete("cells")
        self.delete("cell_noise")
        self.delete("ships")
        self.delete("preview")
        self.delete("marks")
        self._cell_noises = {}
        self._marks = {}
        side = min(width, height)
        gutter = (
            min(LABEL_GUTTER, max(side // 4, 1))
            if side < 120
            else LABEL_GUTTER
        )
        cell = (side - 2 * gutter) / self._size
        origin_x = (width - side) / 2.0
        origin_y = (height - side) / 2.0
        self._origin_x = origin_x
        self._origin_y = origin_y
        self._gutter = float(gutter)
        self._cell = cell
        for row in range(self._size):
            for column in range(self._size):
                coordinate = Coordinate(row, column)
                left, top, right, bottom = self._cell_box(coordinate)
                item = self.create_polygon(
                    self._jittered_cell_points(
                        coordinate,
                        left,
                        top,
                        right,
                        bottom,
                    ),
                    fill=WATER_COLOR,
                    outline="#241205",
                    width=2,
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
        """Repaint every cell, ship oval and hit mark from board state."""
        for coordinate in self._cells:
            self._paint(coordinate)
        self._draw_all_ships()

    def _clear_cell_noise(self, coordinate: Coordinate) -> None:
        """Remove noise specks previously drawn inside a cell."""
        for item in self._cell_noises.pop(coordinate, ()):
            self.delete(item)

    def _draw_cell_noise(
        self,
        coordinate: Coordinate,
        is_miss: bool,
    ) -> None:
        """Draw deterministic pixel-art noise specks inside a cell."""
        self._clear_cell_noise(coordinate)
        left, top, right, bottom = self._cell_box(coordinate)
        tile = right - left
        if tile < 8:
            return
        rng = random.Random(
            coordinate.row * 53 + coordinate.column * 131 + 19
        )
        shades = (
            ("#85653d", "#ad8e63")
            if is_miss
            else ("#5f3b11", "#8a5e27")
        )
        speck = max(2.0, tile * 0.07)
        items = []
        for _ in range(7):
            sx = rng.uniform(left + 3, max(left + 4, right - speck - 3))
            sy = rng.uniform(top + 3, max(top + 4, bottom - speck - 3))
            items.append(
                self.create_rectangle(
                    sx,
                    sy,
                    sx + speck,
                    sy + speck,
                    fill=rng.choice(shades),
                    outline="",
                    tags="cell_noise",
                )
            )
        self._cell_noises[coordinate] = tuple(items)

    def _clear_mark(self, coordinate: Coordinate) -> None:
        """Remove any hit mark previously drawn over a cell."""
        for item in self._marks.pop(coordinate, ()):
            self.delete(item)

    def _draw_hit_mark(self, coordinate: Coordinate) -> None:
        """Draw a hand-drawn stylized red X with ink jitter over a hit."""
        left, top, right, bottom = self._cell_box(coordinate)
        tile = right - left
        rng = random.Random(
            coordinate.row * 41 + coordinate.column * 89 + 5
        )
        inset = tile * 0.16
        jitter = max(1.2, tile * 0.045)
        x1 = left + inset + rng.uniform(-jitter, jitter)
        x2 = right - inset + rng.uniform(-jitter, jitter)
        y1 = top + inset + rng.uniform(-jitter, jitter)
        y2 = bottom - inset + rng.uniform(-jitter, jitter)
        x3 = left + inset + rng.uniform(-jitter, jitter)
        x4 = right - inset + rng.uniform(-jitter, jitter)
        y3 = bottom - inset + rng.uniform(-jitter, jitter)
        y4 = top + inset + rng.uniform(-jitter, jitter)

        def stroke_pts(
            ax: float,
            ay: float,
            bx: float,
            by: float,
        ) -> list:
            """Return jittered points for one hand-drawn stroke."""
            pts = []
            for i in range(5):
                t = i / 4.0
                off = math.sin(t * math.pi) * rng.uniform(-jitter, jitter)
                pts.extend([
                    ax + (bx - ax) * t + off,
                    ay + (by - ay) * t - off * 0.6,
                ])
            return pts

        stroke_a = stroke_pts(x1, y1, x2, y2)
        stroke_b = stroke_pts(x3, y3, x4, y4)
        width = max(3.5, tile * 0.12)
        items = []
        for color, line_width in (
            (HIT_MARK_SHADOW, width + 2.2),
            (HIT_MARK_COLOR, width),
        ):
            items.append(
                self.create_line(
                    *stroke_a,
                    fill=color,
                    width=line_width,
                    capstyle=tk.ROUND,
                    joinstyle=tk.ROUND,
                    smooth=True,
                    tags="marks",
                )
            )
            items.append(
                self.create_line(
                    *stroke_b,
                    fill=color,
                    width=line_width,
                    capstyle=tk.ROUND,
                    joinstyle=tk.ROUND,
                    smooth=True,
                    tags="marks",
                )
            )
        self._marks[coordinate] = tuple(items)
        self.tag_raise("marks")

    def _draw_ship_oval(
        self,
        cells: Tuple[Coordinate, ...],
        orientation: Orientation,
        *,
        tag: str,
        seed_val: int,
    ) -> None:
        """Draw a filled tilted oval hull extending past cell borders."""
        if not cells or self._cell <= 1.0:
            return
        left1, top1, right1, bottom1 = self._cell_box(cells[0])
        left2, top2, right2, bottom2 = self._cell_box(cells[-1])
        box_left = min(left1, left2)
        box_top = min(top1, top2)
        box_right = max(right1, right2)
        box_bottom = max(bottom1, bottom2)
        pad_long = self._cell * 0.16
        pad_short = self._cell * 0.08
        if orientation is Orientation.HORIZONTAL:
            box_left -= pad_long
            box_right += pad_long
            box_top -= pad_short
            box_bottom += pad_short
        else:
            box_top -= pad_long
            box_bottom += pad_long
            box_left -= pad_short
            box_right += pad_short
        cx = (box_left + box_right) / 2.0
        cy = (box_top + box_bottom) / 2.0
        rx = (box_right - box_left) / 2.0
        ry = (box_bottom - box_top) / 2.0
        rng = random.Random(seed_val)
        angle = rng.uniform(-0.085, 0.085)
        cos_a = math.cos(angle)
        sin_a = math.sin(angle)
        points = []
        steps = 28
        for i in range(steps):
            theta = 2.0 * math.pi * i / steps
            px = rx * math.cos(theta)
            py = ry * math.sin(theta)
            points.extend([
                cx + px * cos_a - py * sin_a,
                cy + px * sin_a + py * cos_a,
            ])
        self.create_polygon(
            *points,
            fill=SHIP_COLOR,
            outline="#1a0b02",
            width=2,
            tags=tag,
        )

    def _draw_all_ships(self) -> None:
        """Draw filled tilted ovals for all placed ships when visible."""
        self.delete("ships")
        if not self._show_ship or self._board is None:
            return
        for ship in self._board.ships:
            seed_val = (
                ship.start.row * 37
                + ship.start.column * 73
                + ship.length * 13
            )
            self._draw_ship_oval(
                ship.cells,
                ship.orientation,
                tag="ships",
                seed_val=seed_val,
            )
        self.tag_raise("ships")
        self.tag_raise("marks")
        self.tag_raise("labels")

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
        is_miss = state in (CellState.HIT, CellState.MISS)
        background = MISS_COLOR if is_miss else WATER_COLOR
        self.itemconfigure(item, fill=background, outline="#241205")
        self._draw_cell_noise(coordinate, is_miss=is_miss)
        if state is CellState.HIT:
            self._draw_hit_mark(coordinate)
        self.tag_raise("ships")
        self.tag_raise("marks")
        self.tag_raise("labels")

    def show_preview(self, preview: PlacementPreview) -> None:
        """Draw the pending ship preview as a tilted oval."""
        new_cells = tuple(
            coordinate
            for coordinate in preview.cells
            if coordinate in self._cells
        )
        self.delete("preview")
        if new_cells:
            seed_val = (
                new_cells[0].row * 37
                + new_cells[0].column * 73
                + len(new_cells) * 13
            )
            self._draw_ship_oval(
                new_cells,
                preview.orientation,
                tag="preview",
                seed_val=seed_val,
            )
            self.tag_raise("preview")
            self.tag_raise("marks")
            self.tag_raise("labels")
        self._preview_cells = new_cells

    def clear_preview(self) -> None:
        """Remove the pending ship preview oval."""
        self.delete("preview")
        self._preview_cells = ()


class BattleshipApp(tk.Tk):
    """Main Tkinter application for placement and turn-based firing."""

    def __init__(self) -> None:
        """Create the window, sessions and all screens."""
        super().__init__()
        self.title("Battleships")
        self.geometry("940x880")
        self.minsize(820, 760)
        self.configure(bg=WINDOW_BG)

        self._player_names: Tuple[str, str] = ("Player A", "Player B")
        self._player1_var = tk.StringVar(value=self._player_names[0])
        self._player2_var = tk.StringVar(value=self._player_names[1])
        self._mode_index = 0
        self._session = self._new_session(self._player_names)
        self._player_var = tk.StringVar()
        self._cells_var = tk.StringVar()
        self._hover_coordinate: Optional[Coordinate] = None
        self._leave_job: Optional[str] = None
        self._board_views: Dict[str, BoardGrid] = {}
        self._hide_button: Optional[RoundedButton] = None
        self._orientation_button: Optional[RoundedButton] = None
        self._placement_menu_button: Optional[RoundedButton] = None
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
        self._options_rule_lines: list = []
        self._options_control_lines: list = []
        self._options_p1_label: Optional[int] = None
        self._options_p2_label: Optional[int] = None
        self._player1_entry: Optional[tk.Entry] = None
        self._player2_entry: Optional[tk.Entry] = None
        self._fullscreen_button: Optional[RoundedButton] = None
        self._mode_button: Optional[RoundedButton] = None
        self._mode_screen: Optional[PaperCanvas] = None
        self._mode_title_item: Optional[int] = None
        self._mode_subtitle_item: Optional[int] = None
        self._fullscreen = False
        self._winner_dialog: Optional[tk.Toplevel] = None
        self._winner_restart_button: Optional[RoundedButton] = None
        self._winner_quit_button: Optional[RoundedButton] = None
        self._fleet_canvas: Optional[NoiseCanvas] = None
        self._strike_offsets: Dict[Tuple[str, int], Tuple[int, int]] = {}
        self._strike_rng = random.Random()
        self._hide_button_visible = False
        self._complete_title_offset = 85
        self._board_top = 104
        self._fire_board_top = 104

        self._build_ui()
        self.bind_all("<r>", self._handle_rotate_key)
        self.bind_all("<R>", self._handle_rotate_key)
        self.bind_all("<Return>", self._handle_enter_key)
        self.bind_all("<KP_Enter>", self._handle_enter_key)
        self.bind_all("<space>", self._handle_enter_key)
        self.bind_all("<Shift_L>", self._handle_prev_ship_key)
        self.bind_all("<Shift_R>", self._handle_prev_ship_key)
        self.bind_all("<Control_L>", self._handle_next_ship_key)
        self.bind_all("<Control_R>", self._handle_next_ship_key)
        for index in range(1, 10):
            self.bind_all(
                f"<Key-{index}>",
                lambda _e, idx=index - 1: self._handle_number_ship_key(idx),
            )
        self.bind_all("<F11>", self._handle_fullscreen_key)
        self.bind_all("<Escape>", self._handle_escape_key)
        self._show_menu()

    def _current_mode(self) -> dict:
        """Return the currently selected game mode configuration."""
        return GAME_MODES[self._mode_index]

    def _new_session(self, player_names: Tuple[str, str]) -> PlacementSession:
        """Create a placement session for the selected mode."""
        mode = self._current_mode()
        return PlacementSession(
            player_names,
            board_size=mode["board_size"],
            fleet=mode["fleet"],
        )

    def _mode_label(self) -> str:
        """Return the label shown on the mode selector button."""
        return f"Mode: {self._current_mode()['label']}"

    def _cycle_mode(self) -> None:
        """Switch to the next game mode and reset the match."""
        self._mode_index = (self._mode_index + 1) % len(GAME_MODES)
        if self._mode_button is not None:
            self._mode_button.configure(text=self._mode_label())
        self._update_options_rules()
        self._apply_mode_change()

    def _apply_mode_change(self) -> None:
        """Reset the current session to match the selected mode."""
        self._cancel_leave_job()
        self._close_winner_dialog()
        self._firing = None
        self._session = self._new_session(self._player_names)
        self._strike_offsets.clear()
        self._hover_coordinate = None
        self._rebuild_boards()

    def _update_options_rules(self) -> None:
        """Refresh options screen rule lines for the selected mode."""
        mode = self._current_mode()
        fleet = mode["fleet"]
        ship_count = sum(1 for s in fleet if not s.decoy)
        mine_count = sum(1 for s in fleet if s.decoy)
        line1 = f"Each player places {len(fleet)} pieces on a "
        line1 += f"{mode['board_size']} x {mode['board_size']} board."
        line2 = "Players alternate shots."
        if mine_count:
            line3 = (
                f"Sink all {ship_count} enemy ships to win. "
                "Mines are decoys (HIT, no sink)."
            )
        else:
            line3 = "Sink the entire enemy fleet to win."
        texts = (line1, line2, line3)
        for item, text in zip(self._options_rule_lines, texts):
            self._options_screen.itemconfigure(item, text=text)

    def _rebuild_boards(self) -> None:
        """Rebuild board-dependent screens for the selected mode."""
        for screen_name in (
            "_placement_screen",
            "_privacy_screen",
            "_complete_screen",
            "_firing_screen",
        ):
            screen = getattr(self, screen_name, None)
            if screen is not None:
                screen.destroy()
        self._board_views = {}
        self._fire_views = {}
        self._hide_button = None
        self._orientation_button = None
        self._placement_menu_button = None
        self._privacy_button = None
        self._complete_title_item = None
        self._turn_item = None
        self._fire_status_item = None
        self._ready_button = None
        self._surrender_button = None
        self._fleet_canvas = None

        self._placement_screen = self._build_placement_screen()
        self._privacy_screen = self._build_privacy_screen()
        self._complete_screen = self._build_complete_screen()
        self._firing_screen = self._build_firing_screen()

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

    def _build_ui(self) -> None:
        """Build the wooden table background, header and switchable screens."""
        self._background = NoiseCanvas(
            self,
            WINDOW_BG,
            BACKGROUND_NOISE,
            texture="wood",
        )
        self._background.pack(fill="both", expand=True)
        self._screen_container = self._background

        self._header = PaperCanvas(self._background)
        self._header.create_text(
            18,
            20,
            text="BATTLESHIPS",
            anchor="nw",
            fill=HEADER_FG,
            font=TITLE_FONT,
            tags="content",
        )
        self._header.create_text(
            18,
            62,
            text="Hide your ship. Hunt the enemy.",
            anchor="nw",
            fill=HEADER_FG,
            font=SUBTITLE_FONT,
            tags="content",
        )

        self._menu_screen = self._build_menu_screen()
        self._options_screen = self._build_options_screen()
        self._mode_screen = self._build_mode_screen()
        self._placement_screen = self._build_placement_screen()
        self._privacy_screen = self._build_privacy_screen()
        self._complete_screen = self._build_complete_screen()
        self._firing_screen = self._build_firing_screen()

        for screen in (self._menu_screen, self._options_screen, self._mode_screen):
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

    def _build_mode_screen(self) -> PaperCanvas:
        """Build the mode selection screen shown after pressing START."""
        screen = PaperCanvas(self._background)
        self._mode_title_item = screen.create_text(
            0, 0, text="SELECT MODE", anchor="center",
            fill=HEADER_FG, font=MENU_TITLE_FONT, tags="content",
        )
        self._mode_subtitle_item = screen.create_text(
            0, 0, text="Choose a game mode to start.", anchor="center",
            fill=MUTED_FG, font=MENU_SUBTITLE_FONT, tags="content",
        )

        for index, mode in enumerate(GAME_MODES):
            button = self._make_button(
                screen,
                mode["label"],
                command=lambda i=index: self._start_game_with_mode(i),
                font=(FONT_FAMILY, 14, "bold"),
                padx=28,
                pady=14,
            )
            button.place(relx=0.5, rely=0.44 + index * 0.14, anchor="center")

        back = self._make_button(
            screen,
            "Back",
            self._show_menu,
            secondary=True,
            font=(FONT_FAMILY, 12, "bold"),
            padx=22,
            pady=10,
        )
        back.place(relx=0.5, rely=0.80, anchor="center")
        screen.bind("<Configure>", self._on_mode_screen_configure, add="+")
        return screen

    def _on_mode_screen_configure(self, event: tk.Event) -> None:
        """Center mode selection title and subtitle."""
        width = max(event.width, 1)
        height = max(event.height, 1)
        cx = width / 2.0
        if getattr(self, "_mode_title_item", None) is not None:
            self._mode_screen.coords(self._mode_title_item, cx, height * 0.26)
        if getattr(self, "_mode_subtitle_item", None) is not None:
            self._mode_screen.coords(
                self._mode_subtitle_item, cx, height * 0.33
            )

    def _show_mode_screen(self) -> None:
        """Show mode selection screen."""
        self._show_screen(self._mode_screen)

    def _start_game_with_mode(self, mode_index: int) -> None:
        """Start a new match using the selected mode."""
        self._mode_index = mode_index
        if self._mode_button is not None:
            self._mode_button.configure(text=self._mode_label())
        self._update_options_rules()
        self._apply_player_names()
        self._session = self._new_session(self._player_names)
        self._rebuild_boards()
        self._place_header()
        self._restart()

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
        start.place(relx=0.5, rely=0.53, anchor="center", y=0)
        options.place(
            relx=0.5,
            rely=0.53,
            anchor="center",
            y=start_height + spacing,
        )
        exit_button.place(
            relx=0.5,
            rely=0.53,
            anchor="center",
            y=2 * (start_height + spacing),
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
                title_y + 56,
            )
        if self._menu_rule_item is not None:
            self._menu_screen.coords(
                self._menu_rule_item,
                center_x - 140,
                title_y + 90,
                center_x + 140,
                title_y + 90,
            )
        if self._menu_footer_item is not None:
            self._menu_screen.coords(
                self._menu_footer_item,
                center_x,
                height - 28,
            )
        self._menu_screen.tag_raise("content")

    def _build_options_screen(self) -> PaperCanvas:
        """Build the options screen with display, names and controls."""
        screen = PaperCanvas(self._background)
        self._options_title_item = screen.create_text(
            0,
            48,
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
            rely=0.17,
            anchor="center",
        )
        self._options_p1_label = screen.create_text(
            0,
            0,
            text="PLAYER 1:",
            anchor="e",
            fill=TEXT_FG,
            font=BODY_FONT,
            tags="content",
        )
        self._options_p2_label = screen.create_text(
            0,
            0,
            text="PLAYER 2:",
            anchor="e",
            fill=TEXT_FG,
            font=BODY_FONT,
            tags="content",
        )
        entry_style = {
            "bg": CARD_BG,
            "fg": HEADER_FG,
            "insertbackground": HEADER_FG,
            "font": BODY_FONT,
            "bd": 0,
            "highlightthickness": 2,
            "highlightbackground": GRID_LINE,
            "highlightcolor": HEADER_FG,
            "width": 16,
        }
        self._player1_entry = tk.Entry(
            screen,
            textvariable=self._player1_var,
            **entry_style,
        )
        self._player2_entry = tk.Entry(
            screen,
            textvariable=self._player2_var,
            **entry_style,
        )
        mode = self._current_mode()
        fleet = mode["fleet"]
        ship_count = sum(1 for s in fleet if not s.decoy)
        mine_count = sum(1 for s in fleet if s.decoy)
        line1 = f"Each player places {len(fleet)} pieces on a "
        line1 += f"{mode['board_size']} x {mode['board_size']} board."
        line3 = "Sink the entire enemy fleet to win."
        if mine_count:
            line3 = (
                f"Sink all {ship_count} enemy ships to win. "
                "Mines are decoys (HIT, no sink)."
            )
        rule_texts = (line1, "Players alternate shots.", line3)
        self._options_rule_lines = [
            screen.create_text(
                0,
                0,
                text=line,
                anchor="center",
                fill=TEXT_FG,
                font=BODY_FONT,
                tags="content",
            )
            for line in rule_texts
        ]
        control_texts = (
            "CONTROLS (READ-ONLY)",
            "R : Rotate ship",
            "Shift / Ctrl / 1-9 : Select ship",
            "Enter / Space : Next player / Ready",
            "F11 / Esc : Fullscreen / Exit",
        )
        self._options_control_lines = [
            screen.create_text(
                0,
                0,
                text=line,
                anchor="center",
                fill=HEADER_FG if idx == 0 else MUTED_FG,
                font=BODY_FONT if idx == 0 else SMALL_FONT,
                tags="content",
            )
            for idx, line in enumerate(control_texts)
        ]
        back = self._make_button(
            screen,
            "Back",
            self._leave_options,
            secondary=True,
        )
        back.place(relx=0.5, rely=0.90, anchor="center")
        screen.bind("<Configure>", self._on_options_configure, add="+")
        return screen

    def _on_options_configure(self, event: tk.Event) -> None:
        """Center the options title, names, rules and controls cleanly."""
        width = max(event.width, 1)
        height = max(event.height, 1)
        center_x = width / 2.0
        if self._options_title_item is not None:
            self._options_screen.coords(
                self._options_title_item,
                center_x,
                44,
            )
        names_y1 = height * 0.27
        names_y2 = names_y1 + 40
        if self._options_p1_label is not None:
            self._options_screen.coords(
                self._options_p1_label,
                center_x - 16,
                names_y1,
            )
        if self._options_p2_label is not None:
            self._options_screen.coords(
                self._options_p2_label,
                center_x - 16,
                names_y2,
            )
        if self._player1_entry is not None:
            self._player1_entry.place(
                x=center_x,
                y=names_y1,
                anchor="w",
            )
        if self._player2_entry is not None:
            self._player2_entry.place(
                x=center_x,
                y=names_y2,
                anchor="w",
            )
        rules_start_y = max(names_y2 + 52, height * 0.44)
        for idx, item in enumerate(self._options_rule_lines):
            self._options_screen.coords(
                item,
                center_x,
                rules_start_y + idx * 30,
            )
        controls_start_y = max(
            rules_start_y + len(self._options_rule_lines) * 30 + 32,
            height * 0.64,
        )
        for idx, item in enumerate(self._options_control_lines):
            extra = 12 if idx > 0 else 0
            self._options_screen.coords(
                item,
                center_x,
                controls_start_y + idx * 28 + extra,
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
            if not screen.winfo_exists():
                return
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
        self._orientation_button.configure(padx=8, pady=6)
        self._placement_menu_button = self._make_button(
            screen,
            "Main Menu",
            self._show_menu,
            secondary=True,
        )
        self._placement_menu_button.configure(padx=8, pady=6)
        self._hide_button = self._make_button(
            screen,
            "Next",
            self._hide_board,
        )
        self._place_hide_button()

        self._board_host = NoiseCanvas(
            screen,
            CARD_BG,
            NOISE_COLOR,
            texture="paper",
        )
        self._fleet_canvas = NoiseCanvas(
            screen,
            CARD_BG,
            NOISE_COLOR,
            texture="paper",
        )
        self._fleet_canvas.bind(
            "<Button-1>",
            self._on_fleet_list_click,
            add="+",
        )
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
        """Resize the board host, left fleet panel and placement buttons."""
        width = max(event.width, 1)
        height = max(event.height, 1)
        left_x = 18
        panel_width = FLEET_PANEL_WIDTH
        if self._fleet_canvas is not None:
            self._fleet_canvas.place(
                x=left_x,
                y=self._board_top,
                width=panel_width,
                height=max(height - self._board_top - 106, 1),
            )
            self._draw_fleet_list()
        board_x = left_x + panel_width + 12
        self._board_host.place(
            x=board_x,
            y=self._board_top,
            width=max(width - board_x - 18, 1),
            height=max(height - self._board_top - 16, 1),
        )
        self._place_hide_button()

    def _place_hide_button(self) -> None:
        """Position Rotate/Main Menu on the left and Next on top right."""
        if self._orientation_button is not None:
            self._orientation_button.place(
                x=18,
                rely=1.0,
                y=-58,
                anchor="sw",
            )
        if self._placement_menu_button is not None:
            self._placement_menu_button.place(
                x=18,
                rely=1.0,
                y=-18,
                anchor="sw",
            )
        if self._hide_button is None:
            return
        if self._hide_button_visible:
            self._hide_button.place(
                relx=1.0,
                x=-18,
                y=14,
                anchor="ne",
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
        start = self._make_button(
            screen,
            "Start firing",
            self._start_firing,
            font=(FONT_FAMILY, 14, "bold"),
            padx=30,
            pady=14,
        )
        start_height = start.winfo_reqheight()
        start.place(
            relx=0.5,
            rely=0.5,
            anchor="center",
            y=-34,
        )
        restart = self._make_button(
            screen,
            "Restart placement",
            self._restart,
            secondary=True,
            font=(FONT_FAMILY, 12, "bold"),
            padx=24,
            pady=10,
        )
        restart_height = restart.winfo_reqheight()
        restart.place(
            relx=0.5,
            rely=0.5,
            anchor="center",
            y=-34 + start_height + 14,
        )
        menu_button = self._make_button(
            screen,
            "Return to main menu",
            self._show_menu,
            font=(FONT_FAMILY, 12, "bold"),
            padx=24,
            pady=10,
        )
        menu_button.place(
            relx=0.5,
            rely=0.5,
            anchor="center",
            y=-34 + start_height + 14 + restart_height + 14,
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
            texture="paper",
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
            turn_text = f"Next: {firing.active_player}"
            label = last.target.to_algebraic(firing.board_size)
            if last.result is ShotResult.MISS:
                result_word = "MISS"
                detail = f"MISS at {label}!"
            elif last.result is ShotResult.SUNK:
                detail = f"SUNK a ship at {label}!"
            else:
                detail = f"HIT at {label}!"
            status_text = (
                f"{last.shooter}: {detail} "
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
                    f"{last.shooter} sank {loser}'s fleet at {label}!"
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
        font: Tuple = BUTTON_FONT,
        padx: int = 12,
        pady: int = 6,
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
            font=font,
            padx=padx,
            pady=pady,
            surface=surface,
        )

    def _show_screen(self, screen: PaperCanvas) -> None:
        """Raise the requested screen above the other stacked screens."""
        self._current_screen = screen
        tk.Misc.tkraise(screen)
        self.update_idletasks()
        self.focus_set()
        self.after_idle(self.focus_set)

    def _show_menu(self) -> None:
        """Hide the game header and raise the start menu."""
        self._close_winner_dialog()
        self._header.place_forget()
        self._show_screen(self._menu_screen)

    def _apply_player_names(self) -> None:
        """Validate player names from Options and rebind session maps."""
        raw_one = self._player1_var.get().strip() or "Player A"
        raw_two = self._player2_var.get().strip() or "Player B"
        if raw_one == raw_two:
            raw_two = f"{raw_two} 2"
        self._player1_var.set(raw_one)
        self._player2_var.set(raw_two)
        new_names = (raw_one, raw_two)
        if new_names != self._player_names:
            old_board_views = list(self._board_views.values())
            old_fire_views = list(self._fire_views.values())
            self._player_names = new_names
            self._board_views = dict(zip(new_names, old_board_views))
            self._fire_views = dict(zip(new_names, old_fire_views))
            self._session = self._new_session(self._player_names)

    def _leave_options(self) -> None:
        """Save player names and return to the start menu."""
        self._apply_player_names()
        self._show_menu()

    def _show_options(self) -> None:
        """Raise the options screen and refresh its toggle label."""
        self._update_fullscreen_button()
        self._show_screen(self._options_screen)

    def _start_game(self) -> None:
        """Open mode selection before starting a new match."""
        self._show_mode_screen()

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
        winner_shots = self._firing.shots_by_player(winner)
        loser_shots = self._firing.shots_by_player(loser)
        if self._firing.surrendered_by is not None:
            lines = (
                f"{self._firing.surrendered_by} surrendered.",
                f"Shots - {winner}: {winner_shots} | {loser}: {loser_shots}",
            )
        else:
            lines = (
                f"{winner} sank {loser}'s fleet.",
                f"Shots - {winner}: {winner_shots} | {loser}: {loser_shots}",
            )
        msg_y = 114
        for idx, line in enumerate(lines):
            paper.create_text(
                DIALOG_WIDTH / 2.0,
                msg_y + idx * 30,
                text=line,
                anchor="center",
                fill=TEXT_FG,
                font=STATUS_FONT,
                tags="content",
            )
        sub_y = msg_y + len(lines) * 30 + 18
        paper.create_text(
            DIALOG_WIDTH / 2.0,
            sub_y,
            text="The sea is yours - for now.",
            anchor="center",
            fill=MUTED_FG,
            font=SMALL_FONT,
            tags="content",
        )
        restart = self._make_button(
            paper,
            "Restart match",
            self._restart,
            font=(FONT_FAMILY, 13, "bold"),
            padx=28,
            pady=12,
        )
        restart.place(
            relx=0.5,
            rely=1.0,
            y=-92,
            anchor="center",
        )
        menu_button = self._make_button(
            paper,
            "Return to main menu",
            self._show_menu,
            secondary=True,
            font=(FONT_FAMILY, 12, "bold"),
            padx=24,
            pady=10,
        )
        menu_button.place(
            relx=0.5,
            rely=1.0,
            y=-28,
            anchor="center",
        )
        self._winner_restart_button = restart
        self._winner_quit_button = menu_button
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
        self._player_var.set(f"{player}: Place your fleet")
        self._cells_var.set("")
        active_view = self._board_views[player]
        active_view.render(self._session.board, show_ship=True)
        active_view.set_enabled(True)
        self._layout_active_board()
        self._draw_fleet_list()
        self._show_screen(self._placement_screen)

    def _draw_fleet_list(self) -> None:
        """Render the left-side fleet list with slanted black strike lines."""
        canvas = self._fleet_canvas
        if canvas is None:
            return
        canvas.delete("content")
        canvas.create_text(
            4,
            6,
            text="FLEET",
            anchor="nw",
            fill=HEADER_FG,
            font=PLAYER_FONT,
            tags="content",
        )
        player = self._session.active_player
        placed = self._session.placed_indices
        selected = self._session.selected_index
        row_height = 42
        start_y = 44
        panel_width = max(canvas.winfo_width(), FLEET_PANEL_WIDTH)
        for index, spec in enumerate(self._session.fleet):
            y_top = start_y + index * row_height
            y_mid = y_top + 16
            is_placed = index in placed
            is_selected = index == selected and not is_placed
            prefix = "> " if is_selected else "  "
            label = f"{prefix}{spec.name} ({spec.length})"
            color = MUTED_FG if is_placed else HEADER_FG
            text_id = canvas.create_text(
                4,
                y_mid,
                text=label,
                anchor="w",
                fill=color,
                font=CELL_FONT,
                tags=("content", f"fleet_{index}"),
            )
            if is_placed:
                bbox = canvas.bbox(text_id)
                if bbox is not None:
                    x1, y1, x2, y2 = bbox
                    pad_x = 4
                    key = (player, index)
                    if key not in self._strike_offsets:
                        self._strike_offsets[key] = (
                            self._strike_rng.randint(-5, 5),
                            self._strike_rng.randint(-5, 5),
                        )
                    dy1, dy2 = self._strike_offsets[key]
                    mid_y = (y1 + y2) / 2.0
                    canvas.create_line(
                        max(x1 - pad_x, 2),
                        mid_y + dy1,
                        min(x2 + pad_x, panel_width - 4),
                        mid_y + dy2,
                        fill=STRIKE_COLOR,
                        width=2,
                        tags="content",
                    )
        canvas.tag_raise("content")

    def _on_fleet_list_click(self, event: tk.Event) -> None:
        """Select an unplaced ship when clicked in the left-side list."""
        if self._session.phase is not PlacementPhase.PLACING:
            return
        index = (event.y - 44) // 42
        if 0 <= index < len(self._session.fleet):
            try:
                self._session.select_ship(index)
            except BattleshipError:
                return
            self._draw_fleet_list()
            if self._hover_coordinate is not None:
                self._show_hover_preview(self._hover_coordinate)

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
        placed_index = None
        for idx in range(len(self._session.fleet)):
            if idx in self._session.placed_indices and (
                self._session.active_player,
                idx,
            ) not in self._strike_offsets:
                placed_index = idx
                break
        if placed_index is not None:
            key = (self._session.active_player, placed_index)
            self._strike_offsets[key] = (
                self._strike_rng.randint(-5, 5),
                self._strike_rng.randint(-5, 5),
            )
        active_view = self._active_view()
        active_view.clear_preview()
        active_view.render(self._session.board, show_ship=True)
        self._cells_var.set(self._format_cells(ship.cells))
        self._draw_fleet_list()
        if self._session.phase is PlacementPhase.PLACED:
            active_view.set_enabled(False)
            if self._orientation_button is not None:
                self._orientation_button.configure(state=tk.DISABLED)
            if self._hide_button is not None:
                self._hide_button.configure(text="Next")
                self._hide_button_visible = True
                self._place_hide_button()

    def _update_orientation_button(self) -> None:
        """Keep the Rotate button label clean without orientation suffix."""
        if self._orientation_button is None:
            return
        self._orientation_button.configure(text="Rotate [R]")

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

    def _editing_text_input(self) -> bool:
        """Return whether focus is inside an options text Entry widget."""
        try:
            focused = self.focus_get()
        except tk.TclError:
            return False
        return (
            self._current_screen is self._options_screen
            and focused in (self._player1_entry, self._player2_entry)
        )

    def _handle_rotate_key(self, _event: tk.Event) -> None:
        """Rotate the ship when R is pressed on the placement screen."""
        if (
            self._editing_text_input()
            or self._current_screen is not self._placement_screen
        ):
            return
        self._toggle_orientation()

    def _handle_enter_key(self, _event: tk.Event) -> None:
        """Advance handoff and transition screens when Enter/Space is pressed."""
        if self._winner_dialog is not None or self._editing_text_input():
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

    def _select_ship_index(self, index: int) -> None:
        """Select an unplaced ship by index and refresh UI."""
        if (
            self._editing_text_input()
            or self._current_screen is not self._placement_screen
            or self._session.phase is not PlacementPhase.PLACING
        ):
            return
        try:
            self._session.select_ship(index)
        except BattleshipError:
            return
        self._draw_fleet_list()
        if self._hover_coordinate is not None:
            self._show_hover_preview(self._hover_coordinate)

    def _cycle_ship(self, delta: int) -> None:
        """Move selection to the previous (-1) or next (+1) unplaced ship."""
        if (
            self._editing_text_input()
            or self._current_screen is not self._placement_screen
            or self._session.phase is not PlacementPhase.PLACING
        ):
            return
        unplaced = [
            idx
            for idx in range(len(self._session.fleet))
            if idx not in self._session.placed_indices
        ]
        if not unplaced:
            return
        current = self._session.selected_index
        if current in unplaced:
            pos = unplaced.index(current)
            target = unplaced[(pos + delta) % len(unplaced)]
        else:
            target = unplaced[0]
        self._select_ship_index(target)

    def _handle_prev_ship_key(self, _event: tk.Event) -> None:
        """Select the previous unplaced ship when Shift is pressed."""
        self._cycle_ship(-1)

    def _handle_next_ship_key(self, _event: tk.Event) -> None:
        """Select the next unplaced ship when Control is pressed."""
        self._cycle_ship(1)

    def _handle_number_ship_key(self, index: int) -> None:
        """Select ship 1-5 when its number key is pressed."""
        self._select_ship_index(index)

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
        self._strike_offsets.clear()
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
