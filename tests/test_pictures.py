"""Pictures of entities on keys: cameras, album art, image entities, people."""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
from datetime import timedelta
import io
from pathlib import Path
from typing import Any

from homeassistant.core import HomeAssistant
from homeassistant.util import dt as dt_util
from PIL import Image
import pytest
from pytest_homeassistant_custom_component.common import async_fire_time_changed
from pytest_homeassistant_custom_component.test_util.aiohttp import AiohttpClientMocker

from custom_components.stream_assistant import pictures
from custom_components.stream_assistant.capabilities import find_capabilities
from custom_components.stream_assistant.display import blink_dimmed, key_visual
from custom_components.stream_assistant.layout import KEY_SCHEMA, validate_layout
from custom_components.stream_assistant.pictures import PictureStore, picture_intervals, picture_store, shrink
from custom_components.stream_assistant.preview import RenderCache
from custom_components.stream_assistant.render import KeyVisual, render_preview, render_segment

from .common import SetupEntry, virtual_entry, wait_for

RED, GREEN, BLUE = (200, 0, 0), (0, 200, 0), (0, 0, 200)


def _picture(color: tuple[int, int, int], size: tuple[int, int] = (64, 48), kind: str = "PNG") -> bytes:
    out = io.BytesIO()
    Image.new("RGB", size, color).save(out, format=kind)
    return out.getvalue()


def _near(pixel: Any, color: tuple[int, int, int], within: int = 25) -> bool:
    return all(abs(a - b) <= within for a, b in zip(pixel, color, strict=True))


def _pixel(jpeg: bytes, position: tuple[int, int]) -> Any:
    return Image.open(io.BytesIO(jpeg)).convert("RGB").getpixel(position)


class Source:
    """Stands in for the integrations that provide pictures."""

    def __init__(self) -> None:
        """Start with a red picture."""
        self.data: bytes | None = _picture(RED)
        self.error: Exception | None = None
        self.calls: list[str] = []
        self.gate: asyncio.Event | None = None

    async def read(self, _store: PictureStore, entity_id: str, _source: str) -> bytes | None:
        self.calls.append(entity_id)
        if self.gate:
            await self.gate.wait()
        if self.error:
            raise self.error
        return self.data


@pytest.fixture
def source(monkeypatch: pytest.MonkeyPatch) -> Source:
    """Pictures come from the test instead of from integrations."""
    found = Source()

    async def read(store: PictureStore, entity_id: str, source: str) -> bytes | None:
        return await found.read(store, entity_id, source)

    monkeypatch.setattr(PictureStore, "_async_read", read)
    return found


def test_pictures_are_scaled_down() -> None:
    small = Image.open(io.BytesIO(shrink(_picture(RED, (1920, 1080), "JPEG"))))
    assert small.size == (512, 288) and small.format == "JPEG"
    assert Image.open(io.BytesIO(shrink(_picture(RED)))).size == (64, 48)


def test_shortest_interval_wins() -> None:
    controls = [
        {"entity_id": "camera.door", "picture": True, "picture_interval": 30},
        {"entity_id": "camera.door", "picture": True, "picture_interval": 5},
        {"entity_id": "camera.garden", "picture": False},
        {"entity_id": None, "picture": True},
    ]
    assert picture_intervals(controls) == {"camera.door": 5}


