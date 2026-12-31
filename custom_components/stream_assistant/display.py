"""Turn a key's layout entry plus the current entity state into what the key shows."""

from __future__ import annotations

import dataclasses
from datetime import timedelta
import logging
import math
from typing import Any

from homeassistant.const import ATTR_FRIENDLY_NAME, ATTR_UNIT_OF_MEASUREMENT, STATE_UNAVAILABLE, STATE_UNKNOWN
from homeassistant.core import HomeAssistant, State
from homeassistant.exceptions import TemplateError
from homeassistant.helpers.template import Template, is_template_string
from homeassistant.util import dt as dt_util

from .const import DOMAIN
from .layout import (
    BACK_KEY,
    OPERATOR_ABOVE,
    OPERATOR_BELOW,
    OPERATOR_IS,
    OPERATOR_IS_NOT,
    SECOND_LINE_NONE,
    SECOND_LINE_STATE,
    SECOND_LINE_TEXT,
)
from .pictures import picture_store
from .render import KeyVisual

_LOGGER = logging.getLogger(__name__)

TEMPLATE_CACHE = f"{DOMAIN}_jinja_cache"
TEMPLATE_CACHE_SIZE = 256

OFFLINE_BG = "#3a3a3a"
# States of an entity that is not there: rules match them only when they ask for them
OFFLINE_STATES = (STATE_UNAVAILABLE, STATE_UNKNOWN)
OFFLINE_FG = "#9aa3ad"
NAV_BG = "#3a3a3a"
CONFIRM_BG = "#f9a825"
EMPTY_BG = "#000000"

ON_STATES = {
    "on",
    "open",
    "opening",
    "closing",
    "playing",
    "unlocked",
    "unlocking",
    "home",
    "heat",
    "cool",
    "heat_cool",
    "auto",
    "dry",
    "fan_only",
    "cleaning",
    "active",
    "armed_away",
    "armed_home",
    "armed_night",
    "armed_vacation",
    "armed_custom_bypass",
    "triggered",
    "above_horizon",
}
# Domains without an on/off meaning: always drawn in the "on" colour
NEUTRAL_DOMAINS = {
    "sensor",
    "weather",
    "number",
    "input_number",
    "input_text",
    "input_select",
    "select",
    "scene",
    "button",
    "input_button",
    "counter",
    "event",
    "text",
    "date",
    "time",
    "datetime",
    "input_datetime",
    "image",
    "camera",
    "zone",
    "person",
}
# (icon when on, icon when off) for domains where the state changes the picture
DOMAIN_STATE_ICONS = {
    "light": ("lightbulb-on", "lightbulb-outline"),
    "switch": ("toggle-switch", "toggle-switch-off"),
    "input_boolean": ("toggle-switch", "toggle-switch-off"),
    "fan": ("fan", "fan-off"),
    "cover": ("window-shutter-open", "window-shutter"),
    "lock": ("lock-open-variant", "lock"),
    "media_player": ("play", "pause"),
    "valve": ("valve-open", "valve-closed"),
    "person": ("account", "account-outline"),
}
BINARY_SENSOR_ICONS = {
    "door": ("door-open", "door-closed"),
    "garage_door": ("garage-open", "garage"),
    "window": ("window-open", "window-closed"),
    "motion": ("motion-sensor", "motion-sensor-off"),
    "occupancy": ("motion-sensor", "motion-sensor-off"),
    "plug": ("power-plug", "power-plug-off"),
    "power": ("power", "power-off"),
}
DOMAIN_ICONS = {
    "light": "lightbulb",
    "switch": "toggle-switch",
    "fan": "fan",
    "cover": "blinds",
    "lock": "lock",
    "scene": "palette",
    "script": "script-text",
    "media_player": "play-pause",
    "climate": "thermostat",
    "sensor": "gauge",
    "binary_sensor": "checkbox-blank-circle-outline",
    "input_boolean": "toggle-switch",
    "button": "gesture-tap-button",
    "automation": "robot",
    "vacuum": "robot-vacuum",
    "weather": "weather-partly-cloudy",
    "person": "account",
    "timer": "timer-outline",
}

