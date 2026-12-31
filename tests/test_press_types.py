"""Double press and sequences of actions."""

from __future__ import annotations

import asyncio
from datetime import timedelta
from typing import Any
from unittest.mock import patch

from homeassistant.core import HomeAssistant, ServiceCall, callback
from homeassistant.helpers.dispatcher import async_dispatcher_connect
from homeassistant.util import dt as dt_util
import pytest
from pytest_homeassistant_custom_component.common import async_fire_time_changed, async_mock_service
import voluptuous as vol

from custom_components.stream_assistant.const import signal_key
from custom_components.stream_assistant.device import StreamAssistantDevice
from custom_components.stream_assistant.layout import KEY_SCHEMA, validate_layout
from custom_components.stream_assistant.protocol.bridge import TouchEvent

from .common import SetupEntry, virtual_entry, wait_for


def script(name: str) -> dict[str, Any]:
    return {"type": "action", "action": "script.turn_on", "data": {"entity_id": f"script.{name}"}}


def sequence(*steps: dict[str, Any]) -> dict[str, Any]:
    return {"type": "sequence", "steps": list(steps)}


def wait(seconds: float) -> dict[str, Any]:
    return {"type": "delay", "seconds": seconds}


@pytest.fixture(name="ran")
def ran_fixture(hass: HomeAssistant) -> Any:
    calls = async_mock_service(hass, "script", "turn_on")
    return lambda: [call.data["entity_id"].removeprefix("script.") for call in calls]


async def _device(hass: HomeAssistant, setup_entry: SetupEntry, keys: dict[str, Any]) -> StreamAssistantDevice:
    entry = await setup_entry(virtual_entry(4, 1))
    device = entry.runtime_data
    sub = {"id": "sub", "name": "Sub", "parent": "main", "keys": {"1": {"short": script("sub")}}}
    layout = {"pages": [{"id": "main", "name": "Start", "keys": keys}, sub]}
    await device.async_set_layout(validate_layout(layout, 4))
    return device


def _tap(device: StreamAssistantDevice, index: int, times: int = 1) -> None:
    for _ in range(times):
        device.transport.press(index, True)
        device.transport.press(index, False)


async def _later(hass: HomeAssistant, seconds: float = 1) -> None:
    async_fire_time_changed(hass, dt_util.utcnow() + timedelta(seconds=seconds))
    await hass.async_block_till_done()


async def test_double_press(hass: HomeAssistant, setup_entry: SetupEntry, ran) -> None:
    keys = {
        "0": {"short": script("short"), "double": script("double"), "long": script("long")},
        "1": {"short": script("fast")},
        "2": {"short": script("held"), "double": script("double2")},
    }
    device = await _device(hass, setup_entry, keys)
    events: list[str] = []
    async_dispatcher_connect(hass, signal_key(device.key, 0), callback(lambda event: events.append(event)))

    # One press waits for a second one before it runs
    _tap(device, 0)
    await hass.async_block_till_done()
    assert ran() == []
    await _later(hass)
    assert ran() == ["short"]
    assert events == ["pressed", "released", "short_press"]

    # Two presses run the double action only, as the second one goes down
    device._short_at.clear()
    events.clear()
    _tap(device, 0)
    device.transport.press(0, True)
    await hass.async_block_till_done()
    assert ran() == ["short", "double"]
    # Holding the second press is not a long press of its own
    await _later(hass)
    device.transport.press(0, False)
    await _later(hass)
    assert ran() == ["short", "double"]
    assert events == ["pressed", "released", "short_press", "pressed", "double_press", "long_press", "released"]

    # A third press starts anew
    _tap(device, 0, 3)
    await _later(hass)
    assert ran()[2:] == ["double", "short"]

    # Without a double action every press runs at once
    _tap(device, 1, 2)
    await hass.async_block_till_done()
    assert ran()[4:] == ["fast", "fast"]

    # Held without a long action: the short one
    device.transport.press(2, True)
    await _later(hass)
    device.transport.press(2, False)
    await _later(hass)
    assert ran()[6:] == ["held"]


async def test_page_change_ends_waiting(hass: HomeAssistant, setup_entry: SetupEntry, ran) -> None:
    keys = {
        "0": {"short": {"type": "page", "page": "sub"}},
        "1": {"short": script("short"), "double": script("double")},
        "2": {"short": {"type": "back"}, "double": script("double")},
        "3": {"short": script("careful"), "double": script("double"), "confirm": True},
    }
    device = await _device(hass, setup_entry, keys)
    # The page changes while a press waits: it runs, and is no first half of a double press there
    _tap(device, 1)
    _tap(device, 2)
    _tap(device, 3)
    _tap(device, 0)
    await hass.async_block_till_done()
    assert device.current_page == "sub"
    assert ran() == ["short"]
    _tap(device, 1)
    await _later(hass)
    assert ran() == ["short", "sub"]
    assert device.current_page == "sub"


async def test_double_press_with_confirmation(hass: HomeAssistant, setup_entry: SetupEntry, ran) -> None:
    device = await _device(hass, setup_entry, {"0": {"short": script("a"), "double": script("b"), "confirm": True}})
    _tap(device, 0, 2)
    assert 0 in device._confirming and ran() == []
    # The confirming press does not wait for a second one
    _tap(device, 0)
    await hass.async_block_till_done()
    assert ran() == ["b"]


