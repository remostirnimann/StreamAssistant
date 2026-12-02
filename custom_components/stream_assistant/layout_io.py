"""Export and import of layouts and templates as a file (editor, admins only).

The file is JSON:

    {
      "format": "stream_assistant_layout",
      "version": 1,
      "exported": "2026-11-29T10:00:00+00:00",
      "integration": "1.0.0",
      "items": [{"name": "Living room", "model": "mk2", "layout": {...}}],
      "images": {"3f2a9c1d0b7e.png": "<base64>"}
    }

Key images travel inside the file: in the exported layouts `image` is a name from
`images`. On import they are written below /config/www/stream_assistant/import/ and
every item becomes a template. Images that could not be read on export keep their path
and are reported on import when that path does not exist there.

The import goes over HTTP (LayoutUploadView) because a file with images can be larger
than a WebSocket message may be.
"""

from __future__ import annotations

import base64
import binascii
import hashlib
from http import HTTPStatus
import json
import logging
from pathlib import Path
import secrets
from typing import Any

from aiohttp import web
from homeassistant.components import websocket_api
from homeassistant.components.http import KEY_HASS, KEY_HASS_USER, HomeAssistantView
from homeassistant.core import HomeAssistant, callback
from homeassistant.util import dt as dt_util
import voluptuous as vol

from .capabilities import find_capabilities
from .const import VERSION
from .layout import validate_layout
from .profile_import import IMAGE_FOLDER, _note_unknown_entities, _write_images
from .templates import DATA_TEMPLATES
from .websocket import TARGET, _devices, _target, _templates

_LOGGER = logging.getLogger(__name__)

FORMAT = "stream_assistant_layout"
FORMAT_VERSION = 1
UPLOAD_URL = "/api/stream_assistant/import/layout"
MAX_FILE_BYTES = 64 * 1024 * 1024
MAX_IMAGE_BYTES = 5 * 1024 * 1024
MAX_ITEMS = 100
# Report reason for a key whose image is neither in the file nor on this host
CHANGE_IMAGE_MISSING = "image_missing"

ITEM_SCHEMA = vol.Schema(
    {
        vol.Required("name"): vol.All(str, vol.Length(min=1, max=60)),
        vol.Required("model"): str,
        vol.Required("layout"): dict,
    },
    extra=vol.REMOVE_EXTRA,
)
FILE_SCHEMA = vol.Schema(
    {
        vol.Required("format"): FORMAT,
        vol.Required("version"): vol.All(int, vol.Range(min=1, max=FORMAT_VERSION)),
        vol.Required("items"): vol.All([ITEM_SCHEMA], vol.Length(min=1, max=MAX_ITEMS)),
        vol.Optional("images", default=dict): {str: str},
    },
    extra=vol.REMOVE_EXTRA,
)


class LayoutFileError(Exception):
    """The uploaded file is not a layout file this version can read; str() is the reason code."""


@callback
def async_register(hass: HomeAssistant) -> None:
    """Register the export command and the upload view."""
    websocket_api.async_register_command(hass, ws_export)
    hass.http.register_view(LayoutUploadView())


def _controls(layout: dict[str, Any]) -> list[dict[str, Any]]:
    return [
        control for page in layout["pages"] for kind in ("keys", "dials") for control in page.get(kind, {}).values()
    ]


def _read_images(hass: HomeAssistant, paths: set[str]) -> dict[str, tuple[str, bytes]]:
    """Image files that may be read, by path: (name in the file, content). Blocking."""
    found = {}
    for path in sorted(paths):
        file = Path(path)
        if not hass.config.is_allowed_path(path) or not file.is_file() or file.stat().st_size > MAX_IMAGE_BYTES:
            continue
        data = file.read_bytes()
        found[path] = (f"{hashlib.sha256(data).hexdigest()[:16]}{file.suffix.lower()}", data)
    return found


async def async_build_export(hass: HomeAssistant, items: list[tuple[str, str, dict[str, Any]]]) -> dict[str, Any]:
    """The export file for (name, model id, layout) items, images included."""
    paths = {
        control["image"] for _name, _model, layout in items for control in _controls(layout) if control.get("image")
    }
    images = await hass.async_add_executor_job(_read_images, hass, paths)
    exported = []
    for name, model, layout in items:
        layout = json.loads(json.dumps(layout))
        for control in _controls(layout):
            if (image := control.get("image")) in images:
                control["image"] = images[image][0]
        exported.append({"name": name, "model": model, "layout": {"pages": layout["pages"]}})
    return {
        "format": FORMAT,
        "version": FORMAT_VERSION,
        "exported": dt_util.utcnow().isoformat(timespec="seconds"),
        "integration": VERSION,
        "items": exported,
        "images": {name: base64.b64encode(data).decode() for name, data in images.values()},
    }


def _all_items(hass: HomeAssistant) -> list[tuple[str, str, dict[str, Any]]]:
    """Every template and every deck with a layout of its own (linked decks share their template)."""
    manager = _templates(hass)
    items = [(t["name"], t["model"], t["layout"]) for t in manager.list()]
    items += [(d.title, d.model.model_id, d.layout) for d in _devices(hass) if d.model and not d.template_id]
    return items


