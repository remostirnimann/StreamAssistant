"""Simulated Elgato Stream Deck Network Dock with a Stream Deck (MK.2, + or + XL) attached.

Speaks the same Cora/TCP protocol as the real dock, so the integration (or
scripts/live_test.py) can be tested without hardware.

    .venv\\Scripts\\python.exe scripts\\fake_dock.py [--host 0.0.0.0] [--port 5343]
        [--child-port 20002] [--deck mk2|plus|plus_xl] [--out fake_dock_out] [--mdns]

Interactive commands (stdin):  p <key>   press and release key (0-based)
                               h <key> <seconds>   hold key
                               t <dial> <detents>  turn a dial (negative: left)
                               d <dial>  push and release a dial
                               s <x>     tap the touch strip
                               deck <model>        plug in another deck
                               q         quit
Received key images are saved to --out (key_<n>.jpg) plus sheet.png, an upright
view of the whole deck with its touch strip. --mdns announces the dock like a real one (_elg._tcp),
so Home Assistant will discover it: only use it on purpose.

Also importable: FakeDock is used by scripts/selftest_transport.py.
"""

from __future__ import annotations

import argparse
import asyncio
from dataclasses import dataclass
import io
import logging
from pathlib import Path
import struct
import sys
import threading

from PIL import Image

_LOGGER = logging.getLogger("fake_dock")

CORA_MAGIC = bytes((0x43, 0x93, 0x8A, 0x41))
HEADER = struct.Struct("<4sHBxII")
FLAG_VERBATIM = 0x8000
FLAG_ACK_NAK = 0x0200
OP_WRITE, OP_SEND_REPORT, OP_GET_REPORT = 0x00, 0x01, 0x02

DOCK_SERIAL = "FAKEDOCK000001"
DOCK_FIRMWARE = "1.01.013"
DOCK_MAC = "02:00:00:5a:00:01"
DECK_SERIAL = "FAKEDECK000001"
DECK_FIRMWARE = "1.02.000"
ELGATO_VID = 0x0FD9
MK2_PID = 0x0080
KEEPALIVE_INTERVAL = 1.0


@dataclass(frozen=True)
class SimulatedDeck:
    """The deck on the dock, described on its own so that mistakes in the client show."""

    product_id: int
    serial: str
    cols: int
    rows: int
    key_size: int
    # Counter-clockwise turn (as PIL counts) that makes the received images upright again
    upright: int
    dials: int = 0
    strip: tuple[int, int] = (0, 0)
    firmware: str = DECK_FIRMWARE

    @property
    def keys(self) -> int:
        return self.cols * self.rows


DECKS = {
    "mk2": SimulatedDeck(MK2_PID, DECK_SERIAL, 5, 3, 72, 180),
    "plus": SimulatedDeck(0x0084, "FAKEPLUS000001", 4, 2, 120, 0, 4, (800, 100), "2.0.3.9\0"),
    # Its panel is mounted sideways: images arrive turned counter-clockwise
    "plus_xl": SimulatedDeck(0x00C6, "FAKEPLUSXL0001", 9, 4, 112, 270, 6, (1200, 100)),
}


def _message(flags: int, op: int, message_id: int, payload: bytes) -> bytes:
    return HEADER.pack(CORA_MAGIC, flags, op, message_id, len(payload)) + payload


