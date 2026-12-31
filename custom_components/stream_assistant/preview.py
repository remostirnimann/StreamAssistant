"""Rendering with a small cache, shared by real decks and templates."""

from __future__ import annotations

from collections import OrderedDict
from collections.abc import Callable
from dataclasses import replace
from functools import partial
import logging
from typing import Any

from homeassistant.core import HomeAssistant

from .capabilities import DeckCapabilities
from .display import page_dial_visual, page_key_visual
from .pictures import picture_store
from .render import KeyVisual, render_key, render_preview, render_segment

_LOGGER = logging.getLogger(__name__)

CACHE_SIZE = 256
# Editor previews of keys without a display (pedals)
PREVIEW_KEY_SIZE = 96


class RenderCache:
    """Renders key images in the executor and remembers recent results."""

    def __init__(self, hass: HomeAssistant) -> None:
        """Initialize."""
        self.hass = hass
        self._cache: OrderedDict[tuple[str, int, int | bool, KeyVisual], bytes] = OrderedDict()

    def _remember(self, cache_key: tuple[Any, ...], visual: KeyVisual, jpeg: bytes) -> None:
        if visual.picture is not None:
            # Camera snapshots never come back: they would only push the other keys out
            return
        self._cache[cache_key] = jpeg
        if len(self._cache) > CACHE_SIZE:
            self._cache.popitem(last=False)

    def _render(self, render: Callable[..., bytes], *args: Any) -> bytes:
        """Call a renderer, the last argument being the visual; blocking, run in the executor.

        Layouts can hold any path (older versions, hand-made ones), and what is drawn here reaches
        every user of a virtual panel, so only images in the allowed folders are opened.
        """
        *rest, visual = args
        if visual.image and not self.hass.config.is_allowed_path(visual.image):
            _LOGGER.warning("Not drawing %s: the folder is not in allowlist_external_dirs", visual.image)
            visual = replace(visual, image=None)
        return render(*rest, visual)

    async def async_render(self, model: DeckCapabilities, visual: KeyVisual, *, upright: bool) -> bytes:
        """JPEG of a key: upright for the editor, else as the deck expects it."""
        # Free grids share ids across key sizes (virtual panel 144 px, bridge deck 72 px)
        cache_key = (model.model_id, model.key_size, upright, visual)
        if (jpeg := self._cache.get(cache_key)) is not None:
            self._cache.move_to_end(cache_key)
            return jpeg
        if upright:
            jpeg = await self.hass.async_add_executor_job(
                self._render, render_preview, model.key_size or PREVIEW_KEY_SIZE, visual
            )
        else:
            jpeg = await self.hass.async_add_executor_job(self._render, render_key, model, visual)
        self._remember(cache_key, visual, jpeg)
        return jpeg

    async def async_render_segment(self, model: DeckCapabilities, visual: KeyVisual, *, upright: bool) -> bytes:
        """JPEG of a dial's part of the touch strip: upright for the editor, else as the deck expects it."""
        rotation = 0 if upright else model.rotation
        return await self.async_render_area(model.segment_width, model.touch_height, visual, rotation)

    async def async_render_area(self, width: int, height: int, visual: KeyVisual, rotation: int = 0) -> bytes:
        """JPEG of a wide area (strip segment, screen): icon and text side by side."""
        cache_key = ("area", width, height, rotation, visual)
        if (jpeg := self._cache.get(cache_key)) is not None:
            self._cache.move_to_end(cache_key)
            return jpeg
        jpeg = await self.hass.async_add_executor_job(
            self._render, partial(render_segment, rotation=rotation), width, height, visual
        )
        self._remember(cache_key, visual, jpeg)
        return jpeg

    async def async_dial_preview(self, model: DeckCapabilities, page: dict[str, Any]) -> list[bytes]:
        """Touch strip segments of every dial of a page; empty without a touch strip."""
        if not model.segment_width:
            return []
        return [
            await self.async_render_segment(model, page_dial_visual(self.hass, page, index), upright=True)
            for index in range(model.dials)
        ]

    async def async_page_preview(self, model: DeckCapabilities, page: dict[str, Any]) -> list[bytes]:
        """Upright JPEGs of every key of a page, with live entity states."""
        await picture_store(self.hass).async_prepare([*page["keys"].values(), *page.get("dials", {}).values()])
        return [
            await self.async_render(model, page_key_visual(self.hass, page, index), upright=True)
            for index in range(model.key_count)
        ]