STATE_LABELS = {
    "de": {
        "on": "An",
        "off": "Aus",
        "open": "Offen",
        "closed": "Zu",
        "opening": "Öffnet",
        "closing": "Schliesst",
        "locked": "Verriegelt",
        "unlocked": "Offen",
        "playing": "Spielt",
        "paused": "Pausiert",
        "active": "Läuft",
        "idle": "Bereit",
        "standby": "Standby",
        "home": "Zuhause",
        "not_home": "Abwesend",
        "heat": "Heizen",
        "cool": "Kühlen",
        "auto": "Auto",
        "cleaning": "Reinigt",
        "docked": "Angedockt",
        "unavailable": "nicht verfügbar",
        "unknown": "unbekannt",
    },
    "en": {
        "on": "On",
        "off": "Off",
        "open": "Open",
        "closed": "Closed",
        "opening": "Opening",
        "closing": "Closing",
        "locked": "Locked",
        "unlocked": "Unlocked",
        "playing": "Playing",
        "paused": "Paused",
        "active": "Active",
        "idle": "Idle",
        "standby": "Standby",
        "home": "Home",
        "not_home": "Away",
        "heat": "Heat",
        "cool": "Cool",
        "auto": "Auto",
        "cleaning": "Cleaning",
        "docked": "Docked",
        "unavailable": "unavailable",
        "unknown": "unknown",
    },
}
UI_LABELS = {
    "de": {
        "back": "Zurück",
        "template_error": "Template-Fehler",
        "confirm": "Sicher?",
        "confirm_hint": "Nochmals drücken",
    },
    "en": {"back": "Back", "template_error": "Template error", "confirm": "Sure?", "confirm_hint": "Press again"},
}


BLANK = KeyVisual(background=EMPTY_BG)
# Share of the background colour left in the dark half of a blinking key
BLINK_DIM = 0.25


def _lang(hass: HomeAssistant) -> str:
    return "de" if (hass.config.language or "").startswith("de") else "en"


def _icon_name(value: str | None) -> str | None:
    if value and value.startswith("mdi:"):
        return value[4:]
    return None


def default_icon(state: State, active: bool) -> str | None:
    """Icon matching the entity and its state when the key sets none."""
    if custom := _icon_name(state.attributes.get("icon")):
        return custom
    pair = None
    if state.domain == "binary_sensor":
        pair = BINARY_SENSOR_ICONS.get(state.attributes.get("device_class", ""))
        if pair is None:
            pair = ("checkbox-marked-circle", "checkbox-blank-circle-outline")
    else:
        pair = DOMAIN_STATE_ICONS.get(state.domain)
    if pair:
        return pair[0] if active else pair[1]
    return DOMAIN_ICONS.get(state.domain)


def is_active(state: State) -> bool:
    """Return True when the entity should be drawn in its 'on' colour."""
    if state.domain in NEUTRAL_DOMAINS:
        return True
    return state.state in ON_STATES


def counts_down(state: State | None) -> bool:
    """Whether the entity is a running timer: its remaining time changes every second."""
    return state is not None and state.domain == "timer" and state.state == "active"


def _parse_duration(value: Any) -> timedelta | None:
    """A timer's "H:MM:SS" (or "D day(s), H:MM:SS") remaining time."""
    if not isinstance(value, str):
        return None
    days = 0
    if "," in value:
        day_part, value = value.split(",", 1)
        try:
            days = int(day_part.split()[0])
        except (ValueError, IndexError):
            return None
    try:
        hours, minutes, seconds = (float(part) for part in value.strip().split(":"))
    except ValueError:
        return None
    return timedelta(days=days, hours=hours, minutes=minutes, seconds=seconds)


