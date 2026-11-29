"""Confirmation for sensitive actions: press again within a few seconds."""

from __future__ import annotations

from datetime import timedelta
from unittest.mock import patch

from homeassistant.core import HomeAssistant
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import async_fire_time_changed, async_mock_service

from custom_components.stream_assistant.const import CONFIRM_SECONDS
from custom_components.stream_assistant.display import confirm_visual
from custom_components.stream_assistant.layout import validate_layout

from .common import SetupEntry, virtual_entry, wait_for

SCRIPT = {"type": "action", "action": "script.turn_on", "data": {"entity_id": "script.garage"}}


def _later(hass: HomeAssistant, seconds: float) -> None:
    async_fire_time_changed(hass, dt_util.utcnow() + timedelta(seconds=seconds))


async def test_second_press_runs_the_action(hass: HomeAssistant, setup_entry: SetupEntry) -> None:
    calls = async_mock_service(hass, "script", "turn_on")
    entry = await setup_entry(virtual_entry(4, 1))
    device = entry.runtime_data
    transport = device.transport
    layout = {
        "pages": [
            {
                "id": "main",
                "name": "Startseite",
                "keys": {
                    "0": {"title": "Garage", "short": SCRIPT, "confirm": True},
                    "1": {"title": "Alarm", "long": SCRIPT, "confirm": True},
                    "2": {"title": "Sub", "short": {"type": "page", "page": "sub"}, "confirm": True},
                    "3": {"title": "Plain", "short": SCRIPT},
                },
            },
            {"id": "sub", "name": "Sub", "parent": "main", "keys": {}},
        ]
    }
    await device.async_set_layout(validate_layout(layout, device.model.key_count))
    await wait_for(lambda: 0 in transport.images)
    plain = transport.images[0]

    def tap(index: int) -> None:
        transport.press(index, True)
        transport.press(index, False)

    # First press only arms: the key asks for confirmation
    tap(0)
    await hass.async_block_till_done()
    assert not calls
    assert set(device._confirming) == {0}
    await wait_for(lambda: transport.images[0] != plain)

    # Second press within the time runs it and the key looks as before
    tap(0)
    await hass.async_block_till_done()
    assert len(calls) == 1
    assert not device._confirming
    await wait_for(lambda: transport.images[0] == plain)

    # Without the second press nothing happens
    tap(0)
    _later(hass, CONFIRM_SECONDS + 1)
    await hass.async_block_till_done()
    assert not device._confirming
    assert len(calls) == 1

    # A long press arms, a short tap confirms the long action
    transport.press(1, True)
    _later(hass, 1)
    await hass.async_block_till_done()
    transport.press(1, False)
    assert set(device._confirming) == {1}
    tap(1)
    await hass.async_block_till_done()
    assert len(calls) == 2

    # Keys without confirmation run at once
    tap(3)
    await hass.async_block_till_done()
    assert len(calls) == 3

    # Arming is forgotten on a page change; changing pages itself needs no confirmation
    tap(0)
    assert device._confirming
    tap(2)
    await hass.async_block_till_done()
    assert device.current_page == "sub"
    assert not device._confirming


async def test_confirm_on_dials(hass: HomeAssistant, setup_entry: SetupEntry) -> None:
    entry = await setup_entry(virtual_entry(2, 1))
    device = entry.runtime_data
    with patch.object(device, "_schedule_repaint") as repaint, patch.object(device, "_run") as run:
        device._run_confirmed(("dial", 0), SCRIPT, True)
        device._run_confirmed(("dial", 0), {"type": "none"}, True)
        device._repaint_slot(("button", 1))
    assert [c.args for c in repaint.call_args_list] == [([], [0]), ([], [0])]
    run.assert_called_once_with(SCRIPT)
    assert device._visual(5, None) is None
    assert confirm_visual(hass).title == "Sure?"