def test_drawing() -> None:
    picture = shrink(_picture(RED))
    plain = render_preview(144, KeyVisual(picture=picture))
    assert _near(_pixel(plain, (72, 72)), RED) and _near(_pixel(plain, (72, 140)), RED)
    # Text sits on a darkened lower edge
    text = render_preview(144, KeyVisual(title="Door", picture=picture))
    assert _near(_pixel(text, (72, 40)), RED) and _pixel(text, (2, 141))[0] < 120
    # A rule's colour becomes a frame, its icon lies on the picture
    framed = render_preview(144, KeyVisual(picture=picture, frame=True, background="#0000c8", icon="lock"))
    assert _near(_pixel(framed, (3, 72)), BLUE) and not _near(_pixel(framed, (72, 72)), RED)
    dark = render_preview(144, KeyVisual(picture=picture, dimmed=True))
    assert _near(_pixel(dark, (72, 72)), (50, 0, 0))
    # The touch strip shows it in place of the icon
    segment = render_segment(200, 100, KeyVisual(title="Radio", icon="speaker", picture=picture, level=0.5))
    assert _near(_pixel(segment, (30, 40)), RED) and _near(_pixel(segment, (190, 5)), (0, 0, 0))
    # Broken data: the key is drawn without it
    assert _near(_pixel(render_preview(72, KeyVisual(picture=b"no picture")), (5, 5)), (0, 0, 0))


async def test_store_and_visual(hass: HomeAssistant, source: Source) -> None:
    store = picture_store(hass)
    key = KEY_SCHEMA({"entity_id": "media_player.radio", "picture": True})
    hass.states.async_set("media_player.radio", "playing", {"entity_picture": "/api/x?cache=1"})
    # Not there yet: the key looks as usual
    assert key_visual(hass, key).picture is None and key_visual(hass, key).icon == "play"
    assert await store.async_update("media_player.radio", 10)
    visual = key_visual(hass, key)
    assert visual.picture and visual.icon is None
    assert key_visual(hass, {**key, "picture": False}).picture is None

    # Fetched again only when the entity says so; the old one stays until the new one is there
    assert not await store.async_update("media_player.radio", 0)
    source.data = _picture(GREEN)
    hass.states.async_set("media_player.radio", "playing", {"entity_picture": "/api/x?cache=2"})
    assert key_visual(hass, key).picture == visual.picture
    assert await store.async_update("media_player.radio", 10)
    assert key_visual(hass, key).picture != visual.picture
    assert source.calls == ["media_player.radio"] * 2

    # Nothing plays any more
    hass.states.async_set("media_player.radio", "off")
    assert key_visual(hass, key).picture is None
    assert await store.async_update("media_player.radio", 10)
    assert not await store.async_update("media_player.radio", 10)


async def test_rules_on_pictures(hass: HomeAssistant, source: Source) -> None:
    hass.states.async_set("camera.door", "idle")
    await picture_store(hass).async_update("camera.door", 10)
    rule = {"operator": "is", "value": "idle", "color": "#0000c8", "icon": "mdi:bell", "blink": True}
    visual = key_visual(hass, KEY_SCHEMA({"entity_id": "camera.door", "picture": True, "rules": [rule]}))
    assert visual.frame and visual.blink and visual.icon == "bell"
    dimmed = blink_dimmed(visual)
    assert dimmed.dimmed and dimmed.picture == visual.picture


async def test_failures(hass: HomeAssistant, source: Source, monkeypatch: pytest.MonkeyPatch) -> None:
    store = picture_store(hass)
    hass.states.async_set("camera.door", "idle")
    hass.states.async_set("person.remo", "home", {"entity_picture": "/local/x.png"})
    assert await store.async_update("camera.door", 0)
    # One missed snapshot keeps the last picture, the next one takes it away
    source.error = RuntimeError("camera is asleep")
    assert not await store.async_update("camera.door", 0)
    assert store.get(hass.states.get("camera.door"))
    assert await store.async_update("camera.door", 0)
    assert store.get(hass.states.get("camera.door")) is None

    # Others are tried again after a while
    assert not await store.async_update("person.remo", 0)
    asked = len(source.calls)
    assert not await store.async_update("person.remo", 0)
    assert len(source.calls) == asked
    source.error = None
    monkeypatch.setattr(pictures, "RETRY_SECONDS", 0)
    assert await store.async_update("person.remo", 0)
    # Not a picture
    source.data = b"<svg/>"
    hass.states.async_set("person.remo", "home", {"entity_picture": "/local/y.svg"})
    assert await store.async_update("person.remo", 0)
    assert store.get(hass.states.get("person.remo")) is None


