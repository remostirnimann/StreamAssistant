# Roadmap

## Order (decided 2026-10-23, updated 2026-11-21)

1. ~~Transport + capabilities layer in the integration~~ — 0.5.1
   (`scripts/fake_dock.py` + `scripts/selftest_transport.py` test it without hardware)
2. ~~Virtual deck in HA with dashboard card~~ — 0.6.0/0.6.1
   (free grid of columns × rows instead of a fixed model; card `custom:stream-assistant-card`;
   templates can use free grids too; removing an entry deletes its layouts)
3. **Bridge with neutral protocol** — done except the hardware test
   - ~~protocol specification~~ [docs/bridge-protocol.md](docs/bridge-protocol.md)
   - ~~.NET bridge~~ (pairing, mDNS, simulated decks, single-instance lock) — bridge 0.1.0
   - ~~integration side~~ (one entry per bridge, decks appear and disappear on their own,
     reauth when the bridge forgets the pairing) — 0.7.0
   - ~~desktop app~~ (Avalonia) with virtual decks of any grid
   - ~~Elgato USB drivers~~ (HidSharp) for all current families: Original, Mini, MK.2 /
     Original v2 / XL, Stream Deck +, Pedal, Neo, Studio; several decks per computer, USB
     hot-plug — 0.9.0b1
   - **open: verify the USB drivers with real decks**, first the MK.2 (the Elgato app must
     not run at the same time)
4. **Packages and updates**
   - ~~Windows installer~~ (MSI, service, firewall rule, licence dialog) — 0.9.0b1/0.9.0b3
   - ~~Linux and macOS~~ (`install.sh` with systemd or LaunchAgent; Raspberry Pi through
     linux-arm64) — 0.9.0b1
   - ~~bridge updates from Home Assistant~~ (update entity, checksum, rollback) —
     0.9.0b1/0.9.0b2
   - ~~local network only~~ and terms of use — 0.9.0b3
   - **open: try the MSI on a clean Windows and `install.sh` on macOS**
   - **open: Home Assistant add-on** with the console bridge (linux-musl, USB passthrough),
     pairing skipped for the Supervisor network as the protocol allows
   - ~~tray icon for the desktop app~~ (close to the tray, `--minimized`)
5. **Docs and HACS** — in the HACS default list
   - ~~user documentation~~ in `docs/` — 0.9.0b1
   - ~~GitHub releases~~ with version tags, built by `release.yml`; pre-releases since
     0.8.0b1
   - ~~icon~~ in `brand/` of the integration (HA 2026.3 and later; no brands PR needed)
   - **open: missing screenshots and photos** (see `docs/images/README.md`)
   - ~~the HACS default list~~ (hacs/default#12924), merged 2026-11-26
   - ~~first stable 1.0.0~~, released 2026-12-06
6. **Features for 1.0.0** (decided 2026-11-21), in this order:
   1. ~~**Diagnostics download**~~ (Home Assistant *Diagnostics*): entry, decks,
      capabilities, connection state, layouts and linked templates in one file, tokens,
      addresses and serials redacted — 1.0.0b1
   2. ~~**Behaviour and pages as entities, page service**~~: a switch for *fade out when idle*,
      a *wake* button, a select for the page shown, and a service
      `stream_assistant.show_page` (deck, page, optional return after seconds). Automations
      can then show a page when the doorbell rings or a film starts.
   3. ~~**Conditional style**~~: colour, icon, blinking or a second icon by state or threshold
      (e.g. red when a window is open, from 25 °C), set in the editor without YAML.
   4. ~~**Templates for title and text**~~: Jinja like in Home Assistant
      (`{{ states('sensor.outside') }} °C`, "3 windows open"), rendered only when the
      entities in them change.
   5. ~~**Confirmation for sensitive actions**~~: "press again within 3 s" (garage door, alarm,
      locks), shown on the key itself; fits the terms of use.
   6. ~~**Export and import of layouts and templates**~~ as a file: backup, sharing, moving to
      another installation (alongside the Elgato import).
   - All six are in 1.0.0b1, together with renaming decks and the tray icon of the desktop
     bridge.
   - Done on the way: ~~Elgato profile import~~ and ~~drag and drop in the editor~~ — 0.10.0
   - Still open after 1.0.0: the USB hardware test (step 3), the MSI and macOS tests and the
     screenshots (steps 4 and 5).

## After 1.0.0

- ~~**Pictures on keys**~~: camera snapshots (refreshed, e.g. the doorbell), the media
  player's album art, person and `image` entities.
- ~~**More press types**~~: double press, sequences of actions in one key (also needed for
  Elgato multi actions with several Home Assistant steps).
- **Pages by state or time**, without an automation: a page shown while a condition holds
  (night, film playing), returning afterwards.
- **Page gallery**: ready-made pages ("Media", "Lights of a room", "Climate") filled with
  the entities of an area the user picks.

## Then

- **More manufacturers**: Mirabox/Ajazz "Stream Dock" and Ulanzi D200 (USB HID),
  Loupedeck / Razer Stream Controller (USB serial, dials, touch), MIDI controllers such
  as Novation Launchpad / Akai APC (colour-only LED pads), DIY ESP32 decks. Drivers live in
  the bridge; the protocol already describes image keys, colour-only keys, dials and touch.
  The integration handles dials and touch strips; colour-only keys are still skipped with
  a warning.
- **More Elgato models**: Stream Deck + XL on the bridge (USB; the Network Dock has it), Neo
  on the Network Dock. The Studio can also be reached over the network
  (like the Network Dock); not used yet.

## Done

- Dock info page and simple dock automations (night brightness by time window or sun,
  fade out when idle with "first press only wakes") — 0.4.0
- Planning without any dock: "Only plan (no hardware yet)" entry in the config flow — 0.5.0
- Tests (pytest-homeassistant-custom-component, xUnit), CI with required checks,
  hassfest and HACS validation — 0.9.0b1
- Import of Elgato Stream Deck app profiles as templates (Home Assistant plugin keys,
  folders, pages, images of converted keys; report of what was not taken over) — next
  release. Possible follow-ups: multi actions with several Home Assistant steps (needs
  action sequences in the layout), the pages of a profile as pages without a back
  key (the layout and the editor have them; the import still makes folders), other Home
  Assistant plugins once their settings are known

## Later

- Library split: move `protocol/` into its own PyPI package (needed for HA core)
- Bridge: TLS (`wss://`), log view in the desktop app
- Optional legal check of the terms of use
