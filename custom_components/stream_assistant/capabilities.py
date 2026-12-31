"""What a deck can do, independent of manufacturer and transport.

Layout, rendering, templates and the editor work only with these
capabilities. A transport (Elgato Network Dock, virtual panel, bridge)
maps its hardware to a capability profile.
"""

from __future__ import annotations

from dataclasses import dataclass
import re

IMAGE_JPEG = "jpeg"

# A dial's part of the touch strip of decks without a known strip size (templates, free grids)
SEGMENT_WIDTH = 200
STRIP_HEIGHT = 100


@dataclass(frozen=True, slots=True)
class DeckCapabilities:
    """Grid and key display of a deck, plus dials and the touch strip above them."""

    model_id: str
    name: str
    cols: int
    rows: int
    # Square key images, edge length in pixels; 0 for keys without a display (pedals)
    key_size: int
    image_format: str = IMAGE_JPEG
    # Degrees key and strip images must be rotated clockwise before they are sent: the panel is
    # mounted upside down (180) or sideways (270, Stream Deck + XL)
    rotation: int = 0
    # Rotary encoders, left to right; each owns an equal part of the touch strip
    dials: int = 0
    # Touch strip in pixels; 0 when there is none
    touch_width: int = 0
    touch_height: int = 0
    # LEDs in a ring around each dial (Stream Deck Studio); 0 when there are none
    dial_ring: int = 0
    # Lit buttons outside the grid: previous and next page (Stream Deck Neo)
    buttons: int = 0
    # A small display without touch, showing the page name (Stream Deck Neo)
    screen_width: int = 0
    screen_height: int = 0
    # An NFC reader: reads become Home Assistant tag scans (Stream Deck Studio)
    nfc: bool = False

    @property
    def key_count(self) -> int:
        """Return the number of keys."""
        return self.cols * self.rows

    @property
    def has_display(self) -> bool:
        """Return True when the keys show images (False for pedals)."""
        return self.key_size > 0

    @property
    def has_touch(self) -> bool:
        """Return True when there is a touch strip to draw on."""
        return self.touch_width > 0 and self.touch_height > 0

    @property
    def has_screen(self) -> bool:
        """Return True when there is a screen besides the keys."""
        return self.screen_width > 0 and self.screen_height > 0

    @property
    def segment_width(self) -> int:
        """Width of one dial's part of the touch strip."""
        return self.touch_width // self.dials if self.dials and self.has_touch else 0

    def segment(self, x: int) -> int | None:
        """The dial whose part of the touch strip contains x."""
        if not self.segment_width:
            return None
        return min(self.dials - 1, max(0, x // self.segment_width))


# Known profiles; also what templates (planned decks) can be created for
CATALOG: tuple[DeckCapabilities, ...] = (
    DeckCapabilities("mk2", "Stream Deck MK.2", 5, 3, 72, rotation=180),
    DeckCapabilities("original_v2", "Stream Deck Original v2", 5, 3, 72, rotation=180),
    DeckCapabilities("xl", "Stream Deck XL", 8, 4, 96, rotation=180),
    DeckCapabilities("plus", "Stream Deck +", 4, 2, 120, dials=4, touch_width=800, touch_height=100),
    DeckCapabilities(
        "plus_xl", "Stream Deck + XL", 9, 4, 112, rotation=270, dials=6, touch_width=1200, touch_height=100
    ),
    DeckCapabilities("neo", "Stream Deck Neo", 4, 2, 96, rotation=180, buttons=2, screen_width=248, screen_height=58),
    DeckCapabilities("studio", "Stream Deck Studio", 16, 2, 112, dials=2, dial_ring=24, nfc=True),
)


# Free grids (virtual panels, templates for them): any size within these limits
MAX_COLS = 16
MAX_ROWS = 8
MAX_DIALS = 8
# Virtual panels are shown on tablets and phones, render sharp enough for high-DPI screens
GRID_KEY_SIZE = 144
_GRID_ID = re.compile(r"grid_(\d+)x(\d+)(?:_d(\d+))?")


def grid_id(cols: int, rows: int, dials: int = 0) -> str:
    """Model id of a free grid: "grid_5x3", with dials "grid_4x2_d4"."""
    return f"grid_{cols}x{rows}" + (f"_d{dials}" if dials else "")


def grid_capabilities(cols: int, rows: int, dials: int = 0) -> DeckCapabilities:
    """Profile of a free grid, e.g. a virtual panel with 4 columns and 2 rows.

    With dials, a touch strip of SEGMENT_WIDTH × STRIP_HEIGHT per dial is assumed.
    """
    if not (1 <= cols <= MAX_COLS and 1 <= rows <= MAX_ROWS and 0 <= dials <= MAX_DIALS):
        raise ValueError(f"Grid {cols}x{rows} with {dials} dials outside 1-{MAX_COLS} x 1-{MAX_ROWS}, 0-{MAX_DIALS}")
    name = f"{cols} × {rows}" + (f" + {dials}" if dials else "")
    return DeckCapabilities(
        grid_id(cols, rows, dials),
        name,
        cols,
        rows,
        GRID_KEY_SIZE,
        dials=dials,
        touch_width=dials * SEGMENT_WIDTH,
        touch_height=STRIP_HEIGHT if dials else 0,
    )


def find_capabilities(model_id: str | None) -> DeckCapabilities | None:
    """Return a profile by id: a known model or a free grid ("grid_5x3", "grid_4x2_d4")."""
    if model_id and (match := _GRID_ID.fullmatch(model_id)):
        try:
            return grid_capabilities(int(match[1]), int(match[2]), int(match[3] or 0))
        except ValueError:
            return None
    return next((caps for caps in CATALOG if caps.model_id == model_id), None)
