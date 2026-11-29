"""Button that wakes a deck's display after it faded out."""

from __future__ import annotations

from homeassistant.components.button import ButtonEntity
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .device import StreamAssistantConfigEntry, StreamAssistantDevice
from .entity import StreamAssistantEntity, async_setup_decks

PARALLEL_UPDATES = 0


async def async_setup_entry(
    hass: HomeAssistant,
    entry: StreamAssistantConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Add a wake button per deck with a display."""

    @callback
    def add(device: StreamAssistantDevice) -> None:
        if device.model is not None and device.deck_serial is not None and device.model.has_display:
            async_add_entities([WakeButton(device)])

    async_setup_decks(hass, entry, add)


class WakeButton(StreamAssistantEntity, ButtonEntity):
    """Lights the display up again and restarts the idle countdown, e.g. when someone comes home."""

    _attr_translation_key = "wake"

    def __init__(self, device: StreamAssistantDevice) -> None:
        """Initialize."""
        super().__init__(device)
        self._attr_unique_id = f"{device.deck_serial}_wake"
        self._attr_device_info = device.deck_device_info

    async def async_press(self) -> None:
        """Wake the display."""
        self.device.async_wake()
