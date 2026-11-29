"""Diagnostics download: everything support needs about an entry, without secrets.

Tokens, MAC and IP addresses and serial numbers are redacted. The layouts stay in: they
are what most questions are about, and they hold entity ids, not secrets.
"""

from __future__ import annotations

from dataclasses import asdict
from typing import Any

from homeassistant.components.diagnostics import REDACTED, async_redact_data
from homeassistant.const import CONF_HOST, CONF_MAC
from homeassistant.core import HomeAssistant
from homeassistant.helpers.device_registry import DeviceEntry

from .bridge_hub import BridgeHub
from .const import CONF_DECK_SERIAL, CONF_DOCK_SERIAL, CONF_TOKEN, DOMAIN, VERSION
from .device import StreamAssistantConfigEntry, StreamAssistantDevice
from .templates import DATA_TEMPLATES

TO_REDACT = {
    CONF_TOKEN,
    CONF_MAC,
    CONF_HOST,
    "mac",
    "host",
    "serial",
    CONF_DOCK_SERIAL,
    CONF_DECK_SERIAL,
}


def _scrub(text: str, entry: StreamAssistantConfigEntry) -> str:
    """Titles of docks name their serial number."""
    for serial in (entry.data.get(CONF_DOCK_SERIAL), entry.data.get(CONF_DECK_SERIAL)):
        if serial:
            text = text.replace(serial, REDACTED)
    return text


def _deck(device: StreamAssistantDevice) -> dict[str, Any]:
    """One deck: its facts, what it can do and its layout."""
    return {
        "title": _scrub(device.title, device.entry),
        "info": async_redact_data(device.info(), TO_REDACT),
        "capabilities": asdict(device.model) if device.model else None,
        "template_dropped_keys": device.template_dropped,
        "layout": device.layout,
    }


def _templates(hass: HomeAssistant, decks: list[StreamAssistantDevice]) -> list[dict[str, Any]]:
    """The templates these decks are linked to."""
    manager = hass.data[DATA_TEMPLATES]
    linked = {d.template_id for d in decks if d.template_id}
    return [t for t in manager.list() if t["id"] in linked]


def _decks(entry: StreamAssistantConfigEntry) -> list[StreamAssistantDevice]:
    runtime = entry.runtime_data
    if isinstance(runtime, BridgeHub):
        return list(runtime.devices.values())
    if isinstance(runtime, StreamAssistantDevice):
        return [runtime]
    return []


async def async_get_config_entry_diagnostics(hass: HomeAssistant, entry: StreamAssistantConfigEntry) -> dict[str, Any]:
    """Diagnostics of a dock, bridge, virtual panel or planning entry."""
    decks = _decks(entry)
    result: dict[str, Any] = {
        "integration": {"version": VERSION},
        "entry": {
            "title": _scrub(entry.title, entry),
            "data": async_redact_data(dict(entry.data), TO_REDACT | {"devices"}),
            "options": dict(entry.options),
        },
    }
    if isinstance(hub := entry.runtime_data, BridgeHub):
        info = hub.client.info
        result["bridge"] = {
            "connected": hub.connected,
            "version": hub.bridge_version,
            "latest_version": hub.latest_version,
            "platform": info.platform if info else None,
            "features": list(info.features) if info else [],
            "can_update": hub.can_update,
            "update_in_progress": hub.update_in_progress,
            "known_decks": len(entry.data.get("devices") or {}),
        }
    result["decks"] = [_deck(d) for d in decks]
    result["templates"] = _templates(hass, decks)
    return result


async def async_get_device_diagnostics(
    hass: HomeAssistant, entry: StreamAssistantConfigEntry, device: DeviceEntry
) -> dict[str, Any]:
    """Diagnostics of one deck; for the bridge or dock device, those of the whole entry."""
    result = await async_get_config_entry_diagnostics(hass, entry)
    serials = {identifier for domain, identifier in device.identifiers if domain == DOMAIN}
    decks = [d for d in _decks(entry) if d.deck_serial in serials]
    if decks:
        result["decks"] = [_deck(d) for d in decks]
        result["templates"] = _templates(hass, decks)
    return result