async def test_one_fetch_for_all_decks(hass: HomeAssistant, source: Source, monkeypatch: pytest.MonkeyPatch) -> None:
    store = picture_store(hass)
    hass.states.async_set("camera.door", "idle")
    source.gate = asyncio.Event()
    first = hass.async_create_task(store.async_update("camera.door", 10))
    second = hass.async_create_task(store.async_update("camera.door", 10))
    await wait_for(lambda: bool(source.calls))
    # The deck that asked first turned the page
    first.cancel()
    source.gate.set()
    assert await second
    assert source.calls == ["camera.door"]
    assert not await store.async_update("camera.door", 10)

    monkeypatch.setattr(pictures, "MAX_PICTURES", 1)
    hass.states.async_set("image.map", "2026-12-27T10:00:00+00:00", {"entity_picture": "/api/image_proxy/image.map"})
    await store.async_update("image.map", 10)
    assert list(store._pictures) == ["image.map"]
    hass.states.async_set("image.map", "unknown")
    assert store.get(hass.states.get("image.map")) is None


async def test_preview_waits_for_pictures(hass: HomeAssistant, source: Source, monkeypatch: pytest.MonkeyPatch) -> None:
    hass.states.async_set("camera.door", "idle")
    model = find_capabilities("grid_2x1")
    assert model
    page = {
        "keys": {"0": KEY_SCHEMA({"entity_id": "camera.door", "picture": True, "title": " ", "second_line": "none"})}
    }
    cache = RenderCache(hass)
    images = await cache.async_page_preview(model, page)
    assert _near(_pixel(images[0], (72, 72)), RED)
    # Snapshots do not fill the cache; the empty key does
    assert len(cache._cache) == 1

    # A slow camera does not hold the preview up
    monkeypatch.setattr(pictures, "PREVIEW_TIMEOUT", 0.05)
    source.gate = asyncio.Event()
    hass.states.async_set("camera.slow", "idle")
    page["keys"]["0"]["entity_id"] = "camera.slow"
    images = await cache.async_page_preview(model, page)
    assert not _near(_pixel(images[0], (72, 72)), RED)
    source.gate.set()
    await wait_for(lambda: bool(picture_store(hass).get(hass.states.get("camera.slow"))))


async def test_deck_follows_cameras_while_watched(hass: HomeAssistant, setup_entry: SetupEntry, source: Source) -> None:
    entry = await setup_entry(virtual_entry(2, 1))
    device = entry.runtime_data
    transport = device.transport
    hass.states.async_set("camera.door", "idle")
    key = {"entity_id": "camera.door", "picture": True, "picture_interval": 60, "title": " ", "second_line": "none"}
    layout = {
        "pages": [
            {"id": "main", "name": "Main", "keys": {"0": key}},
            {"id": "empty", "name": "Empty", "parent": "main", "keys": {}},
        ]
    }

    def shows(color: tuple[int, int, int]) -> Callable[[], bool]:
        return lambda: 0 in transport.images and _near(_pixel(transport.images[0], (72, 72)), color)

    # Nobody looks at the panel: the camera is left alone
    await device.async_set_layout(validate_layout(layout, device.model.key_count))
    await wait_for(lambda: device._pictures_paused)
    assert not source.calls

    unsubscribe = transport.subscribe(lambda _kind, _index: None)
    await wait_for(shows(RED))
    assert len(source.calls) == 1

    async def next_snapshot(seconds: int) -> None:
        # The store measures the picture's age on its own clock
        picture_store(hass)._pictures["camera.door"].fetched -= 60
        async_fire_time_changed(hass, dt_util.utcnow() + timedelta(seconds=seconds))

    source.data = _picture(GREEN)
    await next_snapshot(61)
    await wait_for(shows(GREEN))

    # Display off: no new snapshots until it lights up again
    asked = len(source.calls)
    await device.async_set_brightness(0)
    source.data = _picture(BLUE)
    await next_snapshot(125)
    await wait_for(lambda: device._pictures_paused)
    assert len(source.calls) == asked
    await device.async_set_brightness(100)
    await wait_for(shows(BLUE))

    # Another page: the camera is not asked any more
    await device.async_show_page("empty")
    assert not device._unsub_cameras
    unsubscribe()