def timer_remaining(state: State) -> timedelta | None:
    """Time left on an active or paused timer; None when it is idle or says nothing."""
    if state.state == "active" and (finishes := dt_util.parse_datetime(str(state.attributes.get("finishes_at")))):
        return max(timedelta(0), finishes - dt_util.utcnow())
    if state.state in ("active", "paused"):
        return _parse_duration(state.attributes.get("remaining"))
    return None


def format_countdown(left: timedelta) -> str:
    """Remaining time as m:ss, or h:mm:ss from an hour; whole seconds rounded up."""
    seconds = math.ceil(left.total_seconds())
    hours, rest = divmod(seconds, 3600)
    minutes, seconds = divmod(rest, 60)
    return f"{hours}:{minutes:02d}:{seconds:02d}" if hours else f"{minutes}:{seconds:02d}"


def format_state(hass: HomeAssistant, state: State) -> str:
    """Short, human readable state for the second line."""
    labels = STATE_LABELS[_lang(hass)]
    value = state.state
    text = labels.get(value, value)
    attrs = state.attributes

    if state.domain == "timer" and (left := timer_remaining(state)) is not None:
        shown = format_countdown(left)
        return shown if value == "active" else f"{text} · {shown}"

    if state.domain == "light" and value == "on" and attrs.get("brightness") is not None:
        return f"{text} · {round(attrs['brightness'] / 255 * 100)} %"
    if state.domain == "cover" and attrs.get("current_position") is not None and value not in ("closed",):
        return f"{text} · {attrs['current_position']} %"
    if state.domain == "climate" and attrs.get("current_temperature") is not None:
        return f"{attrs['current_temperature']}°"
    if state.domain == "media_player" and value == "playing" and attrs.get("media_title"):
        return str(attrs["media_title"])
    if unit := attrs.get(ATTR_UNIT_OF_MEASUREMENT):
        try:
            number = float(value)
        except ValueError:
            return f"{value} {unit}"
        shown = f"{number:.1f}" if not number.is_integer() else f"{int(number)}"
        if _lang(hass) == "de":
            shown = shown.replace(".", ",")
        return f"{shown} {unit}"
    return text


def _fraction(value: Any, low: Any, high: Any) -> float | None:
    try:
        value, low, high = float(value), float(low), float(high)
    except (TypeError, ValueError):
        return None
    if high <= low:
        return None
    return max(0.0, min(1.0, (value - low) / (high - low)))


def entity_level(state: State | None) -> float | None:
    """0..1 for entities a dial typically adjusts; None when there is no such value."""
    if state is None or state.state in (STATE_UNAVAILABLE, STATE_UNKNOWN):
        return None
    attrs = state.attributes
    domain = state.domain
    if domain == "light":
        return _fraction(attrs.get("brightness") or 0, 0, 255) if state.state == "on" else 0.0
    if domain == "media_player":
        return _fraction(attrs.get("volume_level"), 0, 1)
    if domain == "cover":
        return _fraction(attrs.get("current_position"), 0, 100)
    if domain == "fan":
        return _fraction(attrs.get("percentage") or 0, 0, 100) if state.state == "on" else 0.0
    if domain == "climate":
        return _fraction(attrs.get("temperature"), attrs.get("min_temp"), attrs.get("max_temp"))
    if domain in ("number", "input_number"):
        return _fraction(state.state, attrs.get("min"), attrs.get("max"))
    if attrs.get(ATTR_UNIT_OF_MEASUREMENT) == "%":
        return _fraction(state.state, 0, 100)
    return None


def control_entities(control: dict[str, Any] | None) -> set[str]:
    """Entities whose changes change how a key or dial looks: its own and those of its rules."""
    if not control:
        return set()
    own = control.get("entity_id")
    found = {own} if own else set()
    for rule in control.get("rules") or []:
        if entity := rule.get("entity_id") or own:
            found.add(entity)
    return found


def control_templates(control: dict[str, Any] | None) -> list[str]:
    """Title and own second line of a key or dial that are Jinja templates."""
    if not control:
        return []
    texts = [control.get("title")]
    if control.get("second_line", SECOND_LINE_STATE) == SECOND_LINE_TEXT:
        texts.append(control.get("second_text"))
    return [text for text in texts if text and is_template_string(text)]


