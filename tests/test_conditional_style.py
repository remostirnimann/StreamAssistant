"""Conditional style: rules that change colour, icon and blinking by state or threshold."""

from __future__ import annotations

from datetime import timedelta

from freezegun.api import FrozenDateTimeFactory
from homeassistant.core import HomeAssistant
import pytest
from pytest_homeassistant_custom_component.common import async_fire_time_changed
import voluptuous as vol

from custom_components.stream_assistant.display import (
    blink_dimmed,
    control_entities,
    key_visual,
    rule_matches,
)
from custom_components.stream_assistant.layout import KEY_SCHEMA, MAX_RULES, validate_layout
from custom_components.stream_assistant.render import KeyVisual

from .common import SetupEntry, virtual_entry, wait_for


def _key(**values) -> dict:
    return KEY_SCHEMA(values)


def _rule(**values) -> dict:
    return _key(rules=[values])["rules"][0]


async def test_rule_conditions(hass: HomeAssistant) -> None:
    hass.states.async_set("sensor.temp", "25.5", {"unit_of_measurement": "°C"})
    hass.states.async_set("climate.room", "heat", {"current_temperature": 19})
    hass.states.async_set("binary_sensor.window", "on")
    hass.states.async_set("sensor.gone", "unavailable")

    assert rule_matches(hass, _rule(operator="above", value="25"), "sensor.temp")
    assert not rule_matches(hass, _rule(operator="below", value="25"), "sensor.temp")
    # Decimal comma, as typed in German
    assert rule_matches(hass, _rule(operator="below", value="25,6"), "sensor.temp")
    assert rule_matches(hass, _rule(operator="is", value="25.50"), "sensor.temp")
    # Text compares without case and surrounding spaces
    assert rule_matches(hass, _rule(entity_id="climate.room", value=" HEAT "), None)
    assert rule_matches(hass, _rule(entity_id="climate.room", operator="is_not", value="off"), None)
    assert rule_matches(
        hass, _rule(entity_id="climate.room", attribute="current_temperature", operator="below", value=20), None
    )
    # Missing attribute, text against a number, no entity: never
    assert not rule_matches(hass, _rule(entity_id="climate.room", attribute="humidity", value="1"), None)
    assert not rule_matches(hass, _rule(entity_id="climate.room", operator="above", value="1"), None)
    assert not rule_matches(hass, _rule(operator="is", value="on"), None)
    # Unavailable, unknown or missing: only rules that ask for exactly that
    assert not rule_matches(hass, _rule(entity_id="sensor.gone", operator="is_not", value="on"), None)
    assert not rule_matches(hass, _rule(entity_id="sensor.gone", operator="below", value="99"), None)
    assert not rule_matches(hass, _rule(entity_id="sensor.gone", attribute="x", value="unavailable"), None)
    assert rule_matches(hass, _rule(entity_id="sensor.gone", value="Unavailable"), None)
    assert not rule_matches(hass, _rule(entity_id="sensor.gone", value="unknown"), None)
    assert not rule_matches(hass, _rule(entity_id="sensor.gone", operator="is_not", value="unavailable"), None)
    assert rule_matches(hass, _rule(entity_id="sensor.gone", operator="is_not", value="unknown"), None)
    assert rule_matches(hass, _rule(entity_id="sensor.missing", value="unavailable"), None)
    hass.states.async_set("sensor.new", "unknown")
    assert rule_matches(hass, _rule(entity_id="sensor.new", value="unknown"), None)
    # An entity that is there is not "unavailable"
    assert rule_matches(hass, _rule(entity_id="climate.room", operator="is_not", value="unavailable"), None)
    assert not rule_matches(hass, _rule(entity_id="climate.room", value="unavailable"), None)
    assert rule_matches(hass, _rule(entity_id="binary_sensor.window", value="on"), "sensor.temp")


async def test_first_matching_rule_changes_the_look(hass: HomeAssistant) -> None:
    hass.states.async_set("light.desk", "on")
    hass.states.async_set("binary_sensor.window", "on")
    key = _key(
        entity_id="light.desk",
        rules=[
            {"entity_id": "binary_sensor.window", "value": "off", "color": "#000001"},
            {
                "entity_id": "binary_sensor.window",
                "value": "on",
                "color": "#c62828",
                "icon": "mdi:window-open",
                "blink": True,
            },
            {"value": "on", "color": "#00ff00"},
        ],
    )
    visual = key_visual(hass, key)
    assert visual.background == "#c62828" and visual.icon == "window-open" and visual.blink
    # Unset parts stay as the key has them
    assert visual.title == "light.desk" and visual.foreground is None

    hass.states.async_set("binary_sensor.window", "unavailable")
    visual = key_visual(hass, key)
    assert visual.background == "#00ff00" and visual.icon == "lightbulb-on" and not visual.blink
    assert control_entities(key) == {"light.desk", "binary_sensor.window"}
    assert control_entities(None) == set()
    # A key without an entity can still follow another one
    assert control_entities(_key(rules=[{"value": "on"}])) == set()


