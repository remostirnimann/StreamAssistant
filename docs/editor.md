# Key editor

The key editor is in the Home Assistant sidebar: **Stream Assistant** (administrators only).

![The Stream Assistant entry in the sidebar](images/ha-sidebar.png)

At the top you choose a **device** (a deck or virtual panel) or a **template**. Two views:

- **Keys:** pages, keys, dials and what they do.
- **Info & behaviour:** facts about the deck, night brightness and fading out when idle.

![The key editor with a Stream Deck MK.2](images/editor-keys.png)

**Rename** (next to the template buttons) gives the deck a name of its own, for example to
tell several decks of the same model apart. It is the deck's name in Home Assistant: renaming
the device on its device page does the same, and the editor follows. An empty name gives the
deck its original name back.

The preview shows the keys exactly as the deck draws them, with the live states of their
entities. Changes are not applied until you choose **Save**; **Discard** loads the stored
version again. If someone else saved the same layout meanwhile, the editor says so instead
of overwriting it.

## Pages and folders

Every deck starts with one page, **Home**. **+ Folder** adds a folder: a page of its own
that a key opens. In a folder the **first key always goes back** to the page above.
Folders can contain folders.

**+ Page** adds a page next to Home. It has **no back key**: all its keys are free, for
example for a menu row that is the same on every page. Such a page opens like a folder, with
a key set to *Open folder / page*, and needs a key that leads away from it; a *Back* action
on it goes to Home. Pages can contain folders too.

**Turn into page** makes a folder such a page: the back key goes away and all other keys
stay where they are. **Turn into folder** does the opposite and puts the page below Home;
whatever is on its first key moves to the first free place, because the back key takes it.

Rename or delete the current page or folder with the buttons next to the tabs (deleting
removes its keys and the folders in it too).

**Show on deck** switches the real deck to the page you are editing; the tab of the page
the deck shows is marked with a dot. Home has a house as its icon, other pages a sheet and
folders a folder.

## Keys

Click a key in the preview to edit it.

Drag a key onto another key to swap the two, or onto an empty place to move it there.
Drag it onto a page tab to move it to the first free place of that page (in a folder,
after the back key). Dials move the same way among the dials. On a touch screen, hold
the key briefly before dragging it. Nothing is stored until you save.

**State**

- **Entity:** the key follows it: the colour shows on/off, the second line its state, and
  the icon changes with it (open/closed, on/off …). Without an entity the key always uses
  its "on" colour. Entities without an on/off meaning (sensors, numbers, selects, scenes,
  buttons …) use the "on" colour too; use *conditional style* (below) to
  colour them by their value.
- **Timers:** a key with a `timer` entity counts down: while the timer runs, the second line
  shows the time left (`4:59`, `1:00:05` from an hour) and changes every second; a paused
  timer shows *Paused · 0:42*. To show how long a light stays on after motion, let the
  automation start a timer and put the timer on a key.

**Appearance**

- **Title:** first line; empty uses the entity's name.
- **Icon when on / when off:** any [Material Design icon](https://pictogrammers.com/library/mdi/),
  picked with a search; *Automatic* chooses one matching the entity and its state.
- **Second line:** the entity's state (with brightness, position, temperature or value and
  unit where it has one), your own text, or nothing.
