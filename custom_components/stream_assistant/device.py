"""Runtime object for one deck (behind a dock or bridge, or virtual): connection, layout, live key images, key actions."""

from __future__ import annotations

import asyncio
from collections.abc import Callable, Hashable
import copy
from dataclasses import dataclass
from datetime import datetime, timedelta
import json
import logging
import secrets
import time
from typing import Any, NamedTuple, Self

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_HOST, CONF_MAC
from homeassistant.core import CALLBACK_TYPE, Event, EventStateChangedData, HomeAssistant, callback
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.dispatcher import async_dispatcher_send
from homeassistant.helpers.event import (
    TrackTemplate,
    TrackTemplateResult,
    async_call_later,
    async_track_state_change_event,
    async_track_template_result,
    async_track_time_interval,
)
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util
import voluptuous as vol

from .actions import adjust_call, async_run_action, async_run_adjust, async_run_sequence
from .behavior import BehaviorController
from .capabilities import DeckCapabilities, find_capabilities, grid_capabilities
from .const import (
    CONF_COLS,
    CONF_DECK_PRODUCT_ID,
    CONF_DECK_SERIAL,
    CONF_DOCK_SERIAL,
    CONF_KIND,
    CONF_ROWS,
    CONFIRM_SECONDS,
    DIAL_BASE_SECONDS,
    DIAL_SETTLE_SECONDS,
    DOMAIN,
    DOUBLE_PRESS_SECONDS,
    EVENT_DOUBLE_PRESS,
    EVENT_LONG_PRESS,
    EVENT_PRESSED,
    EVENT_RELEASED,
    EVENT_ROTATE_LEFT,
    EVENT_ROTATE_RIGHT,
    EVENT_SHORT_PRESS,
    EVENT_SWIPE_LEFT,
    EVENT_SWIPE_RIGHT,
    EVENT_TAP,
    KIND_BRIDGE,
    KIND_DOCK,
    KIND_VIRTUAL,
    LONG_PRESS_SECONDS,
    VERSION,
    signal_button,
    signal_dial,
    signal_key,
    signal_state,
    signal_touch,
)
from .display import (
    blink_dimmed,
    confirm_visual,
    control_entities,
    control_templates,
    get_template,
    page_dial_visual,
    page_key_slot,
    page_key_visual,
    template_variables,
)
from .layout import (
    ACTION_BACK,
    ACTION_NONE,
    ACTION_PAGE,
    ACTION_SEQUENCE,
    KEY_SCHEMA,
    ROOT_PAGE_ID,
    ROTATE_ACTIONS,
    ROTATE_ADJUST,
    SECOND_LINE_NONE,
    empty_layout,
    merge_into_template,
    migrate_v1,
    remap_layout,
    validate_layout,
)
from .pictures import CAMERA, picture_entity, picture_intervals, picture_store
from .preview import RenderCache
from .protocol import find_model
from .protocol.bridge import BridgeDevice, TouchEvent
from .render import KeyVisual
from .templates import DATA_TEMPLATES
from .transport import AttachedDeck, DeckTransport, NetworkDockTransport, TransportError, VirtualTransport

_LOGGER = logging.getLogger(__name__)

STORAGE_VERSION = 2
SAVE_DELAY = 2
DEFAULT_BRIGHTNESS = 70
BACK_ACTION = {"type": ACTION_BACK}
NO_ACTION = {"type": ACTION_NONE}
# Detents of one turn that run "actions" one by one; more are dropped
MAX_ROTATE_ACTIONS = 5
# Touch strips can lose their images without notice (seen on a + XL behind the Network Dock), and a
# segment is otherwise only painted when it changes: paint them again after connecting, then regularly
STRIP_SETTLE_SECONDS = 3
STRIP_REFRESH_INTERVAL = timedelta(seconds=60)
# The events a test press from the editor fires, as the real gesture would
_SHORT_EVENTS = (EVENT_PRESSED, EVENT_RELEASED, EVENT_SHORT_PRESS)
SIMULATED_EVENTS = {
    "short": _SHORT_EVENTS,
    "long": (EVENT_PRESSED, EVENT_LONG_PRESS, EVENT_RELEASED),
    "double": (*_SHORT_EVENTS, EVENT_PRESSED, EVENT_DOUBLE_PRESS, EVENT_RELEASED, EVENT_SHORT_PRESS),
}

# runtime_data: the deck of a dock or virtual panel, or the hub of a bridge (see bridge_hub.py)
type StreamAssistantConfigEntry = ConfigEntry[Any]


class PressActions(NamedTuple):
    """What pressing a key or dial runs."""

    short: dict[str, Any] = NO_ACTION
    long: dict[str, Any] = NO_ACTION
    double: dict[str, Any] = NO_ACTION

    @classmethod
    def of(cls, control: dict[str, Any] | None) -> Self:
        """The actions of a key or dial; older stored layouts have no double press."""
        return cls(control["short"], control["long"], control.get("double", NO_ACTION)) if control else cls()


@dataclass(frozen=True, slots=True)
class BridgeDeckSpec:
    """A deck behind a Stream Assistant Bridge; several share one config entry."""

    device: BridgeDevice
    capabilities: DeckCapabilities
    transport: DeckTransport
    # Device registry id of the bridge, the deck's via_device
    hub_device_id: str
    # Unique per bridge and deck; prefix of the entity unique ids
    unique_id: str


class LayoutStore(Store[dict[str, Any]]):
    """Layout storage with migration from the set_key-only version 1."""

    async def _async_migrate_func(
        self, old_major_version: int, old_minor_version: int, old_data: dict[str, Any]
    ) -> dict[str, Any]:
        if old_major_version == 1:
            return migrate_v1(old_data)
        return old_data


def _layout_store(hass: HomeAssistant, key: str) -> LayoutStore:
    return LayoutStore(hass, STORAGE_VERSION, f"{DOMAIN}.{key}")


def deck_key(entry_id: str, bridge_device_id: str | None = None) -> str:
    """Address of a deck: the entry id, plus the device id for bridge decks."""
    return f"{entry_id}.{bridge_device_id}" if bridge_device_id else entry_id


async def async_remove_layout(hass: HomeAssistant, key: str) -> None:
    """Delete the stored layout of a removed deck."""
    await _layout_store(hass, key).async_remove()


# Half a blink: lit, then dimmed for as long
BLINK_INTERVAL = timedelta(seconds=0.8)
# Keys counting down (running timers) are drawn again this often
TICK_INTERVAL = timedelta(seconds=1)