async def test_rules_for_an_offline_key(hass: HomeAssistant) -> None:
    """A key whose own entity is gone keeps its offline look, but rules can change it."""
    hass.states.async_set("switch.kvm", "unavailable")
    key = _key(
        entity_id="switch.kvm",
        title="KVM",
        rules=[{"value": "unavailable", "icon": "mdi:lan-disconnect", "text_color": "#9e9e9e"}],
    )
    visual = key_visual(hass, key)
    assert (visual.icon, visual.foreground, visual.background) == ("lan-disconnect", "#9e9e9e", "#3a3a3a")
    assert visual.subtitle and visual.title == "KVM"

    # Back online: the rule no longer applies
    hass.states.async_set("switch.kvm", "on")
    assert key_visual(hass, key).icon != "lan-disconnect"
    # Without rules the offline look stays as it was
    hass.states.async_set("switch.kvm", "unavailable")
    plain = key_visual(hass, _key(entity_id="switch.kvm", title="KVM"))
    assert (plain.icon, plain.foreground) == ("toggle-switch", "#9aa3ad")


def test_blink_dimmed_and_schema() -> None:
    dimmed = blink_dimmed(KeyVisual(background="#c08040", blink=True))
    assert dimmed.background == "#302010" and not dimmed.blink
    with pytest.raises(vol.Invalid):
        _key(rules=[{"operator": "between"}])
    with pytest.raises(vol.Invalid):
        _key(rules=[{}] * (MAX_RULES + 1))
    assert _rule(value=25)["value"] == "25"


async def test_rule_entity_repaints_and_blinks(
    hass: HomeAssistant, setup_entry: SetupEntry, freezer: FrozenDateTimeFactory
) -> None:
    entry = await setup_entry(virtual_entry(2, 1))
    device = entry.runtime_data
    transport = device.transport
    hass.states.async_set("binary_sensor.window", "off")
    layout = {
        "pages": [
            {
                "id": "main",
                "name": "Startseite",
                "keys": {
                    "0": {
                        "title": "Fenster",
                        "rules": [
                            {"entity_id": "binary_sensor.window", "value": "on", "color": "#c62828", "blink": True}
                        ],
                    }
                },
            }
        ]
    }
    validated = validate_layout(layout, device.model.key_count)
    await device.async_set_layout(validated)

    # The images the key should show, rendered here: the key may still show the empty
    # layout's image for a moment, so waiting for "some image" is not enough
    async def image(window: str, dimmed: bool = False) -> bytes:
        hass.states.async_set("binary_sensor.window", window)
        visual = key_visual(hass, validated["pages"][0]["keys"]["0"])
        hass.states.async_set("binary_sensor.window", "off")
        return await device._renderer.async_render(
            device.model, blink_dimmed(visual) if dimmed else visual, upright=False
        )

    plain, lit, dark = await image("off"), await image("on"), await image("on", dimmed=True)
    assert len({plain, lit, dark}) == 3
    await wait_for(lambda: transport.images.get(0) == plain)

    # The rule's entity is followed although the key has none of its own
    hass.states.async_set("binary_sensor.window", "on")
    await wait_for(lambda: transport.images[0] == lit)
    assert device._blinking == {0}

    freezer.tick(timedelta(seconds=1))
    async_fire_time_changed(hass)
    await wait_for(lambda: transport.images[0] == dark)
    freezer.tick(timedelta(seconds=1))
    async_fire_time_changed(hass)
    await wait_for(lambda: transport.images[0] == lit)

    # Condition over: the key stops blinking and the timer ends
    hass.states.async_set("binary_sensor.window", "off")
    await wait_for(lambda: transport.images[0] == plain)
    assert not device._blinking and device._blink_timer is None

    # Changing page ends blinking too
    hass.states.async_set("binary_sensor.window", "on")
    await wait_for(lambda: device._blink_timer is not None)
    await device.async_show_page("main")
    await hass.async_block_till_done()
    await wait_for(lambda: device._blink_timer is not None)
    await hass.config_entries.async_unload(entry.entry_id)
    assert device._blink_timer is None