def template_variables(control: dict[str, Any]) -> dict[str, Any]:
    """Variables a key's templates can use: `entity_id` is the key's own entity."""
    return {"entity_id": control.get("entity_id")}


def get_template(hass: HomeAssistant, text: str) -> Template:
    """A compiled template, shared by every key that uses the same text."""
    cache: dict[str, Template] = hass.data.setdefault(TEMPLATE_CACHE, {})
    if (template := cache.get(text)) is None:
        if len(cache) >= TEMPLATE_CACHE_SIZE:
            cache.clear()
        template = cache[text] = Template(text, hass)
    return template


def render_text(hass: HomeAssistant, text: str | None, control: dict[str, Any]) -> str:
    """A title or text as shown: templates rendered, plain text as it is."""
    if not text or not is_template_string(text):
        return text or ""
    try:
        result = get_template(hass, text).async_render(template_variables(control), parse_result=False)
    except TemplateError as err:
        _LOGGER.debug("Template %r failed: %s", text, err)
        return UI_LABELS[_lang(hass)]["template_error"]
    return " ".join(str(result).split())


def _number(value: Any) -> float | None:
    if isinstance(value, bool):
        return None
    try:
        return float(str(value).replace(",", "."))
    except ValueError:
        return None


def rule_matches(hass: HomeAssistant, rule: dict[str, Any], own_entity: str | None) -> bool:
    """Whether a rule's condition holds now.

    An entity that is unavailable, unknown or missing only matches rules that ask for that
    state ("is unavailable", "is not unknown"); thresholds and other values never match it.
    """
    entity_id = rule.get("entity_id") or own_entity
    if not entity_id:
        return False
    state = hass.states.get(entity_id)
    operator = rule.get("operator", OPERATOR_IS)
    wanted = str(rule.get("value", ""))
    offline = state.state if state is not None and state.state in OFFLINE_STATES else None
    if state is None:
        offline = STATE_UNAVAILABLE
    if offline is not None:
        asked = wanted.strip().casefold()
        if rule.get("attribute") or operator not in (OPERATOR_IS, OPERATOR_IS_NOT) or asked not in OFFLINE_STATES:
            return False
        return (offline == asked) != (operator == OPERATOR_IS_NOT)
    if attribute := rule.get("attribute"):
        if attribute not in state.attributes:
            return False
        current = state.attributes[attribute]
    else:
        current = state.state
    if operator in (OPERATOR_ABOVE, OPERATOR_BELOW):
        have, limit = _number(current), _number(wanted)
        if have is None or limit is None:
            return False
        return have > limit if operator == OPERATOR_ABOVE else have < limit
    have_number, wanted_number = _number(current), _number(wanted)
    if have_number is not None and wanted_number is not None:
        equal = have_number == wanted_number
    else:
        equal = str(current).strip().casefold() == wanted.strip().casefold()
    return not equal if operator == OPERATOR_IS_NOT else equal


def apply_rules(hass: HomeAssistant, control: dict[str, Any], visual: KeyVisual) -> KeyVisual:
    """The visual changed by the first rule that matches (unchanged without one)."""
    for rule in control.get("rules") or []:
        if rule_matches(hass, rule, control.get("entity_id")):
            return dataclasses.replace(
                visual,
                background=rule.get("color") or visual.background,
                foreground=rule.get("text_color") or visual.foreground,
                icon=_icon_name(rule.get("icon")) or visual.icon,
                blink=bool(rule.get("blink")),
                frame=visual.picture is not None and bool(rule.get("color")),
            )
    return visual


def blink_dimmed(visual: KeyVisual) -> KeyVisual:
    """The dark half of a blinking key: the same key with its background faded towards black."""
    colour = visual.background.lstrip("#")
    dimmed = "#" + "".join(f"{int(int(colour[i : i + 2], 16) * BLINK_DIM):02x}" for i in (0, 2, 4))
    return dataclasses.replace(visual, background=dimmed, blink=False, dimmed=visual.picture is not None)


