"""Jinja templates in a key's title and second line."""

from __future__ import annotations

from unittest.mock import patch

from homeassistant.core import HomeAssistant

from custom_components.stream_assistant.display import (
    TEMPLATE_CACHE,
    control_templates,
    get_template,
    key_visual,
    render_text,
)
from custom_components.stream_assistant.layout import KEY_SCHEMA, validate_layout

from .common import SetupEntry, virtual_entry, wait_for


def _key(**values) -> dict:
    return KEY_SCHEMA(values)


async def test_render_text(hass: HomeAssistant) -> None:
    hass.states.async_set("sensor.outside", "14.2", {"unit_of_measurement": "°C"})
    hass.states.async_set("light.desk", "on", {"brightness": 128})
    key = _key(entity_id="light.desk")

    assert render_text(hass, "Plain", key) == "Plain"
    assert render_text(hass, None, key) == ""
    assert render_text(hass, "{{ states('sensor.outside') }} °C", key) == "14.2 °C"
    # entity_id is the key's own entity
    assert render_text(hass, "{{ state_attr(entity_id, 'brightness') }}", key) == "128"
    # Line breaks and runs of spaces become one space
    assert render_text(hass, "{% if is_state(entity_id, 'on') %}\n  An\n{% endif %}", key) == "An"
    assert render_text(hass, "{{ 1 / 0 }}", key) == "Template error"
    assert render_text(hass, "{{ states('sensor.missing') }}", key) == "unknown"


async def test_templates_in_the_visual(hass: HomeAssistant) -> None:
    hass.states.async_set("sensor.outside", "14.2")
    key = _key(title="{{ states('sensor.outside') }} °C", second_line="text", second_text="{{ 'x' | upper }}")
    visual = key_visual(hass, key)
    assert (visual.title, visual.subtitle) == ("14.2 °C", "X")
    assert control_templates(key) == [key["title"], key["second_text"]]
    # The custom text only counts when the second line shows it
    assert control_templates(_key(title="Fix", second_text="{{ 1 }}")) == []
    assert control_templates(None) == []
    # A key whose entity is offline still shows its rendered title
    hass.states.async_set("light.desk", "unavailable")
    assert key_visual(hass, _key(entity_id="light.desk", title="{{ 'Desk' }}")).title == "Desk"


async def test_template_cache(hass: HomeAssistant) -> None:
    first = get_template(hass, "{{ 1 }}")
    assert get_template(hass, "{{ 1 }}") is first
    with patch("custom_components.stream_assistant.display.TEMPLATE_CACHE_SIZE", 1):
        get_template(hass, "{{ 2 }}")
    assert list(hass.data[TEMPLATE_CACHE]) == ["{{ 2 }}"]


async def test_template_entities_repaint_the_key(hass: HomeAssistant, setup_entry: SetupEntry) -> None:
    entry = await setup_entry(virtual_entry(2, 1))
    device = entry.runtime_data
    transport = device.transport
    hass.states.async_set("sensor.outside", "14.2")
    layout = {
        "pages": [
            {
                "id": "main",
                "name": "Startseite",
                "keys": {
                    "0": {"title": "{{ states('sensor.outside') }} °C", "second_line": "none"},
                    "1": {"title": "Folder", "short": {"type": "page", "page": "sub"}},
                },
            },
            {"id": "sub", "name": "Sub", "parent": "main", "keys": {}},
        ]
    }
    validated = validate_layout(layout, device.model.key_count)
    await device.async_set_layout(validated)
    key = validated["pages"][0]["keys"]["0"]

    async def image() -> bytes:
        return await device._renderer.async_render(device.model, key_visual(hass, key), upright=False)

    # Rendered here: the key may still show the empty layout's image for a moment
    before = await image()
    await wait_for(lambda: transport.images.get(0) == before)
    assert len(device._unsub_texts) == 1

    # The key has no entity of its own: the template's entity alone repaints it
    hass.states.async_set("sensor.outside", "-3.5")
    after = await image()
    assert after != before
    await wait_for(lambda: transport.images[0] == after)

    # Another page has no templates; its trackers go away
    await device.async_show_page("sub")
    assert device._unsub_texts == []
    await device.async_show_page("main")
    assert len(device._unsub_texts) == 1

    # Dials repaint their strip segment
    with patch.object(device, "_schedule_repaint") as repaint:
        device._text_listener(2, True)(None, [])
        device._text_listener(1, False)(None, [])
    assert [c.args for c in repaint.call_args_list] == [([], [2]), ([1], [])]

    await hass.config_entries.async_unload(entry.entry_id)
    assert device._unsub_texts == []