async def test_deck_follows_album_art(hass: HomeAssistant, setup_entry: SetupEntry, source: Source) -> None:
    entry = await setup_entry(virtual_entry(2, 1))
    device = entry.runtime_data
    device.transport.subscribe(lambda _kind, _index: None)
    hass.states.async_set("media_player.radio", "playing", {"entity_picture": "/a"})
    key = {"entity_id": "media_player.radio", "picture": True, "title": " ", "second_line": "none"}
    layout = {"pages": [{"id": "main", "name": "Main", "keys": {"1": key}}]}
    await device.async_set_layout(validate_layout(layout, device.model.key_count))
    images = device.transport.images
    await wait_for(lambda: 1 in images and _near(_pixel(images[1], (72, 72)), RED))
    source.data = _picture(GREEN)
    hass.states.async_set("media_player.radio", "playing", {"entity_picture": "/b"})
    await wait_for(lambda: _near(_pixel(images[1], (72, 72)), GREEN))


async def test_reading_files_and_urls(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    hass.config.config_dir = str(tmp_path)
    upload = "0123456789abcdef0123456789abcdef"
    (tmp_path / "image" / upload).mkdir(parents=True)
    (tmp_path / "image" / upload / "original").write_bytes(b"uploaded")
    (tmp_path / "www").mkdir()
    (tmp_path / "www" / "me too.png").write_bytes(b"local")
    (tmp_path / "secrets.yaml").write_bytes(b"secret")
    aioclient_mock.get("https://example.com/me.png", content=b"remote")
    store = picture_store(hass)

    read: Callable[[str], Awaitable[bytes | None]] = lambda url: store._async_read("person.remo", url)  # noqa: E731
    assert await read(f"/api/image/serve/{upload}/512x512") == b"uploaded"
    assert await read("/local/me%20too.png?v=2") == b"local"
    assert await read("https://example.com/me.png") == b"remote"
    assert await read("/api/something/else") is None
    with pytest.raises(ValueError, match="outside"):
        await read("/local/../secrets.yaml")
    monkeypatch.setattr(pictures, "MAX_BYTES", 3)
    for url in ("/local/me%20too.png", "https://example.com/me.png"):
        with pytest.raises(ValueError, match="too large"):
            await read(url)


async def test_reading_from_components(hass: HomeAssistant, monkeypatch: pytest.MonkeyPatch) -> None:
    """Media players and image entities are asked directly, as Home Assistant's own views do."""
    from homeassistant.components import image, media_player
    from homeassistant.components.image import Image as HaImage

    class Player:
        async def async_get_media_image(self) -> tuple[bytes, str]:
            return b"cover", "image/jpeg"

    class Component:
        def get_entity(self, entity_id: str) -> Player | None:
            return Player() if entity_id == "media_player.radio" else None

    async def get_image(_hass: HomeAssistant, entity_id: str, timeout: int) -> HaImage:
        return HaImage("image/png", entity_id.encode())

    monkeypatch.setitem(hass.data, media_player.DATA_COMPONENT, Component())
    monkeypatch.setattr(image, "async_get_image", get_image)
    store = picture_store(hass)
    assert await store._async_read("media_player.radio", "/x") == b"cover"
    assert await store._async_read("media_player.other", "/x") is None
    assert await store._async_read("image.map", "x") == b"image.map"
