"""Behaviour switches, the wake button, the page select and the show_page action."""

from __future__ import annotations

from datetime import timedelta

from freezegun.api import FrozenDateTimeFactory
from homeassistant.const import ATTR_ENTITY_ID
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ServiceValidationError
import pytest
from pytest_homeassistant_custom_component.common import async_fire_time_changed

from custom_components.stream_assistant.const import DOMAIN
from custom_components.stream_assistant.layout import validate_layout

from .common import SetupEntry, entity_id, virtual_entry

LAYOUT = {
    "pages": [
        {"id": "main", "name": "Startseite", "parent": None, "keys": {}, "dials": {}},
        {"id": "lights", "name": "Licht", "parent": "main", "keys": {}, "dials": {}},
        {"id": "lights2", "name": "Licht", "parent": "main", "keys": {}, "dials": {}},
    ]
}


async def _panel(hass: HomeAssistant, setup_entry: SetupEntry):
    entry = await setup_entry(virtual_entry(4, 2))
    device = entry.runtime_data
    await device.async_set_layout(validate_layout(LAYOUT, device.model.key_count))
    await hass.async_block_till_done()
    return device


async def _later(hass: HomeAssistant, freezer: FrozenDateTimeFactory, seconds: float) -> None:
    freezer.tick(timedelta(seconds=seconds))
    async_fire_time_changed(hass)
    await hass.async_block_till_done()


async def test_behaviour_switches_and_wake(hass: HomeAssistant, setup_entry: SetupEntry) -> None:
    device = await _panel(hass, setup_entry)
    idle = entity_id(hass, "switch", "virtual-test_idle_fade")
    night = entity_id(hass, "switch", "virtual-test_night_brightness")
    assert hass.states.get(idle).state == "off" and hass.states.get(night).state == "off"

    await device.async_set_behavior({"idle": {"timeout": 120, "brightness": 5}})
    await hass.services.async_call("switch", "turn_on", {ATTR_ENTITY_ID: idle}, blocking=True)
    await hass.async_block_till_done()
    settings = device.behavior.settings["idle"]
    # Only the switch changed; the other settings stay as they were
    assert settings["enabled"] and settings["timeout"] == 120 and settings["brightness"] == 5
    assert hass.states.get(idle).state == "on"

    await hass.services.async_call("switch", "turn_on", {ATTR_ENTITY_ID: night}, blocking=True)
    await hass.services.async_call("switch", "turn_off", {ATTR_ENTITY_ID: idle}, blocking=True)
    await hass.async_block_till_done()
    assert device.behavior.settings["night"]["enabled"] and not device.behavior.settings["idle"]["enabled"]
    assert hass.states.get(idle).state == "off" and hass.states.get(night).state == "on"

    device.behavior.dimmed = True
    wake = entity_id(hass, "button", "virtual-test_wake")
    await hass.services.async_call("button", "press", {ATTR_ENTITY_ID: wake}, blocking=True)
    assert not device.behavior.dimmed


async def test_page_select(hass: HomeAssistant, setup_entry: SetupEntry) -> None:
    device = await _panel(hass, setup_entry)
    select = entity_id(hass, "select", "virtual-test_page")
    state = hass.states.get(select)
    # Pages with the same name get a number, so each can be chosen
    assert state.attributes["options"] == ["Startseite", "Licht", "Licht (2)"]
    assert state.state == "Startseite"

    await hass.services.async_call(
        "select", "select_option", {ATTR_ENTITY_ID: select, "option": "Licht (2)"}, blocking=True
    )
    await hass.async_block_till_done()
    assert device.current_page == "lights2"
    assert hass.states.get(select).state == "Licht (2)"

    # A page change on the deck shows in the select
    await device.async_show_page("main")
    await hass.async_block_till_done()
    assert hass.states.get(select).state == "Startseite"


async def test_show_page_returns_after_idle_time(
    hass: HomeAssistant, setup_entry: SetupEntry, freezer: FrozenDateTimeFactory
) -> None:
    device = await _panel(hass, setup_entry)
    select = entity_id(hass, "select", "virtual-test_page")
    await hass.services.async_call(
        DOMAIN, "show_page", {ATTR_ENTITY_ID: select, "page": " licht ", "return_after": 30}, blocking=True
    )
    assert device.current_page == "lights"

    await _later(hass, freezer, 20)
    assert device.current_page == "lights"
    # A press on the page restarts the countdown
    device.transport.press(1, True)
    device.transport.press(1, False)
    await _later(hass, freezer, 25)
    assert device.current_page == "lights"
    await _later(hass, freezer, 10)
    assert device.current_page == "main"


async def test_show_page_return_cancelled_by_another_page(
    hass: HomeAssistant, setup_entry: SetupEntry, freezer: FrozenDateTimeFactory
) -> None:
    device = await _panel(hass, setup_entry)
    select = entity_id(hass, "select", "virtual-test_page")
    await hass.services.async_call(
        DOMAIN, "show_page", {ATTR_ENTITY_ID: select, "page": "lights", "return_after": 10}, blocking=True
    )
    await device.async_show_page("lights2")
    await _later(hass, freezer, 20)
    assert device.current_page == "lights2"

    # Return to a page that was deleted meanwhile: the root page
    await device.async_show_page("lights")
    await device.async_show_page("lights2", return_after=10)
    layout = validate_layout({"pages": [LAYOUT["pages"][0], LAYOUT["pages"][2]]}, device.model.key_count)
    await device.async_set_layout(layout)
    await _later(hass, freezer, 20)
    assert device.current_page == "main"

    # Showing the page the deck already shows sets no return
    await device.async_show_page("main", return_after=5)
    assert device._page_return is None


async def test_show_page_unknown(hass: HomeAssistant, setup_entry: SetupEntry) -> None:
    await _panel(hass, setup_entry)
    select = entity_id(hass, "select", "virtual-test_page")
    with pytest.raises(ServiceValidationError) as err:
        await hass.services.async_call(DOMAIN, "show_page", {ATTR_ENTITY_ID: select, "page": "Garage"}, blocking=True)
    assert err.value.translation_key == "unknown_page"
    assert err.value.translation_placeholders["pages"] == "Startseite, Licht, Licht (2)"
