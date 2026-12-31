# Automations

Most keys need no automation: their action is set in the [key editor](editor.md). Use
automations when a press should do more than one action, depend on conditions, or when a
dial, the touch strip or an NFC tag should start something.

## Event entities

Every key, dial, touch strip and page button has an **event entity** (see the list in
[Setup](setup.md#what-you-get-in-home-assistant)). When something happens its state becomes
the current time and the attribute `event_type` says what happened:

| Entity | `event_type` | Extra attributes |
|---|---|---|
| Key | `pressed`, `released`, `short_press`, `long_press`, `double_press` | `key`, `row`, `column` (from 0) |
| Dial | `rotate_left`, `rotate_right`, `pressed`, `released`, `short_press`, `long_press`, `double_press` | `dial`; `steps` when turned |
| Touch strip | `tap`, `long_press`, `swipe_left`, `swipe_right` | `x`, `y`, `dial` (the dial below); `x2`, `y2` for swipes |
| Page button | `pressed`, `released`, `short_press`, `long_press`, `double_press` | `button` |

A short press fires `pressed`, `released`, `short_press`; a long press fires `pressed`,
`long_press` (after 0.5 s) and `released`. A press within 0.35 s after a short press also
fires `double_press`, as it goes down. Both presses still fire their `short_press`: an
automation that must tell one press from two is easier to build with the key's own
*Double press* action ([Key editor](editor.md)).

Trigger on the entity's state and check the event type. `not_from` / `not_to` keep the
automation from running when the deck goes offline and comes back:

```yaml
triggers:
  - trigger: state
    entity_id: event.stream_deck_mk_2_key_1
    not_from: unavailable
    not_to: unavailable
conditions:
  - condition: state
    entity_id: event.stream_deck_mk_2_key_1
    attribute: event_type
    state: long_press
actions:
  - action: scene.turn_on
    target:
      entity_id: scene.movie_night
```

In the automation editor, choose the key's event entity as the trigger and *Event type* as
the condition:

![An automation that turns all lights off on a long press](images/ha-automation-event.png)

A dial turned to the right, as many times as it was turned:

```yaml
triggers:
  - trigger: state
    entity_id: event.stream_deck_plus_dial_1
    not_from: unavailable
    not_to: unavailable
conditions:
  - "{{ trigger.to_state.attributes.event_type == 'rotate_right' }}"
actions:
  - repeat:
      count: "{{ trigger.to_state.attributes.steps }}"
      sequence:
        - action: media_player.media_next_track
          target:
            entity_id: media_player.living_room
```

A swipe on the touch strip:

```yaml
triggers:
  - trigger: state
    entity_id: event.stream_deck_plus_touch_strip
    not_from: unavailable
    not_to: unavailable
conditions:
  - "{{ trigger.to_state.attributes.event_type == 'swipe_left' }}"
actions:
  - action: script.previous_room
```

The events fire for every press, also when the key has an action in the editor, and also
when you use **Run** in the editor. A press that only woke a dimmed deck fires nothing
(see *First press only wakes* in [behaviour](editor.md#info-and-behaviour)).

## Change what a key shows

The action **Stream Assistant: Set key** (`stream_assistant.set_key`) changes a key on the
page currently shown, for example to show a value the layout does not cover. Target the key's
event entity:

```yaml
action: stream_assistant.set_key
target:
  entity_id: event.stream_deck_mk_2_key_5
data:
  text: "Washing\ndone"
  background_color: [32, 128, 64]
  text_color: "#ffffff"
  font_size: 14
  image: /config/www/streamdeck/washer.png   # optional, a file on the Home Assistant host
```

The image must be in a folder Home Assistant allows: `/config/www`, a media folder such as
`/media`, or a folder listed in
[`allowlist_external_dirs`](https://www.home-assistant.io/integrations/homeassistant/#allowlist_external_dirs).
The action refuses other paths, and an image already stored in a layout is not drawn if its
folder is not allowed.

The change is stored in the layout like an edit in the editor. **Stream Assistant: Clear key**
(`stream_assistant.clear_key`) empties the key. For keys that should follow an entity, an
entity in the editor is simpler and updates by itself.

## Brightness

Each deck with a display has a `number` entity for its brightness (0–100 %). Set it from an
automation or show it on a dashboard. For night brightness and fading out when idle there
are ready-made settings in the editor ([behaviour](editor.md#info-and-behaviour)).

```yaml
action: number.set_value
target:
  entity_id: number.stream_deck_mk_2_brightness
data:
  value: 40
```

The behaviour itself can be switched from automations too: **Night brightness** and **Fade
out when idle** are `switch` entities of the deck (their times and levels stay as set in the
editor), and the **Wake** button lights a faded display up again, for example when someone
comes home.

## Pages

The **Page** `select` entity of a deck shows the page it displays, and choosing another
switches the deck to it. **Stream Assistant: Show page** (`stream_assistant.show_page`) does the
same from an automation and can go back to the page shown before after some time without a
press. Pages are named as in the editor; pages with the same name are numbered ("Licht (2)").

```yaml
# Show the door camera page when the doorbell rings, back after a minute without a press
triggers:
  - trigger: state
    entity_id: binary_sensor.doorbell
    to: "on"
actions:
  - action: stream_assistant.show_page
    target:
      entity_id: select.stream_deck_mk_2_page
    data:
      page: Haustür
      return_after: 60
```

## NFC tags (Stream Deck Studio)

A tag read by the Studio is a normal Home Assistant **tag scan**, with the Studio as the
device. It shows up under *Settings → Tags* and works with the usual tag trigger:

```yaml
triggers:
  - trigger: tag
    tag_id: 04A2B3C4D5
actions:
  - action: lock.unlock
    target:
      entity_id: lock.front_door
```

This needs the **Tags** integration, which is part of Home Assistant's default
configuration. Without it the integration writes a warning to the log.

## Connection state

`binary_sensor.<deck>_connected` and `binary_sensor.<dock or bridge>_connected` tell
whether a deck is reachable, for example for a notification:

```yaml
triggers:
  - trigger: state
    entity_id: binary_sensor.stream_deck_mk_2_connected
    to: "off"
    for: "00:05:00"
actions:
  - action: notify.notify
    data:
      message: "The Stream Deck in the living room has been offline for 5 minutes."
```
