"""Stream Deck + and + XL on the Network Dock: strip images, dials, touch, and changing decks."""

from __future__ import annotations

import asyncio
import dataclasses
from datetime import timedelta
import io
from typing import Any

from homeassistant.core import HomeAssistant
from homeassistant.util import dt as dt_util
from PIL import Image, ImageChops
import pytest
from pytest_homeassistant_custom_component.common import async_fire_time_changed, async_mock_service

from custom_components.stream_assistant.capabilities import find_capabilities
from custom_components.stream_assistant.device import StreamAssistantDevice
from custom_components.stream_assistant.layout import empty_layout, validate_layout
from custom_components.stream_assistant.protocol import CoraError, DockClient
from custom_components.stream_assistant.protocol.bridge import TouchEvent
from custom_components.stream_assistant.protocol.models import MODELS, find_model
from custom_components.stream_assistant.render import KeyVisual, render_key, render_preview, render_segment
from custom_components.stream_assistant.transport import NetworkDockTransport, TransportError

from .common import DECKS, DOCK_PORT, FakeDock, SetupEntry, dock_entry, entity_id, wait_for

VISUAL = KeyVisual(title="Licht", subtitle="An", icon="lightbulb", background="#2f6fb0", level=0.25)


def _worst(got: Image.Image, want: bytes) -> int:
    """Largest difference of two images, blurred so that JPEG artefacts do not count."""
    with Image.open(io.BytesIO(want)) as image:
        upright = image.convert("RGB")
    assert got.size == upright.size
    small = (got.width // 8, got.height // 8)
    diff = ImageChops.difference(got.resize(small), upright.resize(small))
    return max(high for _, high in diff.getextrema())


def test_dock_models_match_the_capability_profiles() -> None:
    for model in MODELS:
        caps = find_capabilities(model.model_id)
        assert caps is not None
        for field in ("name", "cols", "rows", "key_size", "dials", "touch_width", "touch_height"):
            assert getattr(model, field) == getattr(caps, field), (model.name, field)


def test_touch_reports() -> None:
    plus = find_model(0x0084)
    assert plus is not None
    jpeg = bytes(range(256)) * 5
    reports = plus.build_touch_reports(600, 0, 200, 100, jpeg)
    assert [len(report) for report in reports] == [1024, 1024]
    assert reports[0][:16].hex() == "020c" + "5802" + "0000" + "c800" + "6400" + "00" + "0000" + "f003" + "00"
    assert reports[1][:16].hex() == "020c" + "5802" + "0000" + "c800" + "6400" + "01" + "0100" + "1001" + "00"
    assert reports[0][16:] + reports[1][16 : 16 + 272] == jpeg
    # An image that fills its packets exactly gets no empty one after it
    assert [report[3] for report in plus.build_image_reports(0, bytes(2 * 1016))] == [0, 1]


@pytest.mark.parametrize("deck", ["mk2", "plus", "plus_xl"])
def test_images_are_upright_on_the_deck(deck: str) -> None:
    caps = find_capabilities(deck)
    assert caps is not None
    dock = FakeDock(deck=DECKS[deck])
    assert _worst(dock.upright(render_key(caps, VISUAL)), render_preview(caps.key_size, VISUAL)) < 40
    if caps.has_touch:
        size = (caps.segment_width, caps.touch_height)
        turned = render_segment(*size, VISUAL, caps.rotation)
        assert _worst(dock.upright(turned), render_segment(*size, VISUAL)) < 40


def test_xl_images_arrive_turned_counter_clockwise() -> None:
    caps = find_capabilities("plus_xl")
    assert caps is not None
    with (
        Image.open(io.BytesIO(render_segment(200, 100, VISUAL))) as upright,
        Image.open(io.BytesIO(render_segment(200, 100, VISUAL, caps.rotation))) as sent,
    ):
        assert sent.size == (100, 200)
        # As in the reference implementation: the top right corner is sent first
        turned = upright.convert("RGB").transpose(Image.Transpose.ROTATE_90)
        diff = ImageChops.difference(turned.resize((12, 25)), sent.convert("RGB").resize((12, 25)))
        assert max(high for _, high in diff.getextrema()) < 40


async def test_client_reports_dials_and_touch(fake_dock: FakeDock) -> None:
    fake_dock.deck = DECKS["plus"]
    client = DockClient("127.0.0.1", DOCK_PORT)
    events: list[Any] = []
    client.on_key = lambda index, pressed: events.append(("key", index, pressed))
    client.start()
    await wait_for(lambda: client.deck_connected)
    # The real deck ends its version with a NUL
    assert client.deck is not None and client.deck.firmware == "2.0.3.9"
    # Nobody listens yet: nothing happens
    fake_dock.turn(0, 1)
    fake_dock.push_dial(0, True)
    fake_dock.push_dial(0, False)
    fake_dock.touch(1, 1, 1)
    fake_dock.set_key(7, True)
    await wait_for(lambda: events == [("key", 7, True)])

    client.on_dial = lambda index, delta: events.append(("turn", index, delta))
    client.on_dial_press = lambda index, pressed: events.append(("push", index, pressed))
    client.on_touch = events.append
    events.clear()
    fake_dock.turn(1, -3)
    fake_dock.turn(3, 2)
    fake_dock.push_dial(2, True)
    fake_dock.push_dial(2, True)
    fake_dock.push_dial(2, False)
    fake_dock.touch(1, 450, 20)
    fake_dock.touch(2, 799, 99)
    fake_dock.touch(3, 700, 10, 100, 30)
    # Unknown or cut off: ignored
    fake_dock.touch(9, 1, 1)
    fake_dock._input(0x02, b"\x01\x00\x01")
    fake_dock._input(0x02, b"\x03\x00" + bytes(4))
    fake_dock._input(0x03, b"\x01\x01")
    fake_dock._input(0x03, b"\x07\x01\x01\x01\x01")
    fake_dock._input(0x09, b"\x01\x01")
    fake_dock.set_key(7, False)
    await wait_for(lambda: events[-1:] == [("key", 7, False)])
    assert events == [
        ("turn", 1, -3),
        ("turn", 3, 2),
        ("push", 2, True),
        ("push", 2, False),
        TouchEvent("tap", 450, 20),
        TouchEvent("long", 799, 99),
        TouchEvent("swipe", 700, 10, 100, 30),
        ("key", 7, False),
    ]
    with pytest.raises(ValueError, match="outside the touch strip"):
        client.set_touch_image(700, 0, 200, 100, b"x")
    await client.stop(reset=False)
    with pytest.raises(CoraError):
        client.set_touch_image(0, 0, 200, 100, b"x")


async def test_transport_without_listeners_or_connection(fake_dock: FakeDock) -> None:
    fake_dock.deck = DECKS["plus"]
    transport = NetworkDockTransport("127.0.0.1")
    with pytest.raises(TransportError):
        transport.set_touch_image(0, 0, 200, 100, b"x")
    transport.start()
    await wait_for(lambda: transport.deck_connected)
    fake_dock.turn(0, 1)
    fake_dock.push_dial(0, True)
    fake_dock.touch(1, 1, 1)
    await asyncio.sleep(0.1)
    assert transport.deck_connected
    await transport.stop(reset=False)


async def _setup(hass: HomeAssistant, setup_entry: SetupEntry, fake_dock: FakeDock, deck: str) -> StreamAssistantDevice:
    fake_dock.deck = DECKS[deck]
    entry = await setup_entry(dock_entry(deck))
    await _painted(entry.runtime_data, fake_dock)
    await hass.async_block_till_done()
    return entry.runtime_data


async def _painted(device: StreamAssistantDevice, fake_dock: FakeDock) -> None:
    deck = fake_dock.deck
    await wait_for(
        lambda: (
            device.deck_connected and len(fake_dock.images) == deck.keys and len(fake_dock.strip_images) == deck.dials
        )
    )


@pytest.mark.parametrize("deck", ["plus", "plus_xl"])
async def test_dock_deck_with_dials(
    hass: HomeAssistant, setup_entry: SetupEntry, fake_dock: FakeDock, deck: str
) -> None:
    device = await _setup(hass, setup_entry, fake_dock, deck)
    simulated = DECKS[deck]
    last = simulated.dials - 1
    assert device.model is not None and device.model.model_id == deck
    assert sorted(fake_dock.strip_images) == [(200 * dial, 0, 200, 100) for dial in range(simulated.dials)]
    for suffix in (f"key_{simulated.keys - 1}", f"dial_{last}", "touch"):
        assert hass.states.get(entity_id(hass, "event", f"{simulated.serial}_{suffix}")).state != "unavailable"

    calls = async_mock_service(hass, "script", "turn_on")
    light = async_mock_service(hass, "light", "turn_on")
    hass.states.async_set("light.desk", "on", {"brightness": 255, "friendly_name": "Schreibtisch"})
    run = {"type": "action", "action": "script.turn_on", "data": {"entity_id": "script.go"}}
    layout = empty_layout()
    layout["pages"][0]["dials"] = {str(last): {"entity_id": "light.desk", "rotate": "adjust", "step": 10, "short": run}}
    layout["pages"][0]["keys"] = {str(simulated.keys - 1): {"title": "Go", "short": run}}
    area = (200 * last, 0, 200, 100)
    before = fake_dock.strip_images[area]
    await device.async_set_layout(validate_layout(layout, simulated.keys, simulated.dials))
    await wait_for(lambda: fake_dock.strip_images[area] != before)
    # Seen from the front, the strip shows what the editor shows
    preview = (await device._renderer.async_dial_preview(device.model, device.page("main")))[last]
    assert _worst(fake_dock.upright(fake_dock.strip_images[area]), preview) < 40

    fake_dock.turn(last, -2)
    await wait_for(lambda: len(light) == 1)
    assert light[0].data == {"entity_id": "light.desk", "brightness_step_pct": -20}
    fake_dock.push_dial(last, True)
    fake_dock.push_dial(last, False)
    await wait_for(lambda: len(calls) == 1)
    fake_dock.touch(1, 200 * last + 5, 50)
    await wait_for(lambda: len(calls) == 2)
    await fake_dock.press(simulated.keys - 1, 0.01)
    await wait_for(lambda: len(calls) == 3)
    touch = hass.states.get(entity_id(hass, "event", f"{simulated.serial}_touch"))
    assert (touch.attributes["event_type"], touch.attributes["dial"]) == ("tap", last)


async def test_changing_decks_on_the_dock(hass: HomeAssistant, setup_entry: SetupEntry, fake_dock: FakeDock) -> None:
    """XL -> + -> + XL on one dock, linked to a template: every deck shows its part, nothing is lost."""
    xl = dataclasses.replace(DECKS["mk2"], product_id=0x006C, serial="FAKEXL00000001", cols=8, rows=4, key_size=96)
    fake_dock.deck = xl
    entry = await setup_entry(dock_entry())
    await wait_for(lambda: entry.runtime_data.deck_serial == xl.serial)
    await _painted(entry.runtime_data, fake_dock)

    layout = empty_layout()
    layout["pages"][0]["keys"] = {str(index): {"title": f"K{index}"} for index in range(32)}
    templates = entry.runtime_data.templates
    template = await templates.async_create("Flat", "xl", validate_layout(layout, 32))
    await entry.runtime_data.async_link_template(template["id"])

    for deck, titles in (("plus", ["K0", "K1", "K2", "K3", "K8"]), ("plus_xl", ["K0", "K1", "K2", "K3", "K4"])):
        fake_dock.plug(DECKS[deck])
        await wait_for(lambda deck=deck: entry.runtime_data.deck_serial == DECKS[deck].serial)
        await _painted(entry.runtime_data, fake_dock)
        await hass.async_block_till_done()
        device = entry.runtime_data
        assert device.model.model_id == deck and entry.title.startswith(device.model.name)
        assert device.template_id == template["id"]
        assert [key["title"] for key in device.page("main")["keys"].values()][:5] == titles
        assert hass.states.get(entity_id(hass, "event", f"{DECKS[deck].serial}_dial_0")) is not None
    assert device.template_dropped == 0
    assert len(templates.get(template["id"])["layout"]["pages"][0]["keys"]) == 32


async def test_lost_strip_images_come_back(hass: HomeAssistant, setup_entry: SetupEntry, fake_dock: FakeDock) -> None:
    """The deck may drop its strip images without notice; nothing has to change for them to return."""
    device = await _setup(hass, setup_entry, fake_dock, "plus_xl")
    shown = dict(fake_dock.strip_images)
    # Shortly after connecting, and again every minute
    for seconds in (4, 61, 122):
        fake_dock.images.clear()
        fake_dock.strip_images.clear()
        async_fire_time_changed(hass, dt_util.utcnow() + timedelta(seconds=seconds))
        await wait_for(lambda: fake_dock.strip_images == shown)
        # Only the strip: keys keep their images
        assert not fake_dock.images

    fake_dock.set_attached(False)
    await wait_for(lambda: not device.deck_connected and not device._strip_timers)


async def test_no_strip_refresh_without_a_strip(
    hass: HomeAssistant, setup_entry: SetupEntry, fake_dock: FakeDock
) -> None:
    device = await _setup(hass, setup_entry, fake_dock, "mk2")
    assert device.deck_connected and not device._strip_timers
