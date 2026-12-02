"""Export and import of layouts and templates as a file."""

from __future__ import annotations

import base64
import json
from pathlib import Path
from typing import Any

from aiohttp import FormData
from homeassistant.core import HomeAssistant
import pytest

from custom_components.stream_assistant import layout_io
from custom_components.stream_assistant.layout import empty_layout, validate_layout
from custom_components.stream_assistant.templates import DATA_TEMPLATES

from .common import SetupEntry, virtual_entry

PNG = b"\x89PNG\r\n\x1a\nfake"


async def call(client, **message: Any) -> dict[str, Any]:
    await client.send_json_auto_id(message)
    return await client.receive_json()


async def _upload(client, data: bytes, field: str = "file"):
    form = FormData()
    form.add_field(field, data, filename="layout.json")
    return await client.post(layout_io.UPLOAD_URL, data=form)


def _layout(keys: dict[str, dict]) -> dict:
    layout = empty_layout()
    layout["pages"][0]["keys"] = keys
    return layout


async def test_export_and_import_round_trip(
    hass: HomeAssistant, hass_client, hass_ws_client, setup_entry: SetupEntry, tmp_path: Path
) -> None:
    hass.config.config_dir = str(tmp_path)
    hass.config.allowlist_external_dirs = {hass.config.path("www")}
    picture = Path(hass.config.path("www", "pics", "garage.PNG"))
    picture.parent.mkdir(parents=True)
    await hass.async_add_executor_job(picture.write_bytes, PNG)
    hass.states.async_set("light.kitchen", "on")

    entry = await setup_entry(virtual_entry(3, 1, title="Hall"))
    device = entry.runtime_data
    keys = {
        "0": {"title": "Garage", "image": str(picture), "entity_id": "light.kitchen"},
        "1": {"title": "Elsewhere", "image": "/etc/hostname"},
        "2": {"title": "Gone", "entity_id": "light.gone"},
    }
    await device.async_set_layout(validate_layout(_layout(keys), device.model.key_count))
    manager = hass.data[DATA_TEMPLATES]
    template = await manager.async_create(
        "Living room", "mk2", _layout({"4": {"title": "Same", "image": str(picture)}})
    )

    ws = await hass_ws_client(hass)
    # A deck with its own layout
    content = (await call(ws, type="stream_assistant/export", entry_id=device.key))["result"]
    assert (content["format"], content["version"]) == (layout_io.FORMAT, layout_io.FORMAT_VERSION)
    [item] = content["items"]
    assert (item["name"], item["model"]) == ("Hall", "grid_3x1")
    name = item["layout"]["pages"][0]["keys"]["0"]["image"]
    assert name.endswith(".png") and "/" not in name
    assert base64.b64decode(content["images"][name]) == PNG
    # Not allowed to read: the path stays and nothing is embedded
    assert item["layout"]["pages"][0]["keys"]["1"]["image"] == "/etc/hostname"
    assert len(content["images"]) == 1

    # A template, and a linked deck exports its template
    by_template = (await call(ws, type="stream_assistant/export", template_id=template["id"]))["result"]
    assert [i["name"] for i in by_template["items"]] == ["Living room"]
    await call(ws, type="stream_assistant/link", entry_id=device.key, template_id=template["id"])
    linked = (await call(ws, type="stream_assistant/export", entry_id=device.key))["result"]
    assert [(i["name"], i["model"]) for i in linked["items"]] == [("Living room", "mk2")]
    assert (await call(ws, type="stream_assistant/export", template_id="nope"))["error"]["code"] == "not_found"

    # Everything: templates plus decks with their own layout (the linked one has none)
    everything = (await call(ws, type="stream_assistant/export", all=True))["result"]
    assert [i["name"] for i in everything["items"]] == ["Living room"]

    # Import the deck's export: a new template, images written below www
    client = await hass_client()
    response = await _upload(client, json.dumps(content).encode())
    assert response.status == 200
    [result] = (await response.json())["templates"]
    assert (result["name"], result["model"], result["images"]) == ("Hall", "grid_3x1", 1)
    imported = manager.get(result["template_id"])
    path = imported["layout"]["pages"][0]["keys"]["0"]["image"]
    assert await hass.async_add_executor_job(Path(path).read_bytes) == PNG
    assert hass.config.is_allowed_path(path)
    assert result["image_folder"] == str(Path(path).parent)
    reasons = {(r["reason"], r["detail"]) for r in result["report"]}
    assert ("unknown_entity", "light.gone") in reasons
    # /etc/hostname exists on this host, so it is not reported
    assert not any(r["reason"] == layout_io.CHANGE_IMAGE_MISSING for r in result["report"])


async def test_import_reports_and_errors(
    hass: HomeAssistant, hass_client, hass_read_only_access_token: str, setup_entry: SetupEntry, tmp_path: Path
) -> None:
    hass.config.config_dir = str(tmp_path)
    await setup_entry(virtual_entry(2, 1))
    client = await hass_client()

    def file(**changes: Any) -> bytes:
        content = {
            "format": layout_io.FORMAT,
            "version": 1,
            "items": [
                {
                    "name": "Dial deck",
                    "model": "grid_2x1_d1",
                    "layout": {
                        "pages": [
                            {
                                "id": "main",
                                "name": "Home",
                                "keys": {"1": {"image": "/nowhere/x.png"}},
                                "dials": {"0": {"image": "../evil.png"}},
                            }
                        ]
                    },
                }
            ],
            "images": {"../evil.png": base64.b64encode(PNG).decode(), "bad.png": "!!"},
        }
        content.update(changes)
        return json.dumps(content).encode()

    [result] = (await (await _upload(client, file())).json())["templates"]
    missing = sorted((r["control"], r["col"], r["row"], r["detail"]) for r in result["report"])
    assert missing == [("dial", 0, 0, "../evil.png"), ("key", 1, 0, "/nowhere/x.png")]
    assert (result["images"], result["image_folder"]) == (0, None)

    async def error(data: bytes, field: str = "file") -> str:
        response = await _upload(client, data, field)
        assert response.status == 400
        return (await response.json())["error"]

    assert await error(b"\xff") == "not_layout_file"
    assert await error(b"[1]") == "not_layout_file"
    assert await error(file(version=2)) == "newer_version"
    assert await error(file(items=[])) == "invalid_file"
    assert await error(file(items=[{"name": "x", "model": "nope", "layout": {}}])) == "unknown_model"
    assert await error(file(items=[{"name": "x", "model": "mk2", "layout": {"pages": []}}])) == "invalid_file"
    assert await error(file(), field="other") == "no_file"
    assert (await client.post(layout_io.UPLOAD_URL, data=b"raw")).status == 400
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(layout_io, "MAX_FILE_BYTES", 10)
        assert await error(file()) == "too_large"

    user = await hass_client(hass_read_only_access_token)
    assert (await _upload(user, file())).status == 401


async def test_export_without_a_deck(hass: HomeAssistant, hass_ws_client, setup_entry: SetupEntry) -> None:
    entry = await setup_entry(virtual_entry(2, 1))
    device = entry.runtime_data
    device.model = None
    ws = await hass_ws_client(hass)
    assert (await call(ws, type="stream_assistant/export", entry_id=device.key))["error"]["code"] == "not_found"