class StreamAssistantDevice:
    """One deck: behind a Network Dock (which may be empty), behind a bridge, or virtual."""

    def __init__(
        self, hass: HomeAssistant, entry: StreamAssistantConfigEntry, bridge: BridgeDeckSpec | None = None
    ) -> None:
        """Initialize."""
        self.hass = hass
        self.entry = entry
        self.bridge = bridge
        self.kind = KIND_BRIDGE if bridge else entry.data.get(CONF_KIND, KIND_DOCK)
        self.virtual = self.kind == KIND_VIRTUAL
        # Address in signals, storage and the editor's WebSocket API
        self.key = deck_key(entry.entry_id, bridge.device.id if bridge else None)
        self.transport: DeckTransport
        self.dock_serial: str | None
        self.deck_serial: str | None = entry.data.get(CONF_DECK_SERIAL)
        # The model is fixed per config entry so the key entities exist even while offline
        self.model: DeckCapabilities | None
        self._dock_device_id: str | None = None
        if bridge:
            found = bridge.device
            self.transport = bridge.transport
            self.dock_serial = None
            self.deck_serial = bridge.unique_id
            self.model = bridge.capabilities
            self._dock_device_id = bridge.hub_device_id
            self.brightness = 100 if found.virtual else DEFAULT_BRIGHTNESS
        elif self.virtual:
            assert self.deck_serial
            self.model = grid_capabilities(entry.data[CONF_COLS], entry.data[CONF_ROWS])
            self.transport = VirtualTransport(self.deck_serial, self.model, VERSION)
            self.dock_serial = None
            # A screen at 70 % looks broken; there is no LED wear to save
            self.brightness = 100
        else:
            self.transport = NetworkDockTransport(entry.data[CONF_HOST])
            self.dock_serial = entry.data[CONF_DOCK_SERIAL]
            product_id = entry.data.get(CONF_DECK_PRODUCT_ID)
            hardware = find_model(product_id) if product_id else None
            self.model = find_capabilities(hardware.model_id) if hardware else None
            self.brightness = DEFAULT_BRIGHTNESS
        self.templates = hass.data[DATA_TEMPLATES]
        # What the deck shows: the own layout, or the linked template's (fitted to this model)
        self.layout: dict[str, Any] = empty_layout()
        self._own_layout: dict[str, Any] = empty_layout()
        self.template_id: str | None = None
        # Keys of the template that do not fit this deck's grid
        self.template_dropped = 0
        self._unsub_template: CALLBACK_TYPE | None = None
        # Bumped on every change; the editor sends it back to detect stale saves.
        # The random prefix keeps revisions from before a restart from matching.
        self._revision_prefix = secrets.token_hex(4)
        self._revision_counter = 0
        self.current_page = ROOT_PAGE_ID

        self._store = _layout_store(hass, self.key)
        # Keys are ints, dials ("dial", index): both are pressed the same way
        self._long_press_timers: dict[Hashable, CALLBACK_TYPE] = {}
        self._short_done: set[Hashable] = set()
        # Short presses that wait for a possible second one: the action, if it needs
        # confirmation, and the timer's cancel
        self._short_waiting: dict[Hashable, tuple[dict[str, Any], bool, CALLBACK_TYPE]] = {}
        # When keys and dials were last pressed shortly, and those now down for a double press
        self._short_at: dict[Hashable, float] = {}
        self._doubled: set[Hashable] = set()
        # Running sequences by their steps: pressing again starts them over
        self._sequences: dict[str, asyncio.Task[None]] = {}
        # Keys and dials waiting for the second press: the action to run and the timer's cancel
        self._confirming: dict[Hashable, tuple[dict[str, Any], CALLBACK_TYPE]] = {}
        self._unsub_states: CALLBACK_TYPE | None = None
        # Trackers of the Jinja titles and texts on the page shown
        self._unsub_texts: list[CALLBACK_TYPE] = []
        # Timers that ask the cameras on the page shown for a new picture
        self._unsub_cameras: list[CALLBACK_TYPE] = []
        # Pictures were not refreshed because nobody could see them (display off, no card open)
        self._pictures_paused = False
        # What each key (int) and strip segment (("dial", index)) should show;
        # a finished render is only sent if it still matches
        self._wanted: dict[Hashable, KeyVisual] = {}
        # Dial detents waiting to become one adjustment, and the value the last one set
        self._dial_pending: dict[int, int] = {}
        self._dial_flush: dict[int, CALLBACK_TYPE] = {}
        self._dial_base: dict[int, tuple[float, float]] = {}
        self._renderer = RenderCache(hass)
        self.behavior = BehaviorController(hass, self._apply_brightness)
        self.deck_connected_since: datetime | None = None
        # Keys and dials whose press only woke the display: their release is ignored too
        self._swallowed: set[Hashable] = set()
        # show_page with return_after: (page to return to, seconds, cancel of the timer)
        self._page_return: tuple[str, int, CALLBACK_TYPE | None] | None = None
        # Timers that paint the touch strip again while the deck is connected
        self._strip_timers: list[CALLBACK_TYPE] = []
        # Keys (int) and strip segments (("dial", index)) that blink, and the phase they are in
        self._blinking: set[Hashable] = set()
        self._blink_lit = True
        self._blink_timer: CALLBACK_TYPE | None = None
        # Keys and strip segments counting down, and the timer that draws them again
        self._ticking: set[Hashable] = set()
        self._tick_timer: CALLBACK_TYPE | None = None

    @property
    def default_title(self) -> str:
        """The deck's name before the user gave it one."""
        return self.bridge.device.name if self.bridge else self.entry.title

    @property
    def title(self) -> str:
        """Name shown in the editor and logs: the deck's name in Home Assistant, if renamed there."""
        if (device := self._deck_device()) and device.name_by_user:
            return device.name_by_user
        return self.default_title

    def _deck_device(self) -> dr.DeviceEntry | None:
        if not self.deck_serial:
            return None
        return dr.async_get(self.hass).async_get_device_by_identifier((DOMAIN, self.deck_serial), self.entry.entry_id)

    async def async_rename(self, name: str | None) -> bool:
        """Give the deck its own name, as renaming it in Home Assistant does; None or "" restores the default."""
        if (device := self._deck_device()) is None:
            return False
        dr.async_get(self.hass).async_update_device(device.id, name_by_user=(name or "").strip() or None)
        async_dispatcher_send(self.hass, signal_state(self.key))
        return True

    @property
    def layout_revision(self) -> str:
        """Identifies the current layout version."""
        return f"{self._revision_prefix}-{self._revision_counter}"

    # Device info

    @property
    def dock_connected(self) -> bool:
        """Return True while the dock is reachable."""
        return self.transport.hub_connected

    @property
    def deck_connected(self) -> bool:
        """Return True when the deck accepts commands."""
        return self.transport.deck_connected

    @property
    def dock_device_info(self) -> DeviceInfo:
        """Device info of the dock.

        The MAC connection lets Home Assistant's DHCP watcher report new
        leases of this dock (see async_step_dhcp).
        """
        info = DeviceInfo(
            identifiers={(DOMAIN, self.dock_serial)},
            manufacturer="Elgato",
            model="Stream Deck Network Dock",
            name="Stream Deck Network Dock",
            serial_number=self.dock_serial,
        )
        if mac := self.entry.data.get(CONF_MAC):
            info["connections"] = {(dr.CONNECTION_NETWORK_MAC, mac)}
        return info

    @property
    def deck_device_info(self) -> DeviceInfo:
        """Device info of the attached deck (or the virtual panel)."""
        assert self.model and self.deck_serial
        if self.virtual:
            return DeviceInfo(
                identifiers={(DOMAIN, self.deck_serial)},
                manufacturer="Stream Assistant",
                model=f"Virtual panel {self.model.name}",
                name=self.entry.title,
                sw_version=VERSION,
            )
        if self.bridge:
            found = self.bridge.device
            info = DeviceInfo(
                identifiers={(DOMAIN, self.deck_serial)},
                manufacturer=found.vendor or None,
                model=found.model or None,
                name=found.name,
                serial_number=found.serial,
                sw_version=found.firmware,
            )
        else:
            info = DeviceInfo(
                identifiers={(DOMAIN, self.deck_serial)},
                manufacturer="Elgato",
                model=self.model.name,
                name=self.model.name,
                serial_number=self.deck_serial,
            )
        if self._dock_device_id:
            info["via_device_id"] = self._dock_device_id
        return info

    # Lifecycle

    async def async_start(self) -> None:
        """Load the layout and start connecting."""
        behavior = None
        if stored := await self._store.async_load():
            try:
                self._own_layout = validate_layout({"pages": stored["pages"]}, None)
            except (vol.Invalid, KeyError, TypeError) as err:
                # Damaged or from an incompatible version: start empty instead of failing later
                _LOGGER.warning("%s: stored layout is invalid (%s), starting with an empty one", self.title, err)
                self._own_layout = empty_layout()
            grid = stored.get("grid")
            if self.model and grid and grid != [self.model.cols, self.model.rows]:
                # The grid of a virtual panel was changed: keep keys at their row and column
                self._own_layout, dropped = remap_layout(self._own_layout, grid[0], self.model.cols, self.model.rows)
                _LOGGER.info("%s: grid changed to %s, %s keys did not fit", self.title, self.model.name, dropped)
                self._store.async_delay_save(self._data_to_store, SAVE_DELAY)
            if (template_id := stored.get("template_id")) and self.templates.get(template_id):
                self._link(template_id)
            behavior = stored.get("behavior")
        self._update_effective_layout()
        self.behavior.async_start(behavior)

        if self.kind == KIND_DOCK:
            dev_reg = dr.async_get(self.hass)
            dock = dev_reg.async_get_or_create(config_entry_id=self.entry.entry_id, **self.dock_device_info)
            self._dock_device_id = dock.id

        self.transport.on_hub_state = self._on_dock_state
        self.transport.on_deck_connected = self._on_deck_connected
        self.transport.on_deck_disconnected = self._on_deck_disconnected
        self.transport.on_key = self._on_key
        self.transport.on_dial = self._on_dial
        self.transport.on_dial_press = self._on_dial_press
        self.transport.on_touch = self._on_touch
        self.transport.on_button = self._on_button
        self.transport.on_nfc = self._on_nfc
        self.transport.on_watched = self._resume_pictures
        self._track_page_entities()
        self.transport.start()

    async def async_stop(self) -> None:
        """Disconnect and flush storage."""
        self._cancel_timers()
        self._cancel_page_return()
        self._stop_blinking()
        self._stop_ticking()
        self._stop_strip_refresh()
        self._untrack_page()
        if self._unsub_template:
            self._unsub_template()
            self._unsub_template = None
        self.behavior.async_stop()
        await self.transport.stop()
        await self._store.async_save(self._data_to_store())

    def _data_to_store(self) -> dict[str, Any]:
        return {
            **self._own_layout,
            "template_id": self.template_id,
            "behavior": self.behavior.settings,
            # Grid the own layout was made for, to follow later grid changes
            "grid": [self.model.cols, self.model.rows] if self.model else None,
        }

    # Behavior and info

    @callback
    def _apply_brightness(self) -> None:
        """Send the brightness the behavior asks for (normal, night or dimmed)."""
        if self.deck_connected and self.model and self.model.has_display:
            try:
                self.transport.set_brightness(self.behavior.target_brightness(self.brightness))
            except TransportError as err:
                _LOGGER.debug("Setting brightness failed: %s", err)
        self._resume_pictures()
        async_dispatcher_send(self.hass, signal_state(self.key))

    async def async_set_behavior(self, settings: dict[str, Any]) -> None:
        """Store new automation settings and apply them right away."""
        self.behavior.async_start(settings)
        self._store.async_delay_save(self._data_to_store, SAVE_DELAY)

    async def async_set_behavior_enabled(self, section: str, enabled: bool) -> None:
        """Turn night brightness ("night") or fading out when idle ("idle") on or off."""
        settings = copy.deepcopy(self.behavior.settings)
        settings[section]["enabled"] = enabled
        await self.async_set_behavior(settings)

    @callback
    def async_wake(self) -> None:
        """Light the display up again as if a key had been pressed, without running anything."""
        self.behavior.async_wake()

    def page_labels(self) -> list[tuple[str, str]]:
        """(page id, label) in layout order; labels are the page names, made unique."""
        labels: list[tuple[str, str]] = []
        used: set[str] = set()
        for page in self.layout["pages"]:
            label, n = page["name"], 2
            while label in used:
                label, n = f"{page['name']} ({n})", n + 1
            used.add(label)
            labels.append((page["id"], label))
        return labels

    def find_page(self, page: str) -> str | None:
        """A page by id, label or name (case-insensitive), for actions and the select."""
        labels = self.page_labels()
        for wanted in (page, page.strip().casefold()):
            for page_id, label in labels:
                if wanted in (page_id, label) or wanted == label.casefold():
                    return page_id
        return None

    def info(self) -> dict[str, Any]:
        """Facts for the editor's info page."""
        hub = self.transport.hub_info()
        deck = self.transport.deck
        pages = self.layout["pages"]
        deadline = self.behavior.idle_deadline
        return {
            "kind": self.kind,
            "virtual": self.virtual,
            "dock": {
                "name": hub.get("name"),
                "serial": self.dock_serial or hub.get("serial"),
                "firmware": hub.get("firmware"),
                "host": hub.get("host"),
                "mac": self.entry.data.get(CONF_MAC),
                "connected": self.dock_connected,
            },
            "deck": {
                "model": self.model.name if self.model else None,
                "serial": self.deck_serial,
                "firmware": deck.firmware if deck else None,
                "connected": self.deck_connected,
                "connected_since": self.deck_connected_since.isoformat() if self.deck_connected_since else None,
                "key_count": self.model.key_count if self.model else None,
                "dial_count": self.model.dials if self.model else None,
            },
            "brightness": {
                "base": self.brightness,
                "current": self.behavior.target_brightness(self.brightness),
                "night_active": self.behavior.night_active,
                "dimmed": self.behavior.dimmed,
                "dims_at": deadline.isoformat() if deadline else None,
            },
            "layout": {
                "template_id": self.template_id,
                "pages": len(pages),
                "folders": sum(1 for p in pages if p.get("parent")),
                "keys": sum(len(p["keys"]) for p in pages),
                "current_page": self.current_page,
            },
            "behavior": self.behavior.settings,
        }

    # Layout

    def page(self, page_id: str) -> dict[str, Any] | None:
        """Return a page of the layout."""
        return next((p for p in self.layout["pages"] if p["id"] == page_id), None)

    def _update_effective_layout(self) -> None:
        template = self.templates.get(self.template_id) if self.template_id else None
        template_model = self.templates.model(self.template_id) if template else None
        if template and template_model and self.model:
            self.layout, self.template_dropped = remap_layout(
                template["layout"], template_model.cols, self.model.cols, self.model.rows, self.model.dials
            )
        elif template:
            self.layout, self.template_dropped = copy.deepcopy(template["layout"]), 0
        else:
            self.layout, self.template_dropped = self._own_layout, 0

    @callback
    def _refresh(self) -> None:
        """Show the (changed) layout on the deck."""
        self._revision_counter += 1
        if self.page(self.current_page) is None:
            self.current_page = ROOT_PAGE_ID
        self._track_page_entities()
        self._schedule_repaint()
        async_dispatcher_send(self.hass, signal_state(self.key))

    async def async_set_layout(self, layout: dict[str, Any]) -> None:
        """Replace the whole layout (already validated for this deck) and show it.

        A linked deck writes into its template, which updates every linked deck.
        """
        if self.template_id and (template_model := self.templates.model(self.template_id)):
            if self.model and (template_model.cols, template_model.rows, template_model.dials) != (
                self.model.cols,
                self.model.rows,
                self.model.dials,
            ):
                layout = merge_into_template(
                    layout,
                    self.model.cols,
                    self.model.rows,
                    self.templates.get(self.template_id)["layout"],
                    template_model.cols,
                    template_model.rows,
                    self.model.dials,
                    template_model.dials,
                )
            await self.templates.async_set_layout(self.template_id, layout)
            return
        self._own_layout = layout
        self._store.async_delay_save(self._data_to_store, SAVE_DELAY)
        self._update_effective_layout()
        self._refresh()

    @callback
    def _link(self, template_id: str) -> None:
        if self._unsub_template:
            self._unsub_template()
        self.template_id = template_id
        self._unsub_template = self.templates.async_subscribe(template_id, self._on_template_change)

    @callback
    def _on_template_change(self, template: dict[str, Any]) -> None:
        if template.get("deleted"):
            # Keep showing the same keys, now as our own layout
            self._own_layout = copy.deepcopy(self.layout)
            self.template_id = None
            self._unsub_template = None
            self._store.async_delay_save(self._data_to_store, SAVE_DELAY)
        self._update_effective_layout()
        self._refresh()

    async def async_link_template(self, template_id: str) -> None:
        """Show (and edit) a template's layout on this deck."""
        self._link(template_id)
        self._store.async_delay_save(self._data_to_store, SAVE_DELAY)
        self._update_effective_layout()
        self._refresh()

    async def async_detach_template(self) -> None:
        """Stop following the template, keeping its current layout as a copy."""
        if not self.template_id:
            return
        self._own_layout = copy.deepcopy(self.layout)
        if self._unsub_template:
            self._unsub_template()
            self._unsub_template = None
        self.template_id = None
        self._store.async_delay_save(self._data_to_store, SAVE_DELAY)
        self._update_effective_layout()
        self._refresh()

    async def async_show_page(self, page_id: str, return_after: int | None = None) -> None:
        """Switch the deck to another page.

        With return_after, the deck goes back to the page it showed before once that many
        seconds pass without a press. Any other page change cancels the return.
        """
        if self.page(page_id) is None:
            return
        previous = self.current_page
        self._cancel_page_return()
        if return_after and previous != page_id:
            self._page_return = (previous, return_after, None)
            self._restart_page_return()
        self.current_page = page_id
        self._flush_short()
        self._cancel_timers()
        self._stop_blinking()
        self._stop_ticking()
        self._track_page_entities()
        self._schedule_repaint()
        async_dispatcher_send(self.hass, signal_state(self.key))

    @callback
    def _restart_page_return(self) -> None:
        """(Re)start the countdown back to the page shown before show_page."""
        if not self._page_return:
            return
        previous, seconds, cancel = self._page_return
        if cancel:
            cancel()

        @callback
        def _go_back(_now: Any) -> None:
            self._page_return = None
            target = previous if self.page(previous) is not None else ROOT_PAGE_ID
            self.hass.async_create_task(self.async_show_page(target))

        self._page_return = (previous, seconds, async_call_later(self.hass, seconds, _go_back))

    @callback
    def _cancel_page_return(self) -> None:
        if self._page_return and (cancel := self._page_return[2]):
            cancel()
        self._page_return = None

    def _actions(self, index: int, page: dict[str, Any] | None = None) -> PressActions:
        page = page or self.page(self.current_page)
        if page is None:
            return PressActions()
        key, is_back = page_key_slot(page, index)
        return PressActions(BACK_ACTION) if is_back else PressActions.of(key)

    @callback
    def _untrack_page(self) -> None:
        if self._unsub_states:
            self._unsub_states()
            self._unsub_states = None
        for unsub in [*self._unsub_texts, *self._unsub_cameras]:
            unsub()
        self._unsub_texts = []
        self._unsub_cameras = []

    @callback
    def _track_page_entities(self) -> None:
        self._untrack_page()
        page = self.page(self.current_page)
        if page is None:
            return
        controls = [*page["keys"].values(), *page.get("dials", {}).values()]
        entities = set().union(*(control_entities(c) for c in controls))
        if entities:
            self._unsub_states = async_track_state_change_event(self.hass, sorted(entities), self._on_state_change)
        # Templates repaint their key when the entities they read change (or time passes)
        slots = [(int(i), k, False) for i, k in page["keys"].items()]
        slots += [(int(i), d, True) for i, d in page.get("dials", {}).items()]
        for index, control, is_dial in slots:
            if not (texts := control_templates(control)):
                continue
            variables = template_variables(control)
            info = async_track_template_result(
                self.hass,
                [TrackTemplate(get_template(self.hass, text), variables) for text in texts],
                self._text_listener(index, is_dial),
            )
            self._unsub_texts.append(info.async_remove)
        for entity_id, interval in picture_intervals(controls).items():
            if entity_id.startswith(f"{CAMERA}."):
                self._unsub_cameras.append(
                    async_track_time_interval(self.hass, self._camera_listener(entity_id), timedelta(seconds=interval))
                )

    def _camera_listener(self, entity_id: str) -> Callable[[datetime], None]:
        @callback
        def due(_now: datetime) -> None:
            self._load_pictures([entity_id])

        return due

    def _text_listener(
        self, index: int, is_dial: bool
    ) -> Callable[[Event[EventStateChangedData] | None, list[TrackTemplateResult]], None]:
        @callback
        def changed(_event: Event[EventStateChangedData] | None, _updates: list[TrackTemplateResult]) -> None:
            if is_dial:
                self._schedule_repaint([], [index])
            else:
                self._schedule_repaint([index], [])

        return changed

    @callback
    def _on_state_change(self, event: Event[EventStateChangedData]) -> None:
        page = self.page(self.current_page)
        if page is None:
            return
        entity_id = event.data["entity_id"]
        keys = [int(i) for i, k in page["keys"].items() if entity_id in control_entities(k)]
        dials = [int(i) for i, d in page.get("dials", {}).items() if entity_id in control_entities(d)]
        self._schedule_repaint(keys, dials)
        self._load_pictures([entity_id])

    # Pictures of entities (cameras, album art, people)

    def _pictures_visible(self) -> bool:
        return bool(
            self.model
            and self.model.has_display
            and self.transport.watched
            and self.behavior.target_brightness(self.brightness) > 0
        )

    @callback
    def _load_pictures(self, only: list[str] | None = None) -> None:
        """Fetch the pictures on the page shown (or some of them) and draw those that changed."""
        if (page := self.page(self.current_page)) is None:
            return
        wanted = picture_intervals([*page["keys"].values(), *page.get("dials", {}).values()])
        if only is not None:
            wanted = {entity_id: interval for entity_id, interval in wanted.items() if entity_id in only}
        if not wanted:
            return
        if not self._pictures_visible():
            self._pictures_paused = True
            return
        for entity_id, interval in wanted.items():
            self.entry.async_create_background_task(
                self.hass, self._async_load_picture(entity_id, interval), f"stream_assistant picture {entity_id}"
            )

    async def _async_load_picture(self, entity_id: str, interval: int) -> None:
        # The timer may come a little early compared to the moment the last picture arrived
        if not await picture_store(self.hass).async_update(entity_id, interval / 2):
            return
        if (page := self.page(self.current_page)) is None:
            return
        self._schedule_repaint(
            [int(i) for i, k in page["keys"].items() if picture_entity(k) == entity_id],
            [int(i) for i, d in page.get("dials", {}).items() if picture_entity(d) == entity_id],
        )

    @callback
    def _resume_pictures(self) -> None:
        """Someone can see the deck again: get what was skipped."""
        if self._pictures_paused and self._pictures_visible():
            self._pictures_paused = False
            self._load_pictures()

    # Painting

    @callback
    def _schedule_repaint(self, keys: list[int] | None = None, dials: list[int] | None = None) -> None:
        """Paint some keys and strip segments; everything when neither is given."""
        if not self.model or not self.deck_connected or not self.model.has_display:
            # Painted on the next connect; nothing to paint on pedals
            return
        everything = keys is None and dials is None
        key_list = list(range(self.model.key_count)) if everything else keys or []
        dial_list = list(range(self.model.dials)) if everything else dials or []
        self.entry.async_create_background_task(
            self.hass, self._async_paint(key_list, dial_list, extras=everything), "stream_assistant paint"
        )
        if everything:
            self._load_pictures()

    async def _async_paint(self, keys: list[int], dials: list[int] | None = None, *, extras: bool = False) -> None:
        if not self.model:
            return
        page = self.page(self.current_page)
        if page is None:
            return
        if extras:
            await self._async_paint_extras(page)
        if dials and self.model.segment_width:
            await self._async_paint_segments(page, dials)
        if dials and self.model.dial_ring:
            self._paint_dial_leds(page, dials)
        for index in keys:
            if index >= self.model.key_count:
                continue
            visual = self._blink_phase(index, self._visual(index, page_key_visual(self.hass, page, index)))
            self._track_ticking(index, visual)
            self._wanted[index] = visual
            jpeg = await self._renderer.async_render(self.model, visual, upright=False)
            if self._wanted.get(index) != visual or not self.deck_connected:
                continue
            try:
                self.transport.set_key_image(index, jpeg)
            except TransportError as err:
                _LOGGER.debug("Painting key %s failed: %s", index, err)
                return

    async def _async_paint_segments(self, page: dict[str, Any], dials: list[int]) -> None:
        assert self.model
        width = self.model.segment_width
        for index in dials:
            if index >= self.model.dials:
                continue
            visual = self._blink_phase(
                ("dial", index), self._visual(("dial", index), page_dial_visual(self.hass, page, index))
            )
            self._track_ticking(("dial", index), visual)
            self._wanted[("dial", index)] = visual
            jpeg = await self._renderer.async_render_segment(self.model, visual, upright=False)
            if self._wanted.get(("dial", index)) != visual or not self.deck_connected:
                continue
            try:
                self.transport.set_touch_image(index * width, 0, width, self.model.touch_height, jpeg)
            except TransportError as err:
                _LOGGER.debug("Painting the touch strip failed: %s", err)
                return

    def _paint_dial_leds(self, page: dict[str, Any], dials: list[int]) -> None:
        """LED rings show the dial's colour and its entity's level (Studio)."""
        assert self.model
        for index in dials:
            if index >= self.model.dials:
                continue
            visual = page_dial_visual(self.hass, page, index)
            empty = page.get("dials", {}).get(str(index)) is None
            try:
                self.transport.set_dial_leds(
                    index, "#000000" if empty else visual.background, 1.0 if visual.level is None else visual.level
                )
            except TransportError as err:
                _LOGGER.debug("Lighting dial %s failed: %s", index, err)
                return

    def _visual(self, slot: Hashable, visual: KeyVisual) -> KeyVisual:
        return confirm_visual(self.hass) if slot in self._confirming else visual

    @callback
    def _blink_phase(self, slot: Hashable, visual: KeyVisual) -> KeyVisual:
        """Remember which keys blink, and give the visual of the current blink phase."""
        if not visual.blink:
            self._blinking.discard(slot)
            self._update_blink_timer()
            return visual
        self._blinking.add(slot)
        self._update_blink_timer()
        return visual if self._blink_lit else blink_dimmed(visual)

    @callback
    def _update_blink_timer(self) -> None:
        if self._blinking and self._blink_timer is None:
            self._blink_timer = async_track_time_interval(self.hass, self._on_blink, BLINK_INTERVAL)
        elif not self._blinking and self._blink_timer is not None:
            self._stop_blinking()

    @callback
    def _stop_blinking(self) -> None:
        if self._blink_timer is not None:
            self._blink_timer()
            self._blink_timer = None
        self._blinking.clear()
        self._blink_lit = True

    @callback
    def _on_blink(self, _now: Any) -> None:
        self._blink_lit = not self._blink_lit
        keys = [slot for slot in self._blinking if isinstance(slot, int)]
        dials = [slot[1] for slot in self._blinking if isinstance(slot, tuple)]
        self._schedule_repaint(keys, dials)

    @callback
    def _track_ticking(self, slot: Hashable, visual: KeyVisual) -> None:
        """Remember which keys count down; the tick timer runs only while there are some."""
        if visual.ticking:
            self._ticking.add(slot)
            if self._tick_timer is None:
                self._tick_timer = async_track_time_interval(self.hass, self._on_tick, TICK_INTERVAL)
        else:
            self._ticking.discard(slot)
            if not self._ticking:
                self._stop_ticking()

    @callback
    def _stop_ticking(self) -> None:
        if self._tick_timer is not None:
            self._tick_timer()
            self._tick_timer = None
        self._ticking.clear()

    @callback
    def _on_tick(self, _now: Any) -> None:
        keys = [slot for slot in self._ticking if isinstance(slot, int)]
        dials = [slot[1] for slot in self._ticking if isinstance(slot, tuple)]
        self._schedule_repaint(keys, dials)

    def _neighbour_page(self, step: int) -> str | None:
        """The page before (-1) or after (+1) the one shown, in the editor's order."""
        ids = [p["id"] for p in self.layout["pages"]]
        position = ids.index(self.current_page) + step if self.current_page in ids else -1
        return ids[position] if 0 <= position < len(ids) else None

    async def _async_paint_extras(self, page: dict[str, Any]) -> None:
        """Page buttons lit where there is a page to go to, the page name on the screen (Neo)."""
        assert self.model
        try:
            for index, step in enumerate((-1, 1)[: self.model.buttons]):
                self.transport.set_button_color(index, "#ffffff" if self._neighbour_page(step) else "#000000")
            if self.model.has_screen:
                ids = [p["id"] for p in self.layout["pages"]]
                visual = KeyVisual(
                    title=page["name"],
                    subtitle=f"{ids.index(page['id']) + 1} / {len(ids)}" if len(ids) > 1 else "",
                    background="#000000",
                    foreground="#ffffff",
                )
                image = await self._renderer.async_render_area(
                    self.model.screen_width, self.model.screen_height, visual
                )
                if self.deck_connected:
                    self.transport.set_screen_image(image)
        except TransportError as err:
            _LOGGER.debug("Painting the page buttons or screen failed: %s", err)

    async def async_render_page_preview(self, page: dict[str, Any]) -> list[bytes]:
        """Upright JPEGs of every key of a (possibly unsaved) page, for the editor."""
        assert self.model
        return await self._renderer.async_page_preview(self.model, page)

    # Connection callbacks (event loop)

    @callback
    def _on_dock_state(self, connected: bool) -> None:
        firmware = self.transport.hub_info().get("firmware")
        if connected and firmware and self._dock_device_id:
            dr.async_get(self.hass).async_update_device(self._dock_device_id, sw_version=firmware)
        async_dispatcher_send(self.hass, signal_state(self.key))

    @callback
    def _on_deck_connected(self, deck: AttachedDeck) -> None:
        caps = deck.capabilities
        if self.kind == KIND_DOCK and (
            deck.serial != self.deck_serial or self.model is None or caps.model_id != self.model.model_id
        ):
            # Another deck was plugged in: store it and rebuild the entities
            _LOGGER.info(
                "Dock %s: now has %s (%s) attached, reloading",
                self.dock_serial,
                caps.name,
                deck.serial,
            )
            self.hass.config_entries.async_update_entry(
                self.entry,
                title=f"{caps.name} ({self.dock_serial})",
                data={
                    **self.entry.data,
                    CONF_DECK_SERIAL: deck.serial,
                    CONF_DECK_PRODUCT_ID: deck.hardware_id,
                },
            )
            self.hass.config_entries.async_schedule_reload(self.entry.entry_id)
            return

        if deck.firmware and not self.virtual and self.deck_serial:
            # Decks behind a dock or a bridge: the firmware may be new (update, or a bridge
            # that reads it better), so the device page follows on every connect. Keyed by
            # deck_serial: bridge decks are registered under bridge id and device id.
            dr.async_get(self.hass).async_get_or_create(
                config_entry_id=self.entry.entry_id,
                identifiers={(DOMAIN, self.deck_serial)},
                sw_version=deck.firmware,
            )

        self.deck_connected_since = dt_util.utcnow()
        # The idle time ran on while the deck was away: start it fresh, deck lit
        self.behavior.async_wake()
        # Normal, night or dimmed brightness, whatever applies right now
        self._apply_brightness()
        self._wanted.clear()
        self._schedule_repaint()
        self._start_strip_refresh()

    @callback
    def _start_strip_refresh(self) -> None:
        self._stop_strip_refresh()
        if not self.model or not self.model.segment_width:
            return
        self._strip_timers = [
            async_call_later(self.hass, STRIP_SETTLE_SECONDS, self._refresh_strip),
            async_track_time_interval(self.hass, self._refresh_strip, STRIP_REFRESH_INTERVAL),
        ]

    @callback
    def _stop_strip_refresh(self) -> None:
        for cancel in self._strip_timers:
            cancel()
        self._strip_timers.clear()

    @callback
    def _refresh_strip(self, _now: datetime) -> None:
        if self.model:
            self._schedule_repaint([], list(range(self.model.dials)))

    @callback
    def _on_deck_disconnected(self) -> None:
        self._flush_short()
        self._cancel_timers()
        self._stop_blinking()
        self._stop_ticking()
        self._stop_strip_refresh()
        self._swallowed.clear()
        self.deck_connected_since = None
        async_dispatcher_send(self.hass, signal_state(self.key))

    def _cancel_timers(self) -> None:
        for cancel in [*self._long_press_timers.values(), *self._dial_flush.values()]:
            cancel()
        self._long_press_timers.clear()
        self._short_done.clear()
        for _short, _confirm, cancel in self._short_waiting.values():
            cancel()
        self._short_waiting.clear()
        self._short_at.clear()
        self._doubled.clear()
        for _action, cancel in self._confirming.values():
            cancel()
        self._confirming.clear()
        self._dial_flush.clear()
        self._dial_pending.clear()

    # Keys and dials

    def _only_wakes(self) -> bool:
        """Count activity; True when it only woke the dimmed display (never on pedals: nothing to wake)."""
        # Someone uses the page show_page brought up: do not take it away yet
        self._restart_page_return()
        woke = self.behavior.async_activity()
        return woke and bool(self.model and self.model.has_display)

    def _dial(self, index: int, page: dict[str, Any] | None = None) -> dict[str, Any] | None:
        page = page or self.page(self.current_page)
        return page.get("dials", {}).get(str(index)) if page else None

    @callback
    def _on_key(self, key: int, pressed: bool) -> None:
        self._on_press(key, pressed, signal_key(self.key, key), self._actions(key), self._confirms(key))

    @callback
    def _on_dial_press(self, index: int, pressed: bool) -> None:
        dial = self._dial(index)
        confirm = bool(dial and dial.get("confirm"))
        self._on_press(("dial", index), pressed, signal_dial(self.key, index), PressActions.of(dial), confirm)

    @callback
    def _on_press(
        self, key: Hashable, pressed: bool, signal: str, actions: PressActions, confirm: bool = False
    ) -> None:
        """A key or dial went down or up: events, short, long and double press."""
        short, long, double = actions
        if pressed and self._only_wakes():
            # This press only woke the display: no events, no action
            self._swallowed.add(key)
            return
        if not pressed and key in self._swallowed:
            self._swallowed.discard(key)
            return

        if pressed:
            async_dispatcher_send(self.hass, signal, EVENT_PRESSED)
            self._short_done.discard(key)

            @callback
            def _long_press(_now: Any) -> None:
                self._long_press_timers.pop(key, None)
                async_dispatcher_send(self.hass, signal, EVENT_LONG_PRESS)
                if key not in self._short_done:
                    self._short_done.add(key)
                    # Without a long action, holding is a short press too
                    self._run_confirmed(key, short if long["type"] == ACTION_NONE else long, confirm)

            if cancel := self._long_press_timers.pop(key, None):
                cancel()
            # The timer comes first: a page switch below starts right away (eager task) and
            # cancels it, so the release cannot run an action of the new page
            self._long_press_timers[key] = async_call_later(self.hass, LONG_PRESS_SECONDS, _long_press)
            waiting = self._short_waiting.pop(key, None)
            last = self._short_at.pop(key, None)
            if waiting or (last is not None and self.hass.loop.time() - last <= DOUBLE_PRESS_SECONDS):
                self._doubled.add(key)
                async_dispatcher_send(self.hass, signal, EVENT_DOUBLE_PRESS)
            if waiting:
                waiting[2]()
                self._short_done.add(key)
                self._run_confirmed(key, double, confirm)
            elif long["type"] == ACTION_NONE and double["type"] == ACTION_NONE:
                # Nothing to wait for: react on press, feels instant
                self._short_done.add(key)
                self._run_confirmed(key, short, confirm)
            return

        async_dispatcher_send(self.hass, signal, EVENT_RELEASED)
        if cancel := self._long_press_timers.pop(key, None):
            # Released before the long press fired
            cancel()
            async_dispatcher_send(self.hass, signal, EVENT_SHORT_PRESS)
            if key not in self._doubled:
                self._short_at[key] = self.hass.loop.time()
            if key not in self._short_done:
                self._run_short(key, actions, confirm)
        self._short_done.discard(key)
        self._doubled.discard(key)

    @callback
    def _run_short(self, slot: Hashable, actions: PressActions, confirm: bool) -> None:
        """Run the short action: right away, or once no second press follows if there is a double action."""
        if actions.double["type"] == ACTION_NONE or slot in self._confirming:
            self._run_confirmed(slot, actions.short, confirm)
            return

        @callback
        def _single(_now: Any) -> None:
            if self._short_waiting.pop(slot, None):
                self._run_confirmed(slot, actions.short, confirm)

        cancel = async_call_later(self.hass, DOUBLE_PRESS_SECONDS, _single)
        self._short_waiting[slot] = (actions.short, confirm, cancel)

    @callback
    def _flush_short(self) -> None:
        """The page changes or the deck is gone: no second press can follow, run what waited for one."""
        waiting = list(self._short_waiting.values())
        self._short_waiting.clear()
        for action, confirm, cancel in waiting:
            cancel()
            # Opening another page is outdated now, and nobody can confirm any more
            if not confirm and action["type"] not in (ACTION_PAGE, ACTION_BACK):
                self._run(action)

    def _confirms(self, index: int) -> bool:
        page = self.page(self.current_page)
        key, _is_back = page_key_slot(page, index) if page else (None, False)
        return bool(key and key.get("confirm"))

    @callback
    def _run_confirmed(self, slot: Hashable, action: dict[str, Any], confirm: bool) -> None:
        """Run an action, or with confirmation: arm it on the first press, run it on the second."""
        if pending := self._confirming.pop(slot, None):
            # The second press runs what the first one armed, short or long
            armed, cancel = pending
            cancel()
            self._repaint_slot(slot)
            self._run(armed)
            return
        if not confirm or action["type"] in (ACTION_NONE, ACTION_PAGE, ACTION_BACK):
            # Changing pages is never dangerous
            self._run(action)
            return

        @callback
        def _expired(_now: Any) -> None:
            if self._confirming.pop(slot, None):
                self._repaint_slot(slot)

        self._confirming[slot] = (action, async_call_later(self.hass, CONFIRM_SECONDS, _expired))
        self._repaint_slot(slot)

    @callback
    def _repaint_slot(self, slot: Hashable) -> None:
        if isinstance(slot, int):
            self._schedule_repaint([slot], [])
        elif isinstance(slot, tuple) and slot[0] == "dial":
            self._schedule_repaint([], [slot[1]])

    @callback
    def _on_button(self, index: int, pressed: bool) -> None:
        """Page buttons (Neo): the left one shows the previous page, the right one the next."""
        target = self._neighbour_page(-1 if index == 0 else 1)
        short = {"type": ACTION_PAGE, "page": target} if target else NO_ACTION
        self._on_press(("button", index), pressed, signal_button(self.key, index), PressActions(short))

    @callback
    def _on_nfc(self, tag_id: str) -> None:
        """An NFC tag was read (Studio): a tag scan in Home Assistant, from this deck."""
        self.behavior.async_activity()
        device = dr.async_get(self.hass).async_get_device_by_identifier((DOMAIN, self.deck_serial), self.entry.entry_id)
        self.entry.async_create_background_task(
            self.hass, self._async_scan_tag(tag_id, device.id if device else None), "stream_assistant tag"
        )

    async def _async_scan_tag(self, tag_id: str, device_id: str | None) -> None:
        if "tag" not in self.hass.config.components:
            _LOGGER.warning("%s read tag %s, but the Tags integration is not set up", self.title, tag_id)
            return
        from homeassistant.components.tag import async_scan_tag

        await async_scan_tag(self.hass, tag_id, device_id)

    @callback
    def _on_dial(self, index: int, delta: int) -> None:
        if not delta or self._only_wakes():
            # Turning a dimmed deck only wakes it
            return
        async_dispatcher_send(
            self.hass,
            signal_dial(self.key, index),
            EVENT_ROTATE_RIGHT if delta > 0 else EVENT_ROTATE_LEFT,
            {"steps": abs(delta)},
        )
        self._rotate(index, delta, self._dial(index))

    @callback
    def _rotate(self, index: int, delta: int, dial: dict[str, Any] | None, page: dict[str, Any] | None = None) -> None:
        if not dial:
            return
        if dial["rotate"] == ROTATE_ACTIONS:
            action = dial["right"] if delta > 0 else dial["left"]
            for _ in range(min(abs(delta), MAX_ROTATE_ACTIONS)):
                self._run(action, page)
        elif dial["rotate"] == ROTATE_ADJUST and dial.get("entity_id"):
            # Fast turning: collect the detents into one service call
            self._dial_pending[index] = self._dial_pending.get(index, 0) + delta
            if index not in self._dial_flush:

                @callback
                def _flush(_now: Any) -> None:
                    self._dial_flush.pop(index, None)
                    self._adjust(index, self._dial_pending.pop(index, 0), dial)

                self._dial_flush[index] = async_call_later(self.hass, DIAL_SETTLE_SECONDS, _flush)

    @callback
    def _adjust(self, index: int, steps: int, dial: dict[str, Any]) -> None:
        entity_id = dial["entity_id"]
        if not steps or (state := self.hass.states.get(entity_id)) is None:
            return
        base = None
        if (last := self._dial_base.get(index)) and time.monotonic() - last[1] < DIAL_BASE_SECONDS:
            # The entity may not have reported the last value yet
            base = last[0]
        if (call := adjust_call(state, steps, dial.get("step"), base)) is None:
            _LOGGER.debug("%s: %s cannot be adjusted with a dial", self.title, entity_id)
            return
        if call.value is not None:
            self._dial_base[index] = (call.value, time.monotonic())
        self.entry.async_create_background_task(
            self.hass, async_run_adjust(self.hass, entity_id, call), "stream_assistant dial"
        )

    @callback
    def _on_touch(self, event: TouchEvent) -> None:
        if self._only_wakes():
            # Touching a dimmed deck only wakes it
            return
        dial_index = self.model.segment(event.x) if self.model else None
        data: dict[str, Any] = {"x": event.x, "y": event.y, "dial": dial_index}
        if event.kind == "swipe":
            end = event.x2 if event.x2 is not None else event.x
            kind = EVENT_SWIPE_RIGHT if end >= event.x else EVENT_SWIPE_LEFT
            data.update(x2=end, y2=event.y2)
        else:
            kind = EVENT_LONG_PRESS if event.kind == "long" else EVENT_TAP
        async_dispatcher_send(self.hass, signal_touch(self.key), kind, data)
        if dial_index is not None and kind in (EVENT_TAP, EVENT_LONG_PRESS) and (dial := self._dial(dial_index)):
            slot = ("dial", dial_index)
            actions = PressActions.of(dial)
            confirm = bool(dial.get("confirm"))
            if kind == EVENT_LONG_PRESS:
                self._run_confirmed(slot, actions.long, confirm)
            elif waiting := self._short_waiting.pop(slot, None):
                waiting[2]()
                self._run_confirmed(slot, actions.double, confirm)
            else:
                self._run_short(slot, actions, confirm)

    async def async_simulate_dial(self, index: int, gesture: str, page: dict[str, Any] | None = None) -> None:
        """Behave as if a dial was used: "short" / "long" / "double" push, or "left" / "right" by one detent."""
        page = page or self.page(self.current_page)
        dial = self._dial(index, page)
        self.behavior.async_activity()
        signal = signal_dial(self.key, index)
        if gesture in ("left", "right"):
            delta = 1 if gesture == "right" else -1
            async_dispatcher_send(
                self.hass, signal, EVENT_ROTATE_RIGHT if delta > 0 else EVENT_ROTATE_LEFT, {"steps": 1}
            )
            self._rotate(index, delta, dial, page)
            return
        self._simulate_events(signal, gesture)
        self._run(getattr(PressActions.of(dial), gesture), page)

    @callback
    def _simulate_events(self, signal: str, gesture: str) -> None:
        for event in SIMULATED_EVENTS[gesture]:
            async_dispatcher_send(self.hass, signal, event)

    async def async_simulate_press(self, index: int, gesture: str, page: dict[str, Any] | None = None) -> None:
        """Behave as if a key was pressed ("short", "long" or "double"): key events plus its action.

        `page` is the editor's (possibly unsaved) page; default is the page shown.
        """
        page = page or self.page(self.current_page)
        if page is None:
            return
        # A test press counts as activity (wakes the display) but always runs
        self.behavior.async_activity()
        self._simulate_events(signal_key(self.key, index), gesture)
        self._run(getattr(self._actions(index, page), gesture), page)

    @callback
    def _run(self, action: dict[str, Any], page: dict[str, Any] | None = None) -> None:
        kind = action["type"]
        if kind == ACTION_NONE:
            return
        if kind in (ACTION_PAGE, ACTION_BACK):
            self.hass.async_create_task(self._async_navigate(action, page))
            return
        if kind == ACTION_SEQUENCE:
            self._run_sequence(action["steps"])
            return
        self.entry.async_create_background_task(
            self.hass, async_run_action(self.hass, action), "stream_assistant action"
        )

    async def _async_navigate(self, action: dict[str, Any], page: dict[str, Any] | None = None) -> None:
        if action["type"] == ACTION_PAGE:
            await self.async_show_page(action["page"])
            return
        page = page or self.page(self.current_page)
        await self.async_show_page(page["parent"] if page and page.get("parent") else ROOT_PAGE_ID)

    @callback
    def _run_sequence(self, steps: list[dict[str, Any]]) -> None:
        """Run a sequence; one that still runs starts over ("on, wait 5 min, off" waits anew)."""
        key = json.dumps(steps, sort_keys=True)
        if running := self._sequences.pop(key, None):
            running.cancel()
        task = self.entry.async_create_background_task(
            self.hass, async_run_sequence(self.hass, steps, self._async_navigate), "stream_assistant sequence"
        )
        if task.done():
            return
        self._sequences[key] = task

        @callback
        def _done(finished: asyncio.Task[None]) -> None:
            if self._sequences.get(key) is finished:
                del self._sequences[key]

        task.add_done_callback(_done)

    # Commands

    async def async_set_brightness(self, percent: int) -> None:
        """Set brightness, remembered across reconnects."""
        self.brightness = percent
        self._apply_brightness()

    async def async_set_key(self, key: int, values: dict[str, Any]) -> None:
        """set_key action: change the look of a key on the page currently shown."""
        page = self.page(self.current_page)
        if page is None:
            return
        current = page["keys"].get(str(key)) or KEY_SCHEMA({"second_line": SECOND_LINE_NONE})
        updated = copy.deepcopy(current)
        if "text" in values:
            updated["title"] = values["text"]
        if "background_color" in values:
            updated["on_color"] = updated["off_color"] = values["background_color"]
        for field in ("text_color", "font_size", "image"):
            if field in values:
                updated[field] = values[field]
        page["keys"][str(key)] = KEY_SCHEMA(updated)
        await self.async_set_layout(self.layout)

    async def async_clear_key(self, key: int) -> None:
        """Remove a key from the page currently shown."""
        page = self.page(self.current_page)
        if page is None:
            return
        page["keys"].pop(str(key), None)
        await self.async_set_layout(self.layout)
