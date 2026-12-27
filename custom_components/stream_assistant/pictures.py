"""Pictures of entities on keys: camera snapshots, album art, image entities, people.

One store for all decks and the editor's preview, so a camera shown on several decks is
asked once. Pictures are scaled down when they arrive; drawing happens in render.py.

Cameras are asked again after the key's interval. Everything else is fetched again when the
entity says that its picture changed.
"""

from __future__ import annotations

import asyncio
from collections import OrderedDict
from collections.abc import Iterable
from dataclasses import dataclass
import io
import logging
from pathlib import Path
import re
import time
from typing import Any
from urllib.parse import unquote, urlsplit

import aiohttp
from homeassistant.const import ATTR_ENTITY_PICTURE, STATE_UNAVAILABLE, STATE_UNKNOWN
from homeassistant.core import HomeAssistant, State
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from PIL import Image, ImageOps

from .const import DOMAIN
from .layout import DEFAULT_PICTURE_INTERVAL

_LOGGER = logging.getLogger(__name__)

DATA_PICTURES = f"{DOMAIN}_pictures"
CAMERA = "camera"
FETCH_TIMEOUT = 10
# How long the editor's preview waits for pictures it does not have yet
PREVIEW_TIMEOUT = 3
MAX_BYTES = 10 * 1024 * 1024
MAX_PICTURES = 64
# Stored so that the shorter side fits the largest key (virtual panels, 144 px, on sharp screens)
SHORT_SIDE = 288
# A camera that fails this often in a row loses its (by then old) picture
MAX_FAILURES = 2
# A picture that could not be fetched is tried again after this long
RETRY_SECONDS = 60
UPLOADED = re.compile(r"^/api/image/serve/([0-9a-f]{32})/")


@dataclass(slots=True)
class _Picture:
    source: str
    data: bytes | None
    fetched: float
    failures: int = 0


def picture_source(state: State | None) -> str | None:
    """What identifies an entity's current picture; None while it has none."""
    if state is None or state.state == STATE_UNAVAILABLE:
        return None
    if state.domain == CAMERA:
        return CAMERA
    if state.domain == "image":
        # The state is the time of the last change; the URL also changes with its access token
        return None if state.state == STATE_UNKNOWN else state.state
    return state.attributes.get(ATTR_ENTITY_PICTURE) or None


def picture_entity(control: dict[str, Any] | None) -> str | None:
    """The entity whose picture a key or dial shows, if it does."""
    return control.get("entity_id") if control and control.get("picture") else None


def picture_intervals(controls: Iterable[dict[str, Any]]) -> dict[str, int]:
    """Entities whose pictures these keys show, with the shortest refresh interval asked for."""
    found: dict[str, int] = {}
    for control in controls:
        if entity_id := picture_entity(control):
            interval = control.get("picture_interval", DEFAULT_PICTURE_INTERVAL)
            found[entity_id] = min(interval, found.get(entity_id, interval))
    return found


def shrink(data: bytes) -> bytes:
    """A small upright JPEG of any picture; blocking, run in the executor."""
    with Image.open(io.BytesIO(data)) as source:
        # JPEGs decode much faster at a reduced size
        source.draft("RGB", (SHORT_SIDE * 2, SHORT_SIDE * 2))
        picture = ImageOps.exif_transpose(source).convert("RGBA")
    scale = SHORT_SIDE / min(picture.size)
    if scale < 1:
        picture = picture.resize([max(1, round(side * scale)) for side in picture.size])
    flat = Image.new("RGB", picture.size)
    flat.paste(picture, (0, 0), picture)
    out = io.BytesIO()
    flat.save(out, format="JPEG", quality=88)
    return out.getvalue()


