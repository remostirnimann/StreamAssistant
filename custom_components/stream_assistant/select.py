"""The page a deck shows, and the show_page action."""

from __future__ import annotations

from homeassistant.components.select import SelectEntity
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers import config_validation as cv, entity_platform
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
import voluptuous as vol

from .const import DOMAIN, SERVICE_SHOW_PAGE
from .device import StreamAssistantConfigEntry, StreamAssistantDevice
from .entity import StreamAssistantEntity, async_setup_decks

PARALLEL_UPDATES = 0

SHOW_PAGE_SCHEMA = {
    vol.Required("page"): cv.string,
    vol.Optional("return_after"): vol.All(vol.Coerce(int), vol.Range(min=1, max=86400)),
}


async def async_setup_entry(
    hass: HomeAssistant,
    entry: StreamAssistantConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Add a page select per deck."""

    @callback
    def add(device: StreamAssistantDevice) -> None:
        if device.model is not None and device.deck_serial is not None:
            async_add_entities([PageSelect(device)])

    async_setup_decks(hass, entry, add)
    platform = entity_platform.async_get_current_platform()
    platform.async_register_entity_service(SERVICE_SHOW_PAGE, SHOW_PAGE_SCHEMA, "async_show_page")


class PageSelect(StreamAssistantEntity, SelectEntity):
    """The page the deck shows; choosing another switches the deck to it."""

    _attr_translation_key = "page"

    def __init__(self, device: StreamAssistantDevice) -> None:
        """Initialize."""
        super().__init__(device)
        self._attr_unique_id = f"{device.deck_serial}_page"
        self._attr_device_info = device.deck_device_info

    @property
    def available(self) -> bool:
        """The page can be chosen while the deck is offline; it shows it when it is back."""
        return True

    @property
    def options(self) -> list[str]:
        """The pages of the layout (also the template's, for linked decks)."""
        return [label for _, label in self.device.page_labels()]

    @property
    def current_option(self) -> str | None:
        """The page shown now."""
        return next(
            (label for page_id, label in self.device.page_labels() if page_id == self.device.current_page), None
        )

    async def async_select_option(self, option: str) -> None:
        """Show the chosen page."""
        await self.async_show_page(option)

    async def async_show_page(self, page: str, return_after: int | None = None) -> None:
        """show_page action: switch to a page, optionally going back after some time."""
        page_id = self.device.find_page(page)
        if page_id is None:
            raise ServiceValidationError(
                translation_domain=DOMAIN,
                translation_key="unknown_page",
                translation_placeholders={"page": page, "pages": ", ".join(self.options)},
            )
        await self.device.async_show_page(page_id, return_after)
