"""Decks get their own names: the device's name in Home Assistant, set there or in the editor."""

from __future__ import annotations

from typing import Any

from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr

from custom_components.stream_assistant.const import DOMAIN

from .common import SetupEntry, virtual_entry


async def call(client, **message: Any) -> dict[str, Any]:
    await client.send_json_auto_id(message)
    return await client.receive_json()


async def test_rename_in_the_editor_and_in_home_assistant(
    hass: HomeAssistant, hass_ws_client, setup_entry: SetupEntry
) -> None:
    entry = await setup_entry(virtual_entry(2, 1, title="Wall panel"))
    device = entry.runtime_data
    registry = dr.async_get(hass)
    ha_device = registry.async_get_device_by_identifier((DOMAIN, device.deck_serial), entry.entry_id)
    assert ha_device is not None
    assert (device.title, device.default_title) == ("Wall panel", "Wall panel")

    ws = await hass_ws_client(hass)
    result = (await call(ws, type="stream_assistant/rename", entry_id=device.key, name="  Office left  "))["result"]
    assert result == {"title": "Office left", "default_title": "Wall panel"}
    assert registry.async_get(ha_device.id).name_by_user == "Office left"
    [summary] = (await call(ws, type="stream_assistant/entries"))["result"]["entries"]
    assert (summary["title"], summary["default_title"]) == ("Office left", "Wall panel")

    # Renamed on the device page in Home Assistant: the editor follows
    registry.async_update_device(ha_device.id, name_by_user="Hall")
    assert device.title == "Hall"

    # An empty name gives the deck its default name back
    result = (await call(ws, type="stream_assistant/rename", entry_id=device.key, name=""))["result"]
    assert result["title"] == "Wall panel"
    assert registry.async_get(ha_device.id).name_by_user is None

    error = (await call(ws, type="stream_assistant/rename", entry_id="nope", name="x"))["error"]
    assert error["code"] == "not_found"
    assert (await call(ws, type="stream_assistant/rename", entry_id=device.key, name="x" * 61))["error"]["code"] == (
        "invalid_format"
    )

    # A deck that is not in the device registry (yet) cannot be renamed
    device.deck_serial = None
    assert device.title == "Wall panel"
    assert not await device.async_rename("x")
