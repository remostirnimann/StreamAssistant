"""Stream Deck model definitions (devices that can sit on a Network Dock)."""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass
import struct

ELGATO_VENDOR_ID = 0x0FD9
NETWORK_DOCK_PRODUCT_ID = 0xFFFF
# mDNS TXT "dt" value the Network Dock advertises
NETWORK_DOCK_DEVICE_TYPE = 215

# Output reports with images: always this size, the image after a header
PACKET_SIZE = 1024
KEY_HEADER_SIZE = 8
TOUCH_HEADER_SIZE = 16


@dataclass(frozen=True, slots=True)
class DeckModel:
    """Static properties of a Stream Deck model."""

    name: str
    product_ids: tuple[int, ...]
    cols: int
    rows: int
    key_size: int
    # Offset of the first key state in a button input report
    key_data_offset: int = 3
    tested: bool = False
    # Rotary encoders, left to right
    dials: int = 0
    # Touch strip in pixels; 0 when there is none
    touch_width: int = 0
    touch_height: int = 0
    # Stable id used by templates (planned decks without hardware)
    model_id: str = ""

    @property
    def key_count(self) -> int:
        """Return the number of LCD keys."""
        return self.cols * self.rows

    def build_image_reports(self, key: int, jpeg: bytes) -> list[bytes]:
        """Split a JPEG into Gen2 'set key image' output reports."""
        return [
            _packet(struct.pack("<BBBBHH", 0x02, 0x07, key, last, len(chunk), part), chunk)
            for part, last, chunk in _chunks(jpeg, KEY_HEADER_SIZE)
        ]

    def build_touch_reports(self, x: int, y: int, width: int, height: int, jpeg: bytes) -> list[bytes]:
        """Split a JPEG into output reports for an area of the touch strip.

        The area is given as seen from the front, also where the image itself is turned (+ XL).
        """
        return [
            _packet(struct.pack("<BBHHHHBHHx", 0x02, 0x0C, x, y, width, height, last, part, len(chunk)), chunk)
            for part, last, chunk in _chunks(jpeg, TOUCH_HEADER_SIZE)
        ]


def _chunks(jpeg: bytes, header_size: int) -> Iterator[tuple[int, bool, bytes]]:
    """Parts of an image that fit into one report each: (number, is the last one, data)."""
    size = PACKET_SIZE - header_size
    count = max(1, -(-len(jpeg) // size))
    for part in range(count):
        yield part, part == count - 1, jpeg[part * size : (part + 1) * size]


def _packet(header: bytes, chunk: bytes) -> bytes:
    return (header + chunk).ljust(PACKET_SIZE, b"\x00")


MODELS: tuple[DeckModel, ...] = (
    DeckModel("Stream Deck MK.2", (0x0080, 0x00A5, 0x00B9), 5, 3, 72, tested=True, model_id="mk2"),
    DeckModel("Stream Deck Original v2", (0x006D,), 5, 3, 72, model_id="original_v2"),
    DeckModel("Stream Deck XL", (0x006C, 0x008F), 8, 4, 96, model_id="xl"),
    DeckModel("Stream Deck +", (0x0084,), 4, 2, 120, dials=4, touch_width=800, touch_height=100, model_id="plus"),
    DeckModel(
        "Stream Deck + XL", (0x00C6,), 9, 4, 112, dials=6, touch_width=1200, touch_height=100, model_id="plus_xl"
    ),
)


def find_model(product_id: int) -> DeckModel | None:
    """Return the model for a USB product id, if supported."""
    for model in MODELS:
        if product_id in model.product_ids:
            return model
    return None


def find_model_by_id(model_id: str) -> DeckModel | None:
    """Return the model for a model id (see DeckModel.model_id)."""
    return next((model for model in MODELS if model.model_id == model_id), None)


def brightness_report(percent: int) -> bytes:
    """Gen2 feature report that sets the panel brightness."""
    report = bytearray(32)
    report[0] = 0x03
    report[1] = 0x08
    report[2] = max(0, min(100, percent))
    return bytes(report)


def reset_report() -> bytes:
    """Gen2 feature report that shows the Elgato logo again."""
    report = bytearray(32)
    report[0] = 0x03
    report[1] = 0x02
    return bytes(report)