- **Templates:** the title and your own text can be
  [templates](https://www.home-assistant.io/docs/configuration/templating/) as in Home
  Assistant, for example `{{ states('sensor.outside') }} °C` or
  `{{ states.binary_sensor | selectattr('state', 'eq', 'on') | list | count }} open`.
  `entity_id` is the key's own entity, so `{{ state_attr(entity_id, 'temperature') }}°`
  works on any key. The key is drawn again when an entity the template reads changes;
  templates with `now()` once a minute. A template that fails shows *Template error*.
- **Picture:** for cameras, media players, people, `image` entities and everything else
  that has a picture in Home Assistant, *Show the entity's picture* fills the key with it:
  the camera image, the album art of what is playing, the person's photo. The title and
  second line move to the lower edge; a single space as the title hides it. While there is
  no picture (nothing plays, the camera does not answer), the key looks as usual. See
  [Pictures on keys](#pictures-on-keys).
- **Colours:** background when on, when off, and the text colour (automatic: black or white,
  whatever is readable).

Entities are chosen from a list with search and filters by area, device and type; icons
from a searchable list with suggestions that fit the entity:

![Choosing an entity](images/editor-entity-picker.png)

**Conditional style** changes how the key looks while a condition holds, for example red
while a window is open or a warning icon from 25 °C. Each rule checks an entity (empty: the
key's own) or one of its attributes:

- **is / is not** a value: text without regard to case, or numbers (`25` and `25.0` are the
  same);
- **above / below** a number; a decimal comma works too.

While it holds, the rule sets the background, the text colour and/or the icon (*unchanged*
keeps the key's own) and can make the key blink. Up to eight rules per key; the first that
matches applies, so put the most important one first. An entity that is unavailable or
unknown only matches a rule that asks for it, such as *is* `unavailable`: that way an
offline key can show its own icon, while thresholds never fire on a missing value. Dials use rules for their touch strip segment the same way.

Example, a CO₂ sensor that is green below 1000 ppm and red above: set the key's colour
*when on* to green (sensors always use it) and add one rule *above* `1000` with a red
background. A second rule *above* `1500` placed first could make the key blink as well.
For text that follows other entities, use a template (above) in the title or the second
line.

![Two rules: red and blinking while the window is open, blue below 18 °C](images/editor-rules.png)

**Actions** for a **short press**, a **double press** and a **long press** (held 0.5 s):

| Action | What it does |
|---|---|
| None | Nothing (the key's events still fire) |
| Automatic | The obvious thing for the entity: toggle lights, switches, fans, covers; turn on a media player that is off, else play/pause it (or turn it off, if it has no play/pause, such as a receiver on an HDMI input); run scenes and scripts; press buttons; lock/unlock; start/return a vacuum; trigger an automation … The editor shows what it runs |
| Open folder / page | Shows another page |
| Back | Back to the page above |
| Call action | Any Home Assistant action, e.g. `light.turn_on`, with a target entity and data as JSON, e.g. `{"brightness_pct": 40}`. To always switch a media player on and off, use `media_player.toggle` |
| Several actions in a row | A sequence of the actions above, with waiting times between them ([below](#several-actions-in-a-row)) |

When a key has no long-press action, its short press runs **as the key goes down**, which
feels instant. With a long-press action, the short press runs on release before 0.5 s.
With a double-press action, a short press also waits 0.35 s for a possible second one, so
only the action that is meant runs. Leave the double press at *None* on keys that should
react at once.

**Ask for confirmation** protects keys that should not run by accident, such as a garage
door, an alarm or a lock. The first press only arms the key: it turns yellow and shows
*Sure? Press again*. A second press within 3 seconds runs the action (the long-press
action, if the key was armed with a long press). Otherwise the key goes back to normal and
nothing happens. Keys that only open a page or go back never ask. On dials it applies to
pushing and tapping the touch strip, not to turning. The key's events fire for both
presses as usual.

**Run** next to an action does it now, exactly like a press on the deck (events and action),
also with unsaved changes. **Clear key** empties the key.

### Several actions in a row

*Several actions in a row* turns one press into a sequence: add up to 50 steps, move them up
or delete them, and choose *Wait* for a pause of 0.1 s to 1 hour. An action that is
already chosen becomes the first step.

- A step starts when the one before is done, for example to select a receiver's source once
  it is on. An action that takes longer than 10 seconds goes on in the background.
- A step that fails is noted in the log; the others still run.
- Pressing again while the sequence runs starts it over. *Turn on light, wait 300 s, turn
  off light* therefore works as a stairway light: every press extends the time.
- A restart of Home Assistant ends a running sequence. For anything that has to survive that,
  or needs conditions, call a script.

Dials run sequences when pushed or tapped, not when turned.

![A double press that runs several actions, with a wait in between](images/editor-sequence.png)

## Pictures on keys

![Keys with a camera, album art and a person](images/keys-pictures.png)

- **Cameras** send a new image every 10 seconds; *New camera image* changes that from every
  2 seconds to every 15 minutes. Choose a long interval for battery cameras, because every
  image wakes them. Cameras are only asked while the key can be seen: its page is shown,
  the display is lit and, for virtual panels, a dashboard shows the card.
- **Album art, people and `image` entities** change when Home Assistant reports a new
  picture.
- A **conditional style** rule draws its colour as a frame around the picture and its icon
  on top of it, for example a red frame and a bell while someone rings. A blinking key
  darkens the picture.
- On the **touch strip**, the picture takes the place of the icon.
- Pressing a new camera, person or image key does nothing until you choose an action, for
  example a page with the lights at the door.

Everyone who can open a dashboard with a virtual panel sees the pictures on its keys, also
those of cameras that are not on their own dashboards.

## Dials and touch strip

Decks with dials (Stream Deck +, + XL, Studio, virtual decks with dials) show them below the keys;
the Stream Deck + and + XL also show their touch strip, one part above each dial. Click a dial or its
part of the strip to edit it.

![A dial of a Stream Deck + in the editor](images/editor-dial.png)

A dial has the same **state** and **appearance** fields as a key. On the touch strip its
part shows icon, title, state and a **level bar** (brightness, volume, position, target
temperature, value). On the Studio the dial's LED ring shows the colour and the level.

![The touch strip of a Stream Deck +](images/touch-strip.png)

**Turning:**

| Setting | What turning does |
|---|---|
| Nothing | Only the dial's events fire |
| Adjust the entity | Changes the entity directly. **Step per detent** (empty = sensible default) |
| One action per detent | Runs the *turn left* or *turn right* action once per detent (at most 5 per turn) |

What *Adjust the entity* changes:

| Entity | Turning changes | Default step |
|---|---|---|
| Light | Brightness (turning down to 0 turns it off; up from off turns it on) | 5 % |
| Media player | Volume | 2 % |
| Cover | Position | 5 % |
| Fan | Speed | the fan's own step, else 5 % |
| Climate | Target temperature | the device's own step, else 0.5° |
| Number, input number | Value, within its range | its own step |
| Select, input select | Next / previous option | – |

Fast turning is collected into one change, so the light or player is not flooded with
commands. **Push or tap**, **Double push or tap** and **Long push or hold** are the short,
double and long actions, run by pushing the dial or by tapping or holding its part of the
touch strip. Test buttons run both directions and all pushes.

Swiping the touch strip fires events only (see [Automations](automations.md)).

## Page buttons and screen (Stream Deck Neo)

The Neo's two page buttons need no setup: the left one shows the **previous page**, the right
one the **next page**, in the order of the tabs in the editor. A button is lit when there is a
page in its direction. The small screen shows the name and number of the page shown.

![The Neo's info screen](images/neo-screen.png)

## Templates

A template is a layout that is not tied to one deck:

- **Plan before the hardware arrives:** **+ Template**, give it a name and choose a model
  (every supported Stream Deck) or a free grid (columns, rows, dials).
- **Share a layout:** assign the same template to several decks (*Assign template …*). They
  all show it; editing it on any of them changes it everywhere.
- **Different sizes:** a template can be assigned to decks of another size. Keys keep their
  row and column; keys that do not fit are not shown on that deck (the editor tells you how
  many), and editing on the smaller deck never deletes them from the template.
- **Save as template** turns a deck's own layout into a template and links the deck to it.
- **Detach** gives a linked deck its own copy, which no longer follows the template.
- **Delete template:** linked decks keep a copy of the layout.
- **Import from the Elgato app:** the import button next to **+ Template** turns profiles of
  the Elgato Stream Deck app into templates. See
  [Importing profiles from the Elgato Stream Deck app](elgato-import.md).

![Creating a template](images/editor-template-dialog.png)

## Layout files

The **layout files** button next to **+ Template** saves layouts as a file and reads them
back: for a backup, to share a layout, or to move it to another Home Assistant.

- **Export this layout:** the deck or template you are editing. A deck linked to a template
  exports the template.
- **Export everything (backup):** all templates and all decks with a layout of their own.
- **Import:** every layout in the file becomes a new **template** for its model. Nothing
  that exists is changed; assign the template to a deck afterwards (*Assign template …*).

Key images are inside the file and are written below
`/config/www/stream_assistant/import/` on import. Images outside the folders Home Assistant
may read are not included; the import report lists keys whose image is missing, and
entities this Home Assistant does not have.

![Exporting and importing layout files](images/editor-layout-files.png)

## Info and behaviour

**Info** shows serial numbers, firmware, addresses, the connection and since when it is up,
brightness (set and current), the template and how many pages and keys are set up.

![Info and behaviour](images/editor-info.png)

**Behaviour** (per deck; *Save behaviour* to apply):

- **Night brightness:** at night the deck uses its own brightness. Night is a **time window**
  (may cross midnight) or **after sunset** (until sunrise).
- **Fade out when idle:** after a number of seconds without a press the deck dims to a
  brightness (0 = off). Any press brings it back. **First press only wakes** makes that press
  do nothing else, so a dark deck is not operated blindly. **Active**: always, only at night,
  or in its own time window.

The brightness itself is the deck's `number` entity (for example on a dashboard or in an
automation). Decks without a display, such as the Pedal, have no brightness and never only wake.