def page_dial_visual(hass: HomeAssistant, page: dict[str, Any], index: int) -> KeyVisual:
    """What a dial's part of the touch strip shows right now."""
    dial = page.get("dials", {}).get(str(index))
    visual = key_visual(hass, dial)
    if not dial or not dial.get("entity_id"):
        return visual
    return dataclasses.replace(visual, level=entity_level(hass.states.get(dial["entity_id"])))


def page_key_slot(page: dict[str, Any], index: int) -> tuple[dict[str, Any] | None, bool]:
    """Return (key config, is_back_key) for a key of a page."""
    if page.get("parent") and index == BACK_KEY:
        return None, True
    return page["keys"].get(str(index)), False


def page_key_visual(hass: HomeAssistant, page: dict[str, Any], index: int) -> KeyVisual:
    """What a key of a page shows right now."""
    key, is_back = page_key_slot(page, index)
    return back_visual(hass) if is_back else key_visual(hass, key)


def confirm_visual(hass: HomeAssistant) -> KeyVisual:
    """A key waiting for the second press of a confirmation."""
    labels = UI_LABELS[_lang(hass)]
    return KeyVisual(
        title=labels["confirm"], subtitle=labels["confirm_hint"], icon="gesture-tap", background=CONFIRM_BG
    )


def back_visual(hass: HomeAssistant) -> KeyVisual:
    """The reserved first key of a folder."""
    return KeyVisual(title=UI_LABELS[_lang(hass)]["back"], icon="arrow-left", background=NAV_BG)


def key_visual(hass: HomeAssistant, key: dict[str, Any] | None) -> KeyVisual:
    """Compute the visual of a configured key (None = unassigned)."""
    if not key:
        return BLANK

    state = hass.states.get(key["entity_id"]) if key.get("entity_id") else None
    title = render_text(hass, key.get("title"), key)
    icon_on = _icon_name(key.get("icon"))
    icon_off = _icon_name(key.get("icon_off")) or icon_on
    icon = icon_on

    if key.get("entity_id"):
        # A scene that never ran is "unknown" but perfectly usable
        if (
            state is None
            or state.state == STATE_UNAVAILABLE
            or (state.state == STATE_UNKNOWN and state.domain not in NEUTRAL_DOMAINS)
        ):
            offline = KeyVisual(
                title=title or (state.name if state else key["entity_id"]),
                subtitle=STATE_LABELS[_lang(hass)]["unavailable"],
                icon=icon_off or (DOMAIN_ICONS.get(key["entity_id"].split(".")[0])),
                background=OFFLINE_BG,
                foreground=OFFLINE_FG,
                font_size=key.get("font_size"),
            )
            # Rules can give an offline key its own look ("is unavailable": another icon)
            return apply_rules(hass, key, offline)
        title = title or str(state.attributes.get(ATTR_FRIENDLY_NAME, state.entity_id))
        active = is_active(state)
        icon = (icon_on if active else icon_off) or default_icon(state, active)
    else:
        active = True

    second = key.get("second_line", SECOND_LINE_STATE)
    ticking = False
    if second == SECOND_LINE_TEXT:
        subtitle = render_text(hass, key.get("second_text"), key)
    elif second == SECOND_LINE_STATE and state is not None:
        subtitle = format_state(hass, state)
        ticking = counts_down(state)
    else:
        subtitle = ""
    if second == SECOND_LINE_NONE:
        subtitle = ""

    # Until the picture is there (or while there is none, e.g. nothing plays) the key looks as usual
    picture = picture_store(hass).get(state) if key.get("picture") else None
    visual = KeyVisual(
        title=title,
        subtitle=subtitle,
        icon=icon if picture is None else None,
        background=key["on_color"] if active else key["off_color"],
        foreground=key.get("text_color"),
        font_size=key.get("font_size"),
        image=key.get("image"),
        ticking=ticking,
        picture=picture,
    )
    return apply_rules(hass, key, visual)