class _Connection:
    """One client connection to the dock port or the deck port."""

    def __init__(self, dock: FakeDock, reader: asyncio.StreamReader, writer: asyncio.StreamWriter, child: bool) -> None:
        self.dock = dock
        self.reader = reader
        self.writer = writer
        self.child = child
        self.name = "deck" if child else "dock"

    def send(self, flags: int, op: int, message_id: int, payload: bytes) -> None:
        self.writer.write(_message(flags, op, message_id, payload))

    async def run(self) -> None:
        keepalive = asyncio.create_task(self._keepalive())
        buffer = bytearray()
        try:
            while data := await self.reader.read(65536):
                buffer += data
                while True:
                    start = buffer.find(CORA_MAGIC)
                    if start == -1:
                        del buffer[:-4]
                        break
                    del buffer[:start]
                    if len(buffer) < HEADER.size:
                        break
                    _, flags, op, message_id, length = HEADER.unpack_from(buffer)
                    if len(buffer) < HEADER.size + length:
                        break
                    payload = bytes(buffer[HEADER.size : HEADER.size + length])
                    del buffer[: HEADER.size + length]
                    self._handle(flags, op, message_id, payload)
                await self.writer.drain()
        except (ConnectionError, OSError):
            pass
        finally:
            keepalive.cancel()
            self.writer.close()
            self.dock.connections.discard(self)
            _LOGGER.info("%s client disconnected", self.name)

    async def _keepalive(self) -> None:
        counter = 0
        while True:
            payload = bytearray(32)
            payload[0], payload[1], payload[5] = 0x01, 0x0A, counter & 0xFF
            self.send(0, OP_WRITE, counter, bytes(payload))
            counter += 1
            await asyncio.sleep(KEEPALIVE_INTERVAL)

    def _handle(self, flags: int, op: int, message_id: int, payload: bytes) -> None:
        if flags & FLAG_ACK_NAK:
            return  # keepalive acknowledged
        if op == OP_GET_REPORT:
            self._get_report(flags, message_id, payload)
        elif op == OP_SEND_REPORT:
            self.dock.feature_report(payload)
        elif op == OP_WRITE:
            self.dock.output_report(payload)

    def _get_report(self, flags: int, message_id: int, payload: bytes) -> None:
        if not self.child and payload[:1] == b"\x03":
            command = payload[1]
            reply = bytearray(128 if command == 0x1C else 32)
            if command == 0x80:
                reply[0], reply[1] = 0x03, 0x80
                reply[12:14] = ELGATO_VID.to_bytes(2, "little")
                reply[14:16] = (0xFFFF).to_bytes(2, "little")
            elif command == 0x83:
                reply[0], reply[1] = 0x03, 0x83
                reply[8:16] = DOCK_FIRMWARE.encode()
            elif command == 0x84:
                reply[0], reply[1], reply[3] = 0x03, 0x84, len(DOCK_SERIAL)
                reply[4 : 4 + len(DOCK_SERIAL)] = DOCK_SERIAL.encode()
            elif command == 0x1C:
                reply[0], reply[1] = 0x01, 0x0B
                if self.dock.deck_attached:
                    reply[4] = 0x02
                    reply[26:28] = ELGATO_VID.to_bytes(2, "little")
                    reply[28:30] = self.dock.deck.product_id.to_bytes(2, "little")
                    reply[94 : 94 + len(self.dock.deck.serial)] = self.dock.deck.serial.encode()
                    reply[126:128] = self.dock.child_port.to_bytes(2, "little")
            else:
                _LOGGER.info("dock: unknown report %#04x", command)
                return
            self.send(0, OP_GET_REPORT, message_id, bytes(reply))
        elif self.child and payload:
            command = payload[0]
            if command == 0x05:
                firmware = self.dock.deck.firmware.encode()
                reply = bytearray(32)
                reply[0], reply[1] = 0x05, 4 + len(firmware)
                reply[6 : 6 + len(firmware)] = firmware
                self.send(FLAG_VERBATIM, OP_GET_REPORT, message_id, bytes(reply))
            else:
                _LOGGER.info("deck: unknown report %#04x", command)


