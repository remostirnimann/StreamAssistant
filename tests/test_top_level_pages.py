"""Pages without a parent: no back key, all their keys are free."""

from __future__ import annotations

import json

from aiohttp import FormData
from homeassistant.core import HomeAssistant
from pytest_homeassistant_custom_component.common import async_mock_service

from custom_components.stream_assistant import layout_io
from custom_components.stream_assistant.display import page_key_slot
from custom_components.stream_assistant.layout import validate_layout
from custom_components.stream_assistant.templates import DATA_TEMPLATES

from .common import SetupEntry, virtual_entry

SCRIPT = {"type": "action", "action": "script.turn_on", "data": {"entity_id": "script.music"}}
LAYOUT = {
    "pages": [
        {"id": "main", "name": "Startseite", "keys": {"0": {"short": {"type": "page", "page": "music"}}}},
        {
            "id": "music",
            "name": "Musik",
            "parent": None,
            "keys": {"0": {"title": "Play", "short": SCRIPT}, "1": {"short": {"type": "back"}}},
        },
        {"id": "radio", "name": "Radio", "parent": "music", "keys": {"0": {"title": "Hidden", "short": SCRIPT}}},
    ]
}


def _parents(layout: dict) -> dict[str, str | None]:
    return {page["id"]: page["parent"] for page in layout["pages"]}


PARENTS = {"main": None, "music": None, "radio": "music"}


def test_first_key() -> None:
    _, music, radio = validate_layout(LAYOUT, 8)["pages"]
    key, is_back = page_key_slot(music, 0)
    assert key is not None and key["title"] == "Play" and not is_back
    assert page_key_slot(radio, 0) == (None, True)


async def test_on_a_deck(hass: HomeAssistant, setup_entry: SetupEntry) -> None:
    calls = async_mock_service(hass, "script", "turn_on")
    entry = await setup_entry(virtual_entry(4, 2))
    device = entry.runtime_data
    await device.async_set_layout(validate_layout(LAYOUT, device.model.key_count))

    async def tap(index: int) -> None:
        device.transport.press(index, True)
        device.transport.press(index, False)
        await hass.async_block_till_done()

    await tap(0)
    assert device.current_page == "music" and not calls
    # The first key runs its own action and stays on the page
    await tap(0)
    assert len(calls) == 1 and device.current_page == "music"

    # In a folder below it the first key goes back to it
    await device.async_show_page("radio")
    await tap(0)
    assert len(calls) == 1 and device.current_page == "music"

    # A back action has no page above to go to
    await tap(1)
    assert device.current_page == "main"

    # Stored and loaded again
    await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    assert entry.runtime_data is not device
    assert _parents(entry.runtime_data.layout) == PARENTS


async def test_templates_and_layout_files(
    hass: HomeAssistant, hass_client, hass_ws_client, setup_entry: SetupEntry
) -> None:
    entry = await setup_entry(virtual_entry(4, 2))
    device = entry.runtime_data
    manager = hass.data[DATA_TEMPLATES]
    template = await manager.async_create("Living room", "mk2", validate_layout(LAYOUT, 15))
    ws = await hass_ws_client(hass)

    async def call(**message):
        await ws.send_json_auto_id(message)
        response = await ws.receive_json()
        assert response["success"], response
        return response["result"]

    # Linked to a deck with another grid, the first key stays the first key
    assert await call(type="stream_assistant/link", entry_id=device.key, template_id=template["id"]) == {"dropped": 0}
    deck = (await call(type="stream_assistant/layout/get", entry_id=device.key))["layout"]
    assert _parents(deck) == PARENTS
    assert deck["pages"][1]["keys"]["0"]["title"] == "Play"

    # Edited on the deck and written back into the template
    deck["pages"][1]["keys"]["0"]["title"] = "Pause"
    deck["pages"].append({"id": "new", "name": "New", "parent": None, "keys": {}})
    await call(type="stream_assistant/layout/save", entry_id=device.key, layout=deck)
    stored = manager.get(template["id"])["layout"]
    assert _parents(stored) == {**PARENTS, "new": None}
    assert stored["pages"][1]["keys"]["0"]["title"] == "Pause"

    # Out to a file and back in
    content = await call(type="stream_assistant/export", template_id=template["id"])
    form = FormData()
    form.add_field("file", json.dumps(content).encode(), filename="layout.json")
    response = await (await hass_client()).post(layout_io.UPLOAD_URL, data=form)
    [result] = (await response.json())["templates"]
    imported = manager.get(result["template_id"])["layout"]
    assert _parents(imported) == {**PARENTS, "new": None}
    assert imported["pages"][1]["keys"]["0"]["title"] == "Pause"
