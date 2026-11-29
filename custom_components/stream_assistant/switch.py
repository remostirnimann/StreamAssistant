"""Switches for a deck's automations: night brightness and fading out when idle."""

from __future__ import annotations

from typing import Any

from homeassistant.components.switch import SwitchEntity
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .device import StreamAssistantConfigEntry, StreamAssistantDevice
from .entity import StreamAssistantEntity, async_setup_decks

PARALLEL_UPDATES = 0

# Translation key and the section of the behaviour settings it turns on and off
SWITCHES = {"night_brightness": "night", "idle_fade": "idle"}


async def async_setup_entry(
    hass: HomeAssistant,
    entry: StreamAssistantConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Add the behaviour switches per deck with a display."""

    @callback
    def add(device: StreamAssistantDevice) -> None:
        # Pedals have no display to dim
        if device.model is not None and device.deck_serial is not None and device.model.has_display:
            async_add_entities(BehaviorSwitch(device, key, section) for key, section in SWITCHES.items())

    async_setup_decks(hass, entry, add)


class BehaviorSwitch(StreamAssistantEntity, SwitchEntity):
    """Turns one automation of the behaviour settings on or off; the rest of its settings stay."""

    _attr_entity_category = EntityCategory.CONFIG

    def __init__(self, device: StreamAssistantDevice, key: str, section: str) -> None:
        """Initialize."""
        super().__init__(device)
        self._section = section
        self._attr_translation_key = key
        self._attr_unique_id = f"{device.deck_serial}_{key}"
        self._attr_device_info = device.deck_device_info

    @property
    def available(self) -> bool:
        """The settings can be changed while the deck is offline; they apply when it is back."""
        return True

    @property
    def is_on(self) -> bool:
        """Return whether the automation is on."""
        return bool(self.device.behavior.settings[self._section]["enabled"])

    async def async_turn_on(self, **kwargs: Any) -> None:
        """Turn the automation on."""
        await self.device.async_set_behavior_enabled(self._section, True)

    async def async_turn_off(self, **kwargs: Any) -> None:
        """Turn the automation off."""
        await self.device.async_set_behavior_enabled(self._section, False)