class PictureStore:
    """The current picture of every entity shown somewhere."""

    def __init__(self, hass: HomeAssistant) -> None:
        """Initialize."""
        self.hass = hass
        self._pictures: OrderedDict[str, _Picture] = OrderedDict()
        self._fetching: dict[str, asyncio.Task[bool]] = {}

    def get(self, state: State | None) -> bytes | None:
        """The picture to draw now; the previous one while a new one is on its way."""
        if state is None or picture_source(state) is None:
            return None
        picture = self._pictures.get(state.entity_id)
        return picture.data if picture else None

    async def async_update(self, entity_id: str, max_age: float) -> bool:
        """Fetch the entity's picture unless it is current. Returns True when it changed.

        max_age only matters for cameras: others say when their picture changes.
        """
        source = picture_source(self.hass.states.get(entity_id))
        if source is None:
            return self._pictures.pop(entity_id, None) is not None
        if (task := self._fetching.get(entity_id)) is None or task.done():
            known = self._pictures.get(entity_id)
            if known and known.source == source:
                age = time.monotonic() - known.fetched
                if source != CAMERA:
                    max_age = RETRY_SECONDS if known.failures else float("inf")
                if age < max_age:
                    return False
            task = self.hass.async_create_background_task(
                self._async_fetch(entity_id, source), f"stream_assistant picture {entity_id}"
            )
            self._fetching[entity_id] = task
        # A deck that turns the page must not cancel the fetch another deck waits for
        try:
            return await asyncio.shield(task)
        finally:
            if task.done() and self._fetching.get(entity_id) is task:
                del self._fetching[entity_id]

    async def async_prepare(self, controls: Iterable[dict[str, Any]]) -> None:
        """Get the pictures of these keys, for a preview; gives up waiting after a while."""
        if wanted := picture_intervals(controls):
            await asyncio.wait(
                [
                    self.hass.async_create_background_task(self.async_update(*item), "stream_assistant preview picture")
                    for item in wanted.items()
                ],
                timeout=PREVIEW_TIMEOUT,
            )

    async def _async_fetch(self, entity_id: str, source: str) -> bool:
        known = self._pictures.get(entity_id)
        data: bytes | None = None
        try:
            async with asyncio.timeout(FETCH_TIMEOUT):
                if raw := await self._async_read(entity_id, source):
                    data = await self.hass.async_add_executor_job(shrink, raw)
        except Exception as err:  # Pictures come from any integration, and a key must survive them all
            _LOGGER.debug("No picture of %s: %s", entity_id, err or type(err).__name__)
        failures = 0
        if data is None:
            failures = known.failures + 1 if known else 1
            if source == CAMERA and known and failures < MAX_FAILURES:
                data = known.data
        self._pictures[entity_id] = _Picture(source, data, time.monotonic(), failures)
        self._pictures.move_to_end(entity_id)
        if len(self._pictures) > MAX_PICTURES:
            self._pictures.popitem(last=False)
        return data != (known.data if known else None)

    async def _async_read(self, entity_id: str, source: str) -> bytes | None:
        """The picture as the entity offers it.

        The components are imported here because their requirements are only installed once
        they are in use.
        """
        domain = entity_id.split(".")[0]
        if domain == CAMERA:
            from homeassistant.components.camera import async_get_image

            return (await async_get_image(self.hass, entity_id, timeout=FETCH_TIMEOUT, width=640, height=480)).content
        if domain == "image":
            from homeassistant.components.image import async_get_image as async_get_entity_image

            return (await async_get_entity_image(self.hass, entity_id, timeout=FETCH_TIMEOUT)).content
        if domain == "media_player":
            from homeassistant.components.media_player import DATA_COMPONENT

            component = self.hass.data.get(DATA_COMPONENT)
            if component and (player := component.get_entity(entity_id)):
                return (await player.async_get_media_image())[0]
        return await self._async_read_url(source)

    async def _async_read_url(self, url: str) -> bytes | None:
        """An `entity_picture`: uploaded to Home Assistant, in /config/www, or on a web server."""
        parts = urlsplit(url)
        if parts.scheme in ("http", "https"):
            async with async_get_clientsession(self.hass).get(
                url, timeout=aiohttp.ClientTimeout(total=FETCH_TIMEOUT)
            ) as response:
                response.raise_for_status()
                content = bytearray()
                async for chunk in response.content.iter_chunked(65536):
                    content += chunk
                    if len(content) > MAX_BYTES:
                        raise ValueError("the picture is too large")
                return bytes(content)
        path = unquote(parts.path)
        if found := UPLOADED.match(path):
            return await self.hass.async_add_executor_job(
                _read_file, Path(self.hass.config.path("image")), f"{found[1]}/original"
            )
        if path.startswith("/local/"):
            return await self.hass.async_add_executor_job(
                _read_file, Path(self.hass.config.path("www")), path.removeprefix("/local/")
            )
        return None


def _read_file(folder: Path, name: str) -> bytes:
    path = (folder / name).resolve()
    if not path.is_relative_to(folder.resolve()):
        raise ValueError(f"{name} is outside of {folder}")
    if path.stat().st_size > MAX_BYTES:
        raise ValueError("the picture is too large")
    return path.read_bytes()


def picture_store(hass: HomeAssistant) -> PictureStore:
    """The store shared by all decks and previews."""
    if DATA_PICTURES not in hass.data:
        hass.data[DATA_PICTURES] = PictureStore(hass)
    return hass.data[DATA_PICTURES]
