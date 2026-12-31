# Images of the documentation

Every screenshot and picture the documentation uses or still needs. ✅ = done (made without
Home Assistant or hardware, can be made again, see below), 📷 = still to take on a real
Home Assistant or with real hardware.

## Done

| File | Shows | Used in | Made with |
|---|---|---|---|
| `keys-gallery.png` | 15 typical keys as Home Assistant draws them | [README](../README.md) | renderer |
| `keys-pictures.png` | Keys with pictures: camera, a rule's frame and icon, album art, person | [editor](../editor.md#pictures-on-keys) | `scripts/docs_pictures.py` |
| `editor-sequence.png` | A double press that runs several actions, with a wait | [editor](../editor.md#several-actions-in-a-row) | demo Home Assistant |
| `touch-strip.png` | Stream Deck + touch strip with four dials' entities and level bars | [editor](../editor.md#dials-and-touch-strip) | renderer |
| `neo-screen.png` | Stream Deck Neo info screen with the page name | [editor](../editor.md#page-buttons-and-screen-stream-deck-neo) | renderer |
| `editor-keys.png` | Key editor, MK.2 with a key selected | [editor](../editor.md) | editor test page |
| `editor-dial.png` | Key editor, Stream Deck + with a dial selected (turning, step, test buttons) | [editor](../editor.md#dials-and-touch-strip) | editor test page |
| `editor-studio.png` | Key editor, Stream Deck Studio (16×2 keys, two dials) | [devices](../devices.md) | editor test page |
| `editor-rules.png` | Conditional style: two rules of the heating key (cropped from `?deck=mk2&select=5`) | [editor](../editor.md#keys) | editor test page |
| `elgato-import-button.png` | The import button next to *+ Template* (cropped from `?deck=mk2`) | [Elgato import](../elgato-import.md#importing) | editor test page |
| `elgato-import-choose.png` | Import dialog: choosing profiles, names and models (`?dialog=import&step=choose`) | [Elgato import](../elgato-import.md#importing) | editor test page |
| `elgato-import-report.png` | Import dialog: the report (`?dialog=import&step=done`) | [Elgato import](../elgato-import.md#importing) | editor test page |
| `editor-layout-files.png` | Layout files dialog: export and import (`?dialog=files`) | [editor](../editor.md#layout-files) | editor test page |
| `editor-info.png` | Info & behaviour view | [editor](../editor.md#info-and-behaviour) | editor test page |
| `editor-template-dialog.png` | New template dialog | [editor](../editor.md#templates) | editor test page |
| `editor-entity-picker.png` | Entity picker with areas | [editor](../editor.md#keys) | editor test page |
| `editor-icon-picker.png` | Icon picker with suggestions | [editor](../editor.md#keys) | editor test page |
| `card-virtual-panel.png` | Dashboard card of a virtual panel (4×3) | [virtual panels](../virtual-panels.md) | card test page |
| `bridge-desktop-pairing.png` | Bridge desktop window, not paired, pairing code | [bridge](../bridge.md#first-start-and-pairing) | desktop UI tests |
| `bridge-desktop-add-deck.png` | Adding a virtual deck in the bridge window | [virtual panels](../virtual-panels.md#virtual-decks-in-the-bridge-window) | desktop UI tests |
| `bridge-desktop-virtual-deck.png` | A virtual deck in the bridge window | [virtual panels](../virtual-panels.md#virtual-decks-in-the-bridge-window) | desktop UI tests |
| `bridge-desktop-dials.png` | A virtual deck with dials and touch strip | [virtual panels](../virtual-panels.md#virtual-decks-in-the-bridge-window) | desktop UI tests |
| `bridge-status-page.png` | Bridge status page (`http://localhost:5390`) | [bridge](../bridge.md#status-page) | headless browser |
| `simulator-page.png` | Simulator page with several decks | [virtual panels](../virtual-panels.md#simulated-decks) | headless browser |
| `sim-mk2.png` | Simulated Stream Deck MK.2 | [devices](../devices.md) | headless browser |
| `sim-plus.png` | Simulated Stream Deck + with touch strip and dials | [devices](../devices.md) | headless browser |
| `sim-neo.png` | Simulated Stream Deck Neo with page buttons and screen | [devices](../devices.md) | headless browser |
| `icon.svg`, `dark_icon.svg` | The icon (deck with a house key and a dial) for light and dark surfaces; as PNGs in `custom_components/stream_assistant/brand/` for Home Assistant and HACS | [README](../README.md) | `scripts/make_brand.py` |
| `bridge_icon.svg` | The bridge's icon (the keys with a badge of two arrows); as `bridge/assets/bridge.ico` and `bridge.png` for the programs, the windows and the installer | - | `scripts/make_brand.py` |
| `sim-studio.png` | Simulated Stream Deck Studio with LED rings and NFC field | [devices](../devices.md) | headless browser |
| `sim-pedal.png` | Simulated Stream Deck Pedal | [devices](../devices.md) | headless browser |
| `ha-add-menu.png` | *Add integration → Stream Assistant*: the menu with Dock / Bridge / Virtual panel / Only plan | [setup](../setup.md) | test Home Assistant |
| `ha-discovered.png` | *Devices & services* with "Discovered: Stream Deck Network Dock" and/or "Stream Assistant Bridge" | [setup](../setup.md#network-dock) | test Home Assistant |
| `ha-bridge-pairing.png` | The pairing step asking for the 6-digit code | [setup](../setup.md#stream-assistant-bridge) | test Home Assistant |
| `ha-virtual-panel-form.png` | The virtual panel form (name, columns, rows) | [setup](../setup.md#virtual-panel) | test Home Assistant |
| `ha-device-page.png` | A deck's device page with its entities (keys, brightness, connection) | [setup](../setup.md#what-you-get-in-home-assistant) | test Home Assistant |
| `ha-sidebar.png` | The sidebar with the *Stream Assistant* entry | [editor](../editor.md) | test Home Assistant |
| `ha-card-picker.png` | The settings of the *Stream Assistant panel* card with its preview | [virtual panels](../virtual-panels.md#virtual-panels-in-home-assistant) | demo Home Assistant |
| `ha-bridge-update.png` | The bridge update offered in Home Assistant | [bridge](../bridge.md#updates) | demo Home Assistant, bridge one version behind |
| `ha-automation-event.png` | Automation editor: state trigger on a key's event entity | [automations](../automations.md) | demo Home Assistant |

## Still to take

Every place in the documentation that still needs one of these images has a hidden marker
(an HTML comment, not shown on GitHub). Search the repository for **`TODO image`** to find
them all; replace the marker with the image once it exists.

Screenshots of Home Assistant itself (its dialogs cannot be shown without a running
Home Assistant) and photos of real hardware. Take Home Assistant screenshots in English,
light theme, about 1280 px wide; crop to the dialog.

| File | Shows | For | Notes |
|---|---|---|---|
| `ha-hacs-search.png` | 📷 HACS search with Stream Assistant found, before *Download* | [installation](../installation.md#install-with-hacs-recommended) | Needs a Home Assistant with HACS |
| `bridge-msi-start-menu.png` | 📷 Windows start menu entry *Stream Assistant Bridge* and the status page with the pairing code | [bridge](../bridge.md#windows) | On a Windows PC with the installer |
| `photo-dock-mk2.jpg` | 📷 Photo: Network Dock with a Stream Deck MK.2 showing a layout | [README](../README.md), [devices](../devices.md) | Daylight, no reflections; about 1600 px wide |
| `photo-wall-tablet.jpg` | 📷 Photo: a wall tablet showing a virtual panel | [virtual panels](../virtual-panels.md) | Optional |
| `photo-<model>.jpg` | 📷 Photos of the other models once they are tested | [devices](../devices.md) | When the hardware is available |

## Making the done images again

- **Icons:** `.venv/Scripts/python.exe scripts/make_brand.py` draws `icon.svg`,
  `dark_icon.svg` and the brand PNGs (256 and 512 px), and `bridge_icon.svg` with the
  bridge's ICO and PNG, from the drawings in the script.
- **Renderer images** (`keys-gallery.png`, `touch-strip.png`, `neo-screen.png`): drawn with
  `custom_components/stream_assistant/render.py`, using the demo layout of `scripts/docs_demo.py`.
- **Pictures on keys:** `.venv/Scripts/python.exe scripts/docs_pictures.py` draws the
  pictures themselves too, so no real photo, cover or face is needed.
- **Demo Home Assistant:** a separate installation with the `demo` integration, this
  integration in `custom_components/`, a simulated bridge and a virtual panel. Start it
  from its own configuration folder: started from this repository, Home Assistant loads the
  integration from here instead. The demo's cameras and covers show other people's artwork,
  so keep them out of the images.
- **Simulator and status page:** start the bridge with
  `dotnet run --project bridge/src/StreamAssistant.Bridge -- --simulate mk2,plus,neo,studio,pedal --usb false --name "Office PC"`,
  run `.venv/Scripts/python.exe scripts/docs_demo.py` (keeps running; it paints the demo
  layout and keeps the decks from resetting), then capture `http://localhost:5390/sim` and
  `http://localhost:5390/` with a headless browser, for example
  `msedge --headless=new --hide-scrollbars --window-size=820,2560 --force-device-scale-factor=2 --virtual-time-budget=5000 --screenshot=sim.png http://localhost:5390/sim`,
  and crop each deck.
- **Bridge window:** `SAB_TEST_LANGUAGE=en dotnet test --project bridge/tests/StreamAssistant.Bridge.Desktop.Tests`
  writes English screenshots to `bin/Debug/net10.0/screenshots/` (`01-empty`, `02-add-form`,
  `03-deck`, `05-dials`).
- **Editor and card:** `scripts/docs-pages/` (see its `build.py`) loads `frontend/panel.js` or `frontend/card.js`
  with a pretend Home Assistant connection (no real Home Assistant needed) and the demo
  images; captured with the headless browser at 1400 px width.
