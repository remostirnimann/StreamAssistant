"""Timer keys: the second line counts down and the key is drawn again every second."""

from __future__ import annotations

from datetime import timedelta

from freezegun.api import FrozenDateTimeFactory
from homeassistant.core import HomeAssistant
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import async_fire_time_changed

from custom_components.stream_assistant.display import (
    _parse_duration,
    format_countdown,
    format_state,
    key_visual,
    timer_remaining,
)
from custom_components.stream_assistant.layout import KEY_SCHEMA, validate_layout

from .common import SetupEntry, virtual_entry, wait_for


def _finishing_in(seconds: float) -> str:
    return (dt_util.utcnow() + timedelta(seconds=seconds)).isoformat()


def test_countdown_format() -> None:
    assert format_countdown(timedelta(seconds=41.2)) == "0:42"
    assert format_countdown(timedelta(minutes=5)) == "5:00"
    assert format_countdown(timedelta(hours=1, seconds=5)) == "1:00:05"
    assert format_countdown(timedelta(0)) == "0:00"
    assert _parse_duration("0:01:30") == timedelta(seconds=90)
    assert _parse_duration("1 day, 2:00:00") == timedelta(days=1, hours=2)
    assert _parse_duration("x day, 2:00:00") is None
    assert _parse_duration("soon") is None
    assert _parse_duration(None) is None


async def test_timer_states(hass: HomeAssistant, freezer: FrozenDateTimeFactory) -> None:
    hass.config.language = "en"
    hass.states.async_set(
        "timer.hall", "active", {"finishes_at": _finishing_in(90), "remaining": "0:05:00", "duration": "0:05:00"}
    )
    state = hass.states.get("timer.hall")
    assert format_state(hass, state) == "1:30"
    freezer.tick(timedelta(seconds=30.5))
    assert format_state(hass, state) == "1:00"
    # Past its end (the state change to idle not yet there): never negative
    freezer.tick(timedelta(minutes=5))
    assert timer_remaining(state) == timedelta(0)

    hass.states.async_set("timer.hall", "paused", {"remaining": "0:00:42"})
    assert format_state(hass, hass.states.get("timer.hall")) == "Paused · 0:42"
    # Active without finishes_at (older or odd timers): the remaining time it reports
    hass.states.async_set("timer.hall", "active", {"remaining": "0:00:07"})
    assert format_state(hass, hass.states.get("timer.hall")) == "0:07"
    hass.states.async_set("timer.hall", "idle", {"remaining": "0:05:00"})
    assert format_state(hass, hass.states.get("timer.hall")) == "Idle"


async def test_only_running_timers_tick(hass: HomeAssistant) -> None:
    key = KEY_SCHEMA({"entity_id": "timer.hall"})
    hass.states.async_set("timer.hall", "active", {"finishes_at": _finishing_in(60)})
    visual = key_visual(hass, key)
    assert visual.ticking and visual.icon == "timer-outline" and visual.subtitle == "1:00"
    # Own text or no second line: nothing changes every second
    assert not key_visual(hass, KEY_SCHEMA({"entity_id": "timer.hall", "second_line": "none"})).ticking
    assert not key_visual(hass, KEY_SCHEMA({"entity_id": "timer.hall", "second_line": "text"})).ticking
    hass.states.async_set("timer.hall", "paused", {"remaining": "0:01:00"})
    assert not key_visual(hass, key).ticking


async def test_deck_draws_the_countdown_every_second(
    hass: HomeAssistant, setup_entry: SetupEntry, freezer: FrozenDateTimeFactory
) -> None:
    entry = await setup_entry(virtual_entry(2, 1))
    device = entry.runtime_data
    transport = device.transport
    hass.states.async_set("timer.hall", "idle", {"duration": "0:05:00"})
    layout = {"pages": [{"id": "main", "name": "Main", "keys": {"0": {"entity_id": "timer.hall"}}}]}
    validated = validate_layout(layout, device.model.key_count)
    key = validated["pages"][0]["keys"]["0"]
    await device.async_set_layout(validated)

    async def image() -> bytes:
        return await device._renderer.async_render(device.model, key_visual(hass, key), upright=False)

    await wait_for(lambda: device._tick_timer is None and 0 in transport.images)
    hass.states.async_set("timer.hall", "active", {"finishes_at": _finishing_in(10)})
    first = await image()
    await wait_for(lambda: transport.images[0] == first)
    assert device._ticking == {0} and device._tick_timer is not None

    freezer.tick(timedelta(seconds=1))
    async_fire_time_changed(hass)
    second = await image()
    assert second != first
    await wait_for(lambda: transport.images[0] == second)

    # The timer ends: no more ticking
    hass.states.async_set("timer.hall", "idle", {"duration": "0:05:00"})
    idle = await image()
    await wait_for(lambda: transport.images[0] == idle)
    assert not device._ticking and device._tick_timer is None

    # A page change and unloading stop the tick timer too
    hass.states.async_set("timer.hall", "active", {"finishes_at": _finishing_in(10)})
    await wait_for(lambda: device._tick_timer is not None)
    await device.async_show_page("main")
    await hass.async_block_till_done()
    await wait_for(lambda: device._tick_timer is not None)
    await hass.config_entries.async_unload(entry.entry_id)
    assert device._tick_timer is None