class FakeDock:
    """The simulated dock: two TCP servers plus the state of the simulated deck."""

    def __init__(
        self,
        host: str = "127.0.0.1",
        port: int = 5343,
        child_port: int = 20002,
        out: Path | None = None,
        deck: SimulatedDeck = DECKS["mk2"],
    ) -> None:
        self.host = host
        self.port = port
        self.child_port = child_port
        self.out = out
        self.deck = deck
        self.deck_attached = True
        self.brightness: int | None = None
        self.resets = 0
        self.images: dict[int, bytes] = {}
        # Touch strip images by area (x, y, width, height)
        self.strip_images: dict[tuple[int, int, int, int], bytes] = {}
        self.connections: set[_Connection] = set()
        self._parts: dict[int | tuple[int, ...], bytearray] = {}
        self._servers: list[asyncio.base_events.Server] = []

    async def start(self) -> None:
        """Start listening on the dock and deck ports."""
        dock = await asyncio.start_server(lambda r, w: self._accept(r, w, child=False), self.host, self.port)
        deck = await asyncio.start_server(lambda r, w: self._accept(r, w, child=True), self.host, self.child_port)
        self._servers = [dock, deck]
        # Port 0 means "pick a free one" (used by the self test)
        self.port = dock.sockets[0].getsockname()[1]
        self.child_port = deck.sockets[0].getsockname()[1]
        _LOGGER.info("fake dock on %s:%s, deck on port %s", self.host, self.port, self.child_port)

    async def stop(self) -> None:
        """Close servers and connections."""
        for conn in list(self.connections):
            conn.writer.close()
        for server in self._servers:
            server.close()
            try:
                # Since Python 3.12 this also waits for open client connections
                async with asyncio.timeout(2):
                    await server.wait_closed()
            except TimeoutError:
                _LOGGER.info("clients still connected while stopping")

    async def _accept(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter, *, child: bool) -> None:
        conn = _Connection(self, reader, writer, child)
        self.connections.add(conn)
        _LOGGER.info("%s client connected", conn.name)
        await conn.run()

    def _deck_connections(self) -> list[_Connection]:
        return [c for c in self.connections if c.child]

    # Reports from the client

    def feature_report(self, payload: bytes) -> None:
        if payload[:2] == b"\x03\x08":
            self.brightness = payload[2]
            _LOGGER.info("brightness %s %%", self.brightness)
        elif payload[:2] == b"\x03\x02":
            self.resets += 1
            _LOGGER.info("reset to logo")

    def output_report(self, payload: bytes) -> None:
        def word(offset: int) -> int:
            return int.from_bytes(payload[offset : offset + 2], "little")

        if payload[:2] == b"\x02\x07":
            key, last = payload[2], payload[3]
            if (image := self._collect(key, word(6), payload[8 : 8 + word(4)], bool(last))) is not None:
                self.images[key] = image
                self._save()
        elif payload[:2] == b"\x02\x0c" and self.deck.dials:
            area = (word(2), word(4), word(6), word(8))
            if (image := self._collect(area, word(11), payload[16 : 16 + word(13)], bool(payload[10]))) is not None:
                self.strip_images[area] = image
                self._save()

    def _collect(self, slot: int | tuple[int, ...], part: int, data: bytes, last: bool) -> bytes | None:
        """Add a part of an image; the whole image after the last one."""
        if part == 0:
            self._parts[slot] = bytearray()
        self._parts.setdefault(slot, bytearray()).extend(data)
        return bytes(self._parts.pop(slot)) if last else None

    def upright(self, jpeg: bytes) -> Image.Image:
        """An image as someone in front of the deck sees it."""
        with Image.open(io.BytesIO(jpeg)) as tile:
            return tile.convert("RGB").rotate(self.deck.upright, expand=True)

    def sheet(self) -> Image.Image:
        """The whole deck, seen from the front."""
        deck, step = self.deck, self.deck.key_size + 8
        width = max(deck.cols * step + 8, deck.strip[0] + 16)
        left = (width - deck.cols * step + 8) // 2
        sheet = Image.new("RGB", (width, deck.rows * step + 8 + deck.strip[1] + 8), (23, 24, 26))
        for index, jpeg in self.images.items():
            row, col = divmod(index, deck.cols)
            sheet.paste(self.upright(jpeg), (left + col * step, 8 + row * step))
        for (x, y, _, _), jpeg in self.strip_images.items():
            sheet.paste(self.upright(jpeg), ((width - deck.strip[0]) // 2 + x, deck.rows * step + 8 + y))
        return sheet

    def _save(self) -> None:
        if not self.out:
            return
        self.out.mkdir(parents=True, exist_ok=True)
        for key, jpeg in self.images.items():
            (self.out / f"key_{key}.jpg").write_bytes(jpeg)
        self.sheet().save(self.out / "sheet.png")

    # Simulated user input

    def set_key(self, index: int, pressed: bool) -> None:
        """Send a key state report (only this key changes)."""
        states = bytearray(self.deck.keys)
        if pressed:
            states[index] = 1
        self._input(0x00, bytes(states))
        _LOGGER.info("key %s %s", index, "down" if pressed else "up")

    def _input(self, kind: int, data: bytes) -> None:
        """Send an input report: report id, type, length, data."""
        for conn in self._deck_connections():
            conn.send(FLAG_VERBATIM, OP_WRITE, 0, bytes([0x01, kind]) + len(data).to_bytes(2, "little") + data)

    def turn(self, dial: int, detents: int) -> None:
        """Turn a dial; negative detents turn it left."""
        values = [detents if index == dial else 0 for index in range(self.deck.dials)]
        self._input(0x03, b"\x01" + struct.pack(f"{self.deck.dials}b", *values))

    def push_dial(self, dial: int, pressed: bool) -> None:
        """Push or release a dial."""
        self._input(0x03, b"\x00" + bytes(int(pressed and index == dial) for index in range(self.deck.dials)))

    def touch(self, kind: int, x: int, y: int, x2: int = 0, y2: int = 0) -> None:
        """Touch the strip: 1 tap, 2 hold, 3 swipe (to x2, y2)."""
        self._input(0x02, struct.pack("<BBHHHH", kind, 0, x, y, x2, y2))

    async def press(self, index: int, hold: float = 0.1) -> None:
        """Press and release a key."""
        self.set_key(index, True)
        await asyncio.sleep(hold)
        self.set_key(index, False)

    def plug(self, deck: SimulatedDeck) -> None:
        """Take the deck off the dock and put another one on."""
        self.set_attached(False)
        self.deck = deck
        self.images.clear()
        self.strip_images.clear()
        self.set_attached(True)

    def set_attached(self, attached: bool) -> None:
        """Plug the deck in or out: the dock announces it, an unplugged deck drops its connection."""
        self.deck_attached = attached
        for conn in [c for c in self.connections if not c.child]:
            # Unsolicited "device 2 info", like the real dock on hot-plug
            conn.send(0, OP_GET_REPORT, 0, bytes([0x01, 0x0B]) + bytes(126))
        if not attached:
            for conn in self._deck_connections():
                conn.writer.close()


async def _announce(dock: FakeDock):  # pragma: no cover - manual use only
    import socket

    from zeroconf import IPVersion, ServiceInfo
    from zeroconf.asyncio import AsyncZeroconf

    address = socket.gethostbyname(socket.gethostname()) if dock.host in ("0.0.0.0", "") else dock.host
    info = ServiceInfo(
        "_elg._tcp.local.",
        f"Fake Stream Deck Network Dock {DOCK_SERIAL[-4:]}._elg._tcp.local.",
        addresses=[socket.inet_aton(address)],
        port=dock.port,
        properties={"dt": "215", "sn": DOCK_SERIAL, "id": DOCK_MAC.upper(), "fw": DOCK_FIRMWARE, "mf": "Elgato"},
    )
    zc = AsyncZeroconf(ip_version=IPVersion.V4Only)
    await zc.async_register_service(info)
    _LOGGER.info("announced via mDNS at %s:%s", address, dock.port)
    return zc


async def _main(args: argparse.Namespace) -> None:  # pragma: no cover - manual use only
    dock = FakeDock(args.host, args.port, args.child_port, Path(args.out), DECKS[args.deck])
    await dock.start()
    zc = await _announce(dock) if args.mdns else None
    loop = asyncio.get_running_loop()
    stop = asyncio.Event()

    def _stdin() -> None:
        for line in sys.stdin:
            parts = line.split()
            if not parts:
                continue
            if parts[0] == "q":
                loop.call_soon_threadsafe(stop.set)
                return
            if parts[0] in ("p", "h") and len(parts) >= 2:
                hold = float(parts[2]) if parts[0] == "h" and len(parts) > 2 else 0.1
                asyncio.run_coroutine_threadsafe(dock.press(int(parts[1]), hold), loop)
            elif parts[0] == "t" and len(parts) == 3:
                loop.call_soon_threadsafe(dock.turn, int(parts[1]), int(parts[2]))
            elif parts[0] == "d" and len(parts) == 2:
                loop.call_soon_threadsafe(dock.push_dial, int(parts[1]), True)
                loop.call_soon_threadsafe(dock.push_dial, int(parts[1]), False)
            elif parts[0] == "s" and len(parts) == 2:
                loop.call_soon_threadsafe(dock.touch, 1, int(parts[1]), 50)
            elif parts[0] == "deck" and len(parts) == 2 and parts[1] in DECKS:
                loop.call_soon_threadsafe(dock.plug, DECKS[parts[1]])
        loop.call_soon_threadsafe(stop.set)

    threading.Thread(target=_stdin, daemon=True).start()
    print("commands: p <key> | h <key> <s> | t <dial> <detents> | d <dial> | s <x> | deck <model> | q", flush=True)
    await stop.wait()
    if zc:
        await zc.async_close()
    await dock.stop()


if __name__ == "__main__":  # pragma: no cover
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=5343)
    parser.add_argument("--child-port", type=int, default=20002)
    parser.add_argument("--deck", choices=sorted(DECKS), default="mk2")
    parser.add_argument("--out", default="fake_dock_out")
    parser.add_argument("--mdns", action="store_true")
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")
    asyncio.run(_main(parser.parse_args()))
