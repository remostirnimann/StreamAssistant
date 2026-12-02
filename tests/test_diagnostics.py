"""Diagnostics download of docks, bridges, virtual panels and planning entries."""

from __future__ import annotations

import json

from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.stream_assistant.bridge_hub import BridgeHub
from custom_components.stream_assistant.const import CONF_KIND, DOMAIN, KIND_PLANNER, VERSION
from custom_components.stream_assistant.device import StreamAssistantDevice
from custom_components.stream_assistant.diagnostics import (
    async_get_config_entry_diagnostics,
    async_get_device_diagnostics,
)
from custom_components.stream_assistant.templates import DATA_TEMPLATES

from .common import DECK_SERIAL, DOCK_SERIAL, FakeDock, SetupEntry, bridge_entry, dock_entry, virtual_entry, wait_for
from .fake_bridge import BRIDGE_ID, FakeBridge

REDACTED = "**REDACTED**"


async def test_dock(hass: HomeAssistant, setup_entry: SetupEntry, fake_dock: FakeDock) -> None:
    entry = await setup_entry(dock_entry())
    device: StreamAssistantDevice = entry.runtime_data
    await wait_for(lambda: device.deck_connected)

    result = await async_get_config_entry_diagnostics(hass, entry)
    text = json.dumps(result)
    # No address or serial number anywhere
    assert DOCK_SERIAL not in text and DECK_SERIAL not in text and "127.0.0.1" not in text
    assert result["integration"] == {"version": VERSION}
    assert result["entry"]["data"]["host"] == REDACTED
    assert "bridge" not in result
    deck = result["decks"][0]
    assert deck["info"]["deck"]["connected"] is True
    assert deck["info"]["dock"]["serial"] == REDACTED
    assert deck["capabilities"]["cols"] == 5 and deck["capabilities"]["rows"] == 3
    assert deck["layout"]["pages"][0]["id"] == device.layout["pages"][0]["id"]
    assert result["templates"] == []


async def test_bridge_and_its_decks(hass: HomeAssistant, setup_entry: SetupEntry, fake_bridge: FakeBridge) -> None:
    entry = await setup_entry(bridge_entry(fake_bridge))
    hub: BridgeHub = entry.runtime_data
    await wait_for(lambda: "sim-1" in hub.devices and hub.devices["sim-1"].deck_connected)
    await hass.async_block_till_done()

    result = await async_get_config_entry_diagnostics(hass, entry)
    assert "known-token" not in json.dumps(result)
    assert result["entry"]["data"]["token"] == REDACTED
    assert result["entry"]["data"]["devices"] == REDACTED
    bridge = result["bridge"]
    assert bridge["connected"] is True and bridge["version"] == "0.8.0"
    assert bridge["known_decks"] == 1
    assert [d["title"] for d in result["decks"]] == ["Deck sim-1"]

    # The deck's device: only that deck; the bridge's device: the whole entry
    registry = dr.async_get(hass)
    deck_device = registry.async_get_device_by_identifier((DOMAIN, f"{BRIDGE_ID}-sim-1"), entry.entry_id)
    single = await async_get_device_diagnostics(hass, entry, deck_device)
    assert [d["title"] for d in single["decks"]] == ["Deck sim-1"]
    bridge_device = registry.async_get_device_by_identifier((DOMAIN, f"bridge-{BRIDGE_ID}"), entry.entry_id)
    whole = await async_get_device_diagnostics(hass, entry, bridge_device)
    assert whole["bridge"] == bridge and len(whole["decks"]) == 1


async def test_virtual_panel_with_template(hass: HomeAssistant, setup_entry: SetupEntry) -> None:
    entry = await setup_entry(virtual_entry())
    device: StreamAssistantDevice = entry.runtime_data
    templates = hass.data[DATA_TEMPLATES]
    linked = await templates.async_create("Living room", "grid_4x2", None)
    await templates.async_create("Not linked", "grid_4x2", None)
    await device.async_link_template(linked["id"])

    result = await async_get_config_entry_diagnostics(hass, entry)
    assert [t["name"] for t in result["templates"]] == ["Living room"]
    assert result["decks"][0]["info"]["layout"]["template_id"] == linked["id"]
    assert result["decks"][0]["template_dropped_keys"] == 0


async def test_planner(hass: HomeAssistant, setup_entry: SetupEntry) -> None:
    entry = await setup_entry(MockConfigEntry(domain=DOMAIN, title="Stream Assistant", data={CONF_KIND: KIND_PLANNER}))
    result = await async_get_config_entry_diagnostics(hass, entry)
    assert result["decks"] == [] and result["templates"] == []
    assert result["entry"]["data"] == {CONF_KIND: KIND_PLANNER}