async def test_double_tap_on_the_touch_strip(hass: HomeAssistant, setup_entry: SetupEntry, ran) -> None:
    device = await _device(hass, setup_entry, {})
    dial = KEY_SCHEMA({"short": script("tap"), "double": script("double")})
    with patch.object(device, "_dial", return_value=dial), patch.object(type(device.model), "segment", return_value=0):
        device._on_touch(TouchEvent("tap", 10, 10))
        device._on_touch(TouchEvent("tap", 10, 10))
        await _later(hass)
        assert ran() == ["double"]
        device._on_touch(TouchEvent("tap", 10, 10))
        await _later(hass)
        assert ran() == ["double", "tap"]


async def test_sequence(hass: HomeAssistant, setup_entry: SetupEntry, caplog: pytest.LogCaptureFixture) -> None:
    order: list[str] = []

    async def turn_on(call: ServiceCall) -> None:
        name = call.data["entity_id"]
        order.append(f"{name} starts")
        await asyncio.sleep(0.05)
        order.append(f"{name} done")

    async def fail(call: ServiceCall) -> None:
        raise RuntimeError("broken device")

    hass.services.async_register("script", "turn_on", turn_on)
    hass.services.async_register("test", "fail", fail)
    steps = [
        script("a"),
        {"type": "action", "action": "test.fail"},
        {"type": "action", "action": "test.missing"},
        wait(0.1),
        {"type": "page", "page": "sub"},
        script("b"),
        {"type": "back"},
    ]
    device = await _device(hass, setup_entry, {"0": {"short": sequence(*steps)}})
    _tap(device, 0)
    await wait_for(lambda: device.current_page == "sub")
    # Steps wait for each other; failing ones are logged and passed over
    assert order[:2] == ["script.a starts", "script.a done"]
    await wait_for(lambda: device.current_page == "main" and not device._sequences)
    assert order[2:] == ["script.b starts", "script.b done"]
    assert "broken device" in caplog.text and "test.missing" in caplog.text


async def test_sequence_starts_over(hass: HomeAssistant, setup_entry: SetupEntry, ran) -> None:
    device = await _device(hass, setup_entry, {"0": {"short": sequence(script("on"), wait(0.3), script("off"))}})
    _tap(device, 0)
    await wait_for(lambda: ran() == ["on"])
    _tap(device, 0)
    await wait_for(lambda: "off" in ran())
    assert ran() == ["on", "on", "off"]
    await wait_for(lambda: not device._sequences)


async def test_slow_step_does_not_block(hass: HomeAssistant, setup_entry: SetupEntry) -> None:
    release = asyncio.Event()
    done: list[str] = []

    async def turn_on(call: ServiceCall) -> None:
        if call.data["entity_id"] == "script.slow":
            await release.wait()
        done.append(call.data["entity_id"])

    hass.services.async_register("script", "turn_on", turn_on)
    device = await _device(hass, setup_entry, {"0": {"short": sequence(script("slow"), script("next"))}})
    with patch("custom_components.stream_assistant.actions.STEP_TIMEOUT", 0.05):
        _tap(device, 0)
        await wait_for(lambda: done == ["script.next"])
    release.set()
    await wait_for(lambda: done == ["script.next", "script.slow"])


async def test_test_press_from_the_editor(hass: HomeAssistant, hass_ws_client, setup_entry: SetupEntry, ran) -> None:
    device = await _device(hass, setup_entry, {})
    client = await hass_ws_client(hass)

    async def call(**message: Any) -> dict[str, Any]:
        await client.send_json_auto_id(message)
        return await client.receive_json()

    steps = sequence(script("one"), {"type": "back"}, script("two"))
    page = {"id": "main", "name": "Start", "keys": {"0": {"double": steps}}}
    press = {"type": "stream_assistant/press", "key": 0, "page": page}
    assert (await call(**press, entry_id=device.key, double=True))["success"]
    await wait_for(lambda: ran() == ["one", "two"])
    # On a template, only the Home Assistant steps run
    template = (await call(type="stream_assistant/template/create", name="T", model="grid_4x2"))["result"]
    assert (await call(**press, template_id=template["template_id"], double=True))["success"]
    await wait_for(lambda: ran() == ["one", "two", "one", "two"])


@pytest.mark.parametrize(
    "key",
    [
        {"short": sequence()},
        {"short": sequence({"type": "none"})},
        {"short": sequence(sequence(script("x")))},
        {"short": sequence(wait(0))},
        {"short": sequence(*[wait(1)] * 51)},
        {"short": wait(1)},
        {"double": sequence({"type": "page", "page": "gone"})},
    ],
)
def test_invalid_sequences(key: dict[str, Any]) -> None:
    with pytest.raises(vol.Invalid):
        validate_layout({"pages": [{"id": "main", "name": "Start", "keys": {"0": key}}]}, 4)


def test_turning_a_dial_runs_no_sequence() -> None:
    dial = {"left": sequence(script("x"))}
    with pytest.raises(vol.Invalid):
        validate_layout({"pages": [{"id": "main", "name": "Start", "dials": {"0": dial}}]}, 4, 1)