@websocket_api.require_admin
@websocket_api.websocket_command({vol.Required("type"): "stream_assistant/export", **TARGET, vol.Optional("all"): bool})
@websocket_api.async_response
async def ws_export(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]) -> None:
    """The export file of a deck, a template, or (all) everything."""
    if msg.get("all"):
        items = _all_items(hass)
    else:
        if (target := _target(hass, connection, msg)) is None:
            return
        manager = _templates(hass)
        template_id = target.template_id or (target.device.template_id if target.device else None)
        if template_id and (template := manager.get(template_id)):
            # A linked deck exports the template it shows, at the template's size
            items = [(template["name"], template["model"], template["layout"])]
        elif target.device and target.model:
            items = [(target.device.title, target.model.model_id, target.device.layout)]
        else:
            connection.send_error(msg["id"], websocket_api.ERR_NOT_FOUND, "No deck attached")
            return
    connection.send_result(msg["id"], await async_build_export(hass, items))


def parse_file(data: bytes) -> dict[str, Any]:
    """Check an uploaded file and return it validated (layouts not yet)."""
    try:
        content = json.loads(data)
    except (UnicodeDecodeError, json.JSONDecodeError) as err:
        raise LayoutFileError("not_layout_file") from err
    if not isinstance(content, dict) or content.get("format") != FORMAT:
        raise LayoutFileError("not_layout_file")
    if isinstance(content.get("version"), int) and content["version"] > FORMAT_VERSION:
        raise LayoutFileError("newer_version")
    try:
        return FILE_SCHEMA(content)
    except vol.Invalid as err:
        raise LayoutFileError("invalid_file") from err


async def async_import(hass: HomeAssistant, content: dict[str, Any]) -> list[dict[str, Any]]:
    """Create a template from every item of a parsed file, writing its images."""
    images: dict[str, bytes] = {}
    for name, encoded in content["images"].items():
        if "/" in name or "\\" in name or name.startswith("."):
            continue
        try:
            images[name] = base64.b64decode(encoded, validate=True)
        except (binascii.Error, ValueError):
            continue
    folder = Path(hass.config.path(*IMAGE_FOLDER, secrets.token_hex(4)))
    jobs = []
    for item in content["items"]:
        model = find_capabilities(item["model"])
        if model is None:
            raise LayoutFileError("unknown_model")
        try:
            layout = validate_layout(item["layout"], model.key_count, model.dials)
        except vol.Invalid as err:
            raise LayoutFileError("invalid_file") from err
        jobs.append((item["name"], model, layout))

    used: dict[str, bytes] = {}
    created = []
    manager = hass.data[DATA_TEMPLATES]
    for name, model, layout in jobs:
        report: list[dict[str, Any]] = []
        for page in layout["pages"]:
            for kind, controls in (("key", page["keys"]), ("dial", page["dials"])):
                for index, control in controls.items():
                    if not (image := control.get("image")):
                        continue
                    if image in images:
                        used[image] = images[image]
                        control["image"] = str(folder / image)
                    elif not await hass.async_add_executor_job(Path(image).is_file):
                        col, row = (
                            (int(index) % model.cols, int(index) // model.cols) if kind == "key" else (int(index), 0)
                        )
                        report.append(
                            {
                                "page": page["name"],
                                "control": kind,
                                "col": col,
                                "row": row,
                                "title": control.get("title", ""),
                                "action": "",
                                "reason": CHANGE_IMAGE_MISSING,
                                "skipped": False,
                                "detail": image,
                            }
                        )
        _note_unknown_entities(hass, layout, model.cols, report)
        template = await manager.async_create(name, model.model_id, layout)
        created.append(
            {
                "template_id": template["id"],
                "name": name,
                "model": model.model_id,
                "pages": len(layout["pages"]),
                "controls": sum(len(page["keys"]) + len(page["dials"]) for page in layout["pages"]),
                "images": sum(1 for c in _controls(layout) if (c.get("image") or "").startswith(str(folder))),
                "image_folder": str(folder) if used else None,
                "report": report,
            }
        )
    if used:
        await hass.async_add_executor_job(_write_images, folder, used)
    return created


class LayoutUploadView(HomeAssistantView):
    """Receives an exported layout file and turns every layout in it into a template."""

    url = UPLOAD_URL
    name = "api:stream_assistant:import:layout"

    async def post(self, request: web.Request) -> web.Response:
        """Read the "file" field of a multipart upload."""
        hass = request.app[KEY_HASS]
        if not request[KEY_HASS_USER].is_admin:
            return self.json({"error": "unauthorized"}, HTTPStatus.UNAUTHORIZED)
        try:
            data = await _read_upload(request)
            content = await hass.async_add_executor_job(parse_file, data)
            created = await async_import(hass, content)
        except LayoutFileError as err:
            return self.json({"error": str(err)}, HTTPStatus.BAD_REQUEST)
        return self.json({"templates": created})


async def _read_upload(request: web.Request) -> bytes:
    """The uploaded file, streamed, refused when larger than MAX_FILE_BYTES."""
    try:
        reader = await request.multipart()
        while (part := await reader.next()) is not None:
            if getattr(part, "name", None) != "file":
                continue
            data = bytearray()
            while chunk := await part.read_chunk(256 * 1024):  # type: ignore[union-attr]
                data += chunk
                if len(data) > MAX_FILE_BYTES:
                    raise LayoutFileError("too_large")
            return bytes(data)
    except (ValueError, AssertionError, KeyError) as err:
        raise LayoutFileError("no_file") from err
    raise LayoutFileError("no_file")
