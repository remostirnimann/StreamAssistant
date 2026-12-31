// Stream Assistant key editor. Plain web component, no build step.
// Talks to the integration over the WebSocket API (stream_assistant/*).

const ROOT_PAGE = "main";
const DRAG_THRESHOLD = 6; // px a mouse moves before a drag starts
const TOUCH_HOLD_MS = 350; // a touch held this long picks the key up
const DEFAULT_KEY = () => ({
  title: "",
  icon: null,
  icon_off: null,
  entity_id: null,
  second_line: "state",
  second_text: "",
  on_color: "#f2b134",
  off_color: "#2b2b2b",
  text_color: null,
  font_size: null,
  image: null,
  picture: false,
  picture_interval: 10,
  short: { type: "none" },
  long: { type: "none" },
  double: { type: "none" },
});
// A dial: what its part of the touch strip shows (key fields), push/tap (short/long) and turning
const DEFAULT_DIAL = () => ({
  ...DEFAULT_KEY(),
  rotate: "none",
  step: null,
  left: { type: "none" },
  right: { type: "none" },
});
// Entities that are mostly a picture: shown right away, and pressing them has no obvious action
const PICTURE_DOMAINS = ["camera", "image", "person"];
const PICTURE_INTERVALS = [2, 5, 10, 30, 60, 300, 900];
// While pictures are shown, the preview is asked for again this often
const PICTURE_PREVIEW_MS = 10000;
// Entities a dial can adjust directly (actions.py), with the unit of a step
const ADJUSTABLE = {
  light: "%",
  cover: "%",
  fan: "%",
  media_player: "%",
  climate: "°",
  number: "",
  input_number: "",
  select: "",
  input_select: "",
};
// Selection: a key index (number) or "d<index>" for a dial
const isDial = (sel) => typeof sel === "string";
const MAX_RULES = 8;
// Actions of keys and dials; "left" / "right" are dials only and cannot be sequences
const PRESS_SLOTS = ["short", "double", "long"];
const ACTION_SLOTS = [...PRESS_SLOTS, "left", "right"];
const MAX_STEPS = 50;
const DEFAULT_RULE = () => ({ entity_id: null, attribute: null, operator: "is", value: "on", color: "#c62828", text_color: null, icon: null, blink: false });
const dialIndex = (sel) => Number(sel.slice(1));

const T = {
  de: {
    title: "Stream Assistant",
    device: "Gerät",
    connected: "Verbunden",
    disconnected: "Getrennt",
    noDeck: "Kein Stream Deck angeschlossen",
    noEntries: "Noch kein Dock eingerichtet. Du kannst trotzdem schon planen: Lege eine Vorlage für dein künftiges Stream Deck an. Ein Dock fügst du unter Einstellungen → Geräte & Dienste hinzu.",
    newFolder: "+ Ordner",
    folderName: "Name des neuen Ordners",
    newPage: "+ Seite",
    newPageHint: "Seite ohne Zurück-Taste, alle Tasten sind frei belegbar",
    pageName: "Name der neuen Seite",
    rename: "Umbenennen",
    renameDeck: "Name des Decks (leer = «{name}»):",
    toPage: "In Seite umwandeln",
    toPageHint: "Entfernt die Zurück-Taste, die erste Taste wird frei belegbar",
    toFolder: "In Ordner umwandeln",
    toFolderHint: "Legt die Seite als Ordner unter die Startseite, die erste Taste führt dann zurück",
    noRoomForBack: "«{page}» ist voll: Die Zurück-Taste braucht einen Platz. Leere zuerst eine Taste.",
    deleteFolder: "Ordner löschen",
    deletePage: "Seite löschen",
    confirmDeleteFolder: "Ordner «{name}» mit allen Tasten und Unterordnern löschen?",
    confirmDeletePage: "Seite «{name}» mit allen Tasten und Ordnern darin löschen?",
    showOnDeck: "Auf Deck anzeigen",
    shownOnDeck: "Wird angezeigt",
    hint: "Taste anklicken zum Bearbeiten, ziehen zum Verschieben (auch auf eine andere Seite). Vorschau mit Live-Zuständen.",
    pageFull: "Auf «{page}» ist kein Platz frei.",
    key: "Taste",
    row: "Reihe",
    col: "Spalte",
    backKey: "Diese Taste führt in Ordnern immer zurück.",
    sectionState: "Status",
    entity: "Entity",
    entityHint: "Steuert Farbe und zweite Zeile. Leer = immer «an»-Farbe.",
    sectionLook: "Darstellung",
    titleField: "Titel",
    titleHint: "Leer = Name der Entity",
    confirm: "Bestätigung verlangen",
    confirmHint: "Die Aktion läuft erst, wenn die Taste innerhalb von 3 s nochmals gedrückt wird. So lange zeigt sie «Sicher?». Für Garagentor, Alarmanlage, Schlösser.",
    templateHint: "Titel und eigener Text können Templates wie in Home Assistant enthalten, z. B. {{ states('sensor.aussen') }} °C. entity_id ist die Entität der Taste.",
    picture: "Bild der Entity zeigen",
    pictureHint: "Kamerabild, Albumcover, Person oder Bild füllt die Taste; der Text steht unten. Ein Leerzeichen als Titel blendet ihn aus.",
    pictureInterval: "Neues Kamerabild",
    everySeconds: "alle {n} s",
    everyMinutes: "alle {n} min",
    icon: "Icon",
    iconHint: "z. B. mdi:lightbulb, leer = passend zur Entity",
    second: "Zweite Zeile",
    secondState: "Zustand anzeigen",
    secondText: "Eigener Text",
    secondNone: "Nichts",
    secondTextField: "Text",
    onColor: "Farbe wenn an",
    offColor: "Farbe wenn aus",
    textColor: "Textfarbe",
    autoText: "automatisch",
    sectionActions: "Aktionen",
    short: "Kurz drücken",
    long: "Lang drücken (ab 0,5 s)",
    double: "Zweimal drücken",
    doubleHint: "Ein kurzer Druck wartet dann 0,35 s, ob ein zweiter folgt.",
    aSequence: "Mehrere Aktionen nacheinander",
    aDelay: "Warten",
    seconds: "Sekunden",
    stepName: "Schritt {n}",
    stepAdd: "Schritt hinzufügen",
    stepUp: "Schritt nach oben",
    stepDelete: "Schritt löschen",
    sequenceHint: "Die Schritte laufen der Reihe nach; einer, der fehlschlägt, hält die anderen nicht auf. Erneutes Drücken beginnt von vorne.",
    aNone: "Keine",
    aDefault: "Automatisch (passend zur Entity)",
    runs: "Führt aus",
    needsEntity: "Wähle oben eine Entity oder hier eine eigene.",
    aPage: "Ordner / Seite öffnen",
    aBack: "Zurück",
    aCall: "Aktion aufrufen",
    targetEntity: "Entity",
    targetEntityHint: "Leer = Entity von oben",
    callTarget: "Ziel-Entity",
    callTargetHint: "Keine (die meisten Aktionen brauchen eine)",
    page: "Seite",
    actionName: "Aktion",
    actionData: "Daten (JSON)",
    clearKey: "Taste leeren",
    discard: "Verwerfen",
    save: "Speichern",
    saved: "Gespeichert",
    unsaved: "Ungespeicherte Änderungen",
    invalidJson: "Ungültiges JSON",
    root: "Startseite",
    pickEntity: "Entity wählen",
    search: "Suchen …",
    allAreas: "Alle Bereiche",
    noArea: "Ohne Bereich",
    allDevices: "Alle Geräte",
    allTypes: "Alle Typen",
    showHidden: "Auch versteckte und Diagnose-Entities",
    noEntity: "Keine Entity",
    choose: "Wählen",
    remove: "Entfernen",
    previewFailed: "Vorschau nicht möglich: {error}",
    sectionRules: "Bedingter Stil",
    rulesHelp: "Ändert das Aussehen, solange eine Bedingung zutrifft, z. B. rot bei offenem Fenster oder ab 25 °C. Die erste zutreffende Regel gilt. «über» und «unter» vergleichen Zahlen.",
    rule: "Regel {n}",
    ruleEntity: "Entität",
    ruleOwnEntity: "Entität der Taste",
    ruleAttribute: "Attribut",
    ruleAttributeHint: "leer = Zustand",
    ruleOperator: "Bedingung",
    ruleValue: "Wert",
    ruleColor: "Hintergrund",
    ruleTextColor: "Textfarbe",
    ruleIcon: "Icon",
    ruleKeep: "unverändert",
    ruleBlink: "Blinken",
    ruleAdd: "Regel hinzufügen",
    ruleUp: "Nach oben",
    ruleDelete: "Regel löschen",
    operators: { is: "ist", is_not: "ist nicht", above: "über", below: "unter" },
    moreResults: "Weitere Treffer vorhanden – Suche oder Filter verfeinern.",
    noResults: "Keine Treffer.",
    pickIcon: "Icon wählen",
    iconSearch: "Suchen (englische Namen), z. B. lamp, blinds, door",
    autoIcon: "Automatisch",
    iconOn: "Icon wenn an",
    iconOff: "Icon wenn aus",
    iconAutoHint: "Leer = passend zur Entity und ihrem Zustand. «Aus» leer = wie «an».",
    suggestions: "Vorschläge",
    close: "Schliessen",
    none: "Keine",
    conflict: "Das Layout wurde inzwischen anderswo geändert. «Verwerfen» lädt den aktuellen Stand (deine Änderungen hier gehen verloren).",
    test: "Ausführen",
    testHint: "Wie ein echter Tastendruck: löst die Events und die Aktion aus (auch ungespeichert)",
    tested: "Ausgeführt",
    dial: "Drehregler",
    dials: "Drehregler",
    dialHint: "Drehregler und ihr Teil der Touchleiste: anklicken zum Bearbeiten.",
    touchStrip: "Touchleiste",
    rotate: "Drehen",
    rotateNone: "Nichts",
    rotateAdjust: "Entität verstellen",
    rotateActions: "Je eine Aktion pro Raste",
    step: "Schrittweite pro Raste",
    stepAuto: "automatisch",
    adjustHelp: "Verstellt die Entität direkt: Helligkeit, Lautstärke, Position, Solltemperatur, Wert oder Auswahl.",
    adjustNeedsEntity: "Zum Verstellen oben eine Entität wählen (Licht, Rollladen, Ventilator, Mediaplayer, Klima, Zahl oder Auswahl).",
    adjustUnsupported: "Diese Entität lässt sich nicht mit einem Drehregler verstellen.",
    turnLeft: "Nach links drehen",
    turnRight: "Nach rechts drehen",
    dialPress: "Drücken oder Antippen",
    dialLong: "Lang drücken oder halten (ab 0,5 s)",
    dialDouble: "Zweimal drücken oder antippen",
    clearDial: "Drehregler leeren",
    devices: "Geräte",
    templatesGroup: "Vorlagen",
    newTemplate: "+ Vorlage",
    templateInfo: "Vorlage für {model}",
    usedBy: "verwendet von",
    notUsed: "noch keinem Deck",
    deleteTemplate: "Vorlage löschen",
    droppedKeys: "{n} Tasten der Vorlage passen nicht auf dieses Deck.",
    linkedTo: "Verknüpft mit Vorlage «{name}». Änderungen gelten für alle verknüpften Decks.",
    openTemplate: "Vorlage öffnen",
    detach: "Loskoppeln",
    ownLayout: "Eigenes Layout",
    assignTemplate: "Vorlage zuweisen …",
    saveAsTemplate: "Als Vorlage speichern",
    virtual: "Vorlage (ohne Hardware)",
    leaveUnsaved: "Es gibt ungespeicherte Änderungen. Trotzdem wechseln?",
    templateHelp: "Eine Vorlage ist ein Layout ohne Hardware. Du kannst sie planen, bevor das Deck da ist, und später einem oder mehreren Decks zuweisen.",
    templateName: "Name der Vorlage",
    templateNamePlaceholder: "z. B. Wohnzimmer",
    model: "Modell",
    freeGrid: "Freies Raster (virtuelles Panel) …",
    filesTitle: "Layout-Dateien",
    filesHelp: "Sichern, teilen oder auf ein anderes Home Assistant übertragen. Bilder der Tasten sind in der Datei enthalten.",
    exportTitle: "Exportieren",
    exportCurrent: "Dieses Layout exportieren",
    exportAll: "Alles exportieren (Sicherung)",
    exportHelp: "Ein verknüpftes Deck exportiert seine Vorlage. «Alles» enthält alle Vorlagen und alle Decks mit eigenem Layout.",
    exportDone: "Datei {file} heruntergeladen.",
    importLayoutTitle: "Importieren",
    importLayoutHelp: "Wähle eine mit Stream Assistant exportierte Datei (.json). Jedes Layout darin wird eine neue Vorlage; bestehende Layouts bleiben unverändert.",
    layoutFile: "Layout-Datei",
    importLayoutStart: "Importieren",
    importElgato: "Elgato-Profil importieren",
    importHelp: "Wähle ein Profil, das du in der Stream-Deck-App exportiert hast (.streamDeckProfile), oder eine Sicherung aller Profile (.streamDeckProfilesBackup). Pro Profil entsteht eine Vorlage. Übernommen werden Tasten des Home-Assistant-Plugins, Ordner und Seitenwechsel. Alles andere bleibt leer und steht im Bericht.",
    importFile: "Profil-Datei",
    importUpload: "Datei lesen",
    importReading: "Datei wird gelesen …",
    importProfileInfo: "{pages} Seiten, {folders} Ordner, {ha} von {controls} Tasten mit Home Assistant",
    importStart: "Importieren",
    importNone: "Bitte mindestens ein Profil wählen.",
    importDone: "Import abgeschlossen",
    importSummary: "Vorlage «{name}»: {pages} Seiten und Ordner, {controls} Tasten, {images} Bilder",
    importImages: "Bilder gespeichert in {folder}",
    importSkipped: "Nicht übernommen",
    importChanged: "Übernommen mit Änderungen",
    importNothing: "Alles übernommen.",
    importCopy: "Bericht kopieren",
    importCopied: "Bericht in die Zwischenablage kopiert.",
    importOpen: "Vorlage öffnen",
    importKey: "Taste Sp. {c}, Z. {r}",
    importDial: "Drehregler {c}",
    importErrors: {
      not_zip: "Die Datei ist kein Stream-Deck-Profil (kein ZIP-Archiv).",
      no_profile: "In der Datei wurde kein Profil gefunden.",
      too_large: "Die Datei ist zu gross (höchstens 64 MB).",
      no_file: "Es wurde keine Datei übermittelt.",
      unauthorized: "Nur Administratoren dürfen Profile importieren.",
      not_layout_file: "Die Datei ist keine Layout-Datei von Stream Assistant.",
      newer_version: "Die Datei stammt von einer neueren Version von Stream Assistant. Bitte zuerst aktualisieren.",
      invalid_file: "Die Datei ist beschädigt oder enthält ein ungültiges Layout.",
      unknown_model: "Die Datei enthält ein Modell, das diese Version nicht kennt.",
    },
    importReasons: {
      unsupported: "Aktion ohne Gegenstück in Stream Assistant",
      multi_action: "Multi-Action mit anderen Schritten als Home Assistant",
      profile_switch: "Profilwechsel",
      outside: "Passt nicht auf das gewählte Modell",
      no_space: "Kein freies Feld mehr",
      ha_unreadable: "Einstellungen des Home-Assistant-Plugins nicht lesbar",
      service_template: "Aktion mit Vorlage ({{ … }}) nicht übernommen",
      service_invalid: "Ungültige Aktion nicht übernommen",
      title_template: "Titel mit Vorlage: automatischer Titel verwendet",
      tap_dropped: "Eigene Aktion beim Antippen nicht übernommen",
      rotation_adjust: "Drehen stellt die Entität direkt ein",
      rotation_dropped: "Drehen nicht übernommen",
      moved: "Auf Taste {detail} verschoben (Taste 1 ist «Zurück»)",
      link_added: "Taste zur Seite «{detail}» ergänzt",
      unknown_entity: "Entität fehlt in Home Assistant",
      image_missing: "Bild fehlt",
      invalid_entity: "Ungültige Entität",
      image_skipped: "Bild nicht übernommen (Format oder Grösse)",
    },
    cols: "Spalten",
    rows: "Zeilen",
    cancel: "Abbrechen",
    create: "Erstellen",
    savedAsTemplate: "Als Vorlage gespeichert und verknüpft.",
    confirmLink: "Das Deck zeigt danach die Vorlage. Sein bisheriges Layout wird ersetzt. Weiter?",
    confirmDetach: "Das Deck bekommt eine eigene Kopie der Vorlage und folgt ihr nicht mehr. Weiter?",
    confirmDeleteTemplate: "Vorlage löschen? Verknüpfte Decks behalten eine Kopie des Layouts.",
    viewKeys: "Tasten",
    viewInfo: "Info & Verhalten",
    infoTitle: "Informationen",
    behaviorTitle: "Verhalten",
    factDock: "Network Dock",
    factPanel: "Virtuelles Panel",
    factGrid: "Raster",
    factBridge: "Stream Assistant Bridge",
    factName: "Name",
    factVersion: "Version",
    factDeck: "Stream Deck",
    factDisplay: "Anzeige",
    factLayout: "Layout",
    factSerial: "Seriennummer",
    factFirmware: "Firmware",
    factAddress: "IP-Adresse",
    factMac: "MAC-Adresse",
    factConnection: "Verbindung",
    factSince: "Verbunden seit",
    factModel: "Modell",
    factKeys: "Tasten",
    factBrightnessSet: "Helligkeit (eingestellt)",
    factBrightnessNow: "Helligkeit (aktuell)",
    factDimsAt: "Dimmt um",
    factTemplate: "Vorlage",
    factPages: "Seiten",
    factFolders: "Ordner",
    factAssigned: "Belegte Tasten",
    factCurrentPage: "Aktuelle Seite",
    stateDimmed: "gedimmt",
    stateNight: "Nacht",
    nightTitle: "Nacht-Helligkeit",
    nightHelp: "Während der Nacht leuchtet das Deck mit eigener Helligkeit.",
    nightMode: "Nacht ist",
    nightModeTime: "Zeitfenster",
    nightModeSun: "Sonne untergegangen",
    nightBrightness: "Helligkeit in der Nacht (%)",
    from: "Von",
    to: "Bis",
    idleTitle: "Ausblenden ohne Bedienung",
    idleHelp: "Nach einer Zeit ohne Tastendruck wird das Deck gedimmt oder ausgeschaltet. Ein Tastendruck holt es zurück.",
    idleTimeout: "Ausblenden nach (Sekunden)",
    idleBrightness: "Helligkeit ausgeblendet (%, 0 = aus)",
    wakeOnly: "Erster Druck weckt nur auf (keine Aktion, keine Events)",
    invalidValues: "Bitte die rot markierten Felder ausfüllen.",
    idleWhen: "Aktiv",
    idleWhenAlways: "Immer",
    idleWhenNight: "Nur nachts",
    idleWhenTime: "Eigenes Zeitfenster",
    idleWhenNightHelp: "Nacht wie oben bei der Nacht-Helligkeit definiert (Zeitfenster oder Sonne), auch wenn diese ausgeschaltet ist.",
    saveBehavior: "Verhalten speichern",
  },
  en: {
    title: "Stream Assistant",
    device: "Device",
    connected: "Connected",
    disconnected: "Disconnected",
    noDeck: "No Stream Deck attached",
    noEntries: "No dock set up yet. You can already plan: create a template for your future Stream Deck. Add a dock under Settings → Devices & services.",
    newFolder: "+ Folder",
    folderName: "Name of the new folder",
    newPage: "+ Page",
    newPageHint: "A page without a back key, all its keys are free",
    pageName: "Name of the new page",
    rename: "Rename",
    renameDeck: "Name of the deck (empty = “{name}”):",
    toPage: "Turn into page",
    toPageHint: "Removes the back key, the first key becomes free",
    toFolder: "Turn into folder",
    toFolderHint: "Makes the page a folder of Home, its first key then goes back",
    noRoomForBack: "“{page}” is full: the back key needs a place. Clear a key first.",
    deleteFolder: "Delete folder",
    deletePage: "Delete page",
    confirmDeleteFolder: "Delete the folder “{name}” with all its keys and subfolders?",
    confirmDeletePage: "Delete the page “{name}” with all its keys and folders?",
    showOnDeck: "Show on deck",
    shownOnDeck: "Shown on deck",
    hint: "Click a key to edit it, drag it to move it (also onto another page). Preview uses live states.",
    pageFull: "There is no free place on “{page}”.",
    key: "Key",
    row: "Row",
    col: "Column",
    backKey: "In folders this key always goes back.",
    sectionState: "State",
    entity: "Entity",
    entityHint: "Drives colour and second line. Empty = always the 'on' colour.",
    sectionLook: "Appearance",
    titleField: "Title",
    titleHint: "Empty = entity name",
    confirm: "Ask for confirmation",
    confirmHint: "The action only runs when the key is pressed again within 3 s; until then it shows “Sure?”. For garage doors, alarms, locks.",
    templateHint: "Title and custom text can contain templates as in Home Assistant, e.g. {{ states('sensor.outside') }} °C. entity_id is the key's entity.",
    picture: "Show the entity's picture",
    pictureHint: "The camera image, album art, person or image fills the key, with the text at the bottom. A space as the title hides it.",
    pictureInterval: "New camera image",
    everySeconds: "every {n} s",
    everyMinutes: "every {n} min",
    icon: "Icon",
    iconHint: "e.g. mdi:lightbulb, empty = matching the entity",
    second: "Second line",
    secondState: "Show state",
    secondText: "Custom text",
    secondNone: "Nothing",
    secondTextField: "Text",
    onColor: "Colour when on",
    offColor: "Colour when off",
    textColor: "Text colour",
    autoText: "automatic",
    sectionActions: "Actions",
    short: "Short press",
    long: "Long press (0.5 s)",
    double: "Double press",
    doubleHint: "A short press then waits 0.35 s for a possible second one.",
    aSequence: "Several actions in a row",
    aDelay: "Wait",
    seconds: "Seconds",
    stepName: "Step {n}",
    stepAdd: "Add step",
    stepUp: "Move step up",
    stepDelete: "Delete step",
    sequenceHint: "The steps run in order; one that fails does not stop the others. Pressing again starts over.",
    aNone: "None",
    aDefault: "Automatic (matching the entity)",
    runs: "Runs",
    needsEntity: "Choose an entity above or a specific one here.",
    aPage: "Open folder / page",
    aBack: "Back",
    aCall: "Call action",
    targetEntity: "Entity",
    targetEntityHint: "Empty = entity from above",
    callTarget: "Target entity",
    callTargetHint: "None (most actions need one)",
    page: "Page",
    actionName: "Action",
    actionData: "Data (JSON)",
    clearKey: "Clear key",
    discard: "Discard",
    save: "Save",
    saved: "Saved",
    unsaved: "Unsaved changes",
    invalidJson: "Invalid JSON",
    root: "Home",
    pickEntity: "Choose entity",
    search: "Search …",
    allAreas: "All areas",
    noArea: "No area",
    allDevices: "All devices",
    allTypes: "All types",
    showHidden: "Include hidden and diagnostic entities",
    noEntity: "No entity",
    choose: "Choose",
    remove: "Remove",
    previewFailed: "Preview not possible: {error}",
    sectionRules: "Conditional style",
    rulesHelp: "Changes the look while a condition holds, e.g. red while a window is open or from 25 °C. The first rule that matches applies. “above” and “below” compare numbers.",
    rule: "Rule {n}",
    ruleEntity: "Entity",
    ruleOwnEntity: "The key's entity",
    ruleAttribute: "Attribute",
    ruleAttributeHint: "empty = state",
    ruleOperator: "Condition",
    ruleValue: "Value",
    ruleColor: "Background",
    ruleTextColor: "Text colour",
    ruleIcon: "Icon",
    ruleKeep: "unchanged",
    ruleBlink: "Blink",
    ruleAdd: "Add rule",
    ruleUp: "Move up",
    ruleDelete: "Delete rule",
    operators: { is: "is", is_not: "is not", above: "above", below: "below" },
    moreResults: "More results available – refine the search or filters.",
    noResults: "No results.",
    pickIcon: "Choose icon",
    iconSearch: "Search, e.g. lamp, blinds, door",
    autoIcon: "Automatic",
    iconOn: "Icon when on",
    iconOff: "Icon when off",
    iconAutoHint: "Empty = matching the entity and its state. 'Off' empty = same as 'on'.",
    suggestions: "Suggestions",
    close: "Close",
    none: "None",
    conflict: "The layout was changed elsewhere. 'Discard' loads the current version (your changes here are lost).",
    test: "Run",
    testHint: "Like a real key press: fires the events and the action (also unsaved)",
    tested: "Ran",
    dial: "Dial",
    dials: "Dials",
    dialHint: "Dials and their part of the touch strip: click to edit.",
    touchStrip: "Touch strip",
    rotate: "Turning",
    rotateNone: "Nothing",
    rotateAdjust: "Adjust the entity",
    rotateActions: "One action per detent",
    step: "Step per detent",
    stepAuto: "automatic",
    adjustHelp: "Changes the entity directly: brightness, volume, position, target temperature, value or option.",
    adjustNeedsEntity: "Choose an entity above to adjust (light, cover, fan, media player, climate, number or select).",
    adjustUnsupported: "This entity cannot be adjusted with a dial.",
    turnLeft: "Turn left",
    turnRight: "Turn right",
    dialPress: "Push or tap",
    dialLong: "Long push or hold (0.5 s)",
    dialDouble: "Double push or tap",
    clearDial: "Clear dial",
    devices: "Devices",
    templatesGroup: "Templates",
    newTemplate: "+ Template",
    templateInfo: "Template for {model}",
    usedBy: "used by",
    notUsed: "no deck yet",
    deleteTemplate: "Delete template",
    droppedKeys: "{n} keys of the template do not fit this deck.",
    linkedTo: "Linked to template '{name}'. Changes apply to all linked decks.",
    openTemplate: "Open template",
    detach: "Detach",
    ownLayout: "Own layout",
    assignTemplate: "Assign template …",
    saveAsTemplate: "Save as template",
    virtual: "Template (no hardware)",
    leaveUnsaved: "There are unsaved changes. Switch anyway?",
    templateHelp: "A template is a layout without hardware. Plan it before the deck arrives and assign it to one or more decks later.",
    templateName: "Template name",
    templateNamePlaceholder: "e.g. Living room",
    model: "Model",
    freeGrid: "Free grid (virtual panel) …",
    filesTitle: "Layout files",
    filesHelp: "Back up, share or move to another Home Assistant. The keys' images are included in the file.",
    exportTitle: "Export",
    exportCurrent: "Export this layout",
    exportAll: "Export everything (backup)",
    exportHelp: "A linked deck exports its template. “Everything” contains all templates and all decks with a layout of their own.",
    exportDone: "Downloaded {file}.",
    importLayoutTitle: "Import",
    importLayoutHelp: "Choose a file exported by Stream Assistant (.json). Every layout in it becomes a new template; existing layouts stay as they are.",
    layoutFile: "Layout file",
    importLayoutStart: "Import",
    importElgato: "Import Elgato profile",
    importHelp: "Choose a profile exported from the Stream Deck app (.streamDeckProfile) or a backup of all profiles (.streamDeckProfilesBackup). Each profile becomes a template. Keys of the Home Assistant plugin, folders and page changes are taken over. Everything else stays empty and is listed in the report.",
    importFile: "Profile file",
    importUpload: "Read file",
    importReading: "Reading the file …",
    importProfileInfo: "{pages} pages, {folders} folders, {ha} of {controls} keys with Home Assistant",
    importStart: "Import",
    importNone: "Please choose at least one profile.",
    importDone: "Import finished",
    importSummary: "Template “{name}”: {pages} pages and folders, {controls} keys, {images} images",
    importImages: "Images saved in {folder}",
    importSkipped: "Not taken over",
    importChanged: "Taken over with changes",
    importNothing: "Everything was taken over.",
    importCopy: "Copy report",
    importCopied: "Report copied to the clipboard.",
    importOpen: "Open template",
    importKey: "Key col. {c}, row {r}",
    importDial: "Dial {c}",
    importErrors: {
      not_zip: "The file is not a Stream Deck profile (no ZIP archive).",
      no_profile: "No profile was found in the file.",
      too_large: "The file is too large (64 MB at most).",
      no_file: "No file was sent.",
      unauthorized: "Only administrators may import profiles.",
      not_layout_file: "The file is not a Stream Assistant layout file.",
      newer_version: "The file comes from a newer version of Stream Assistant. Please update first.",
      invalid_file: "The file is damaged or contains an invalid layout.",
      unknown_model: "The file contains a model this version does not know.",
    },
    importReasons: {
      unsupported: "Action without a counterpart in Stream Assistant",
      multi_action: "Multi action with steps other than Home Assistant",
      profile_switch: "Profile switch",
      outside: "Does not fit the chosen model",
      no_space: "No free key left",
      ha_unreadable: "Settings of the Home Assistant plugin not readable",
      service_template: "Action with a template ({{ … }}) not taken over",
      service_invalid: "Invalid action not taken over",
      title_template: "Title with a template: automatic title used",
      tap_dropped: "Separate tap action not taken over",
      rotation_adjust: "Turning adjusts the entity directly",
      rotation_dropped: "Turning not taken over",
      moved: "Moved to key {detail} (key 1 is “back”)",
      link_added: "Key to page “{detail}” added",
      unknown_entity: "Entity missing in Home Assistant",
      image_missing: "Image missing",
      invalid_entity: "Invalid entity",
      image_skipped: "Image not taken over (format or size)",
    },
    cols: "Columns",
    rows: "Rows",
    cancel: "Cancel",
    create: "Create",
    savedAsTemplate: "Saved as template and linked.",
    confirmLink: "The deck will show the template, replacing its current layout. Continue?",
    confirmDetach: "The deck gets its own copy of the template and stops following it. Continue?",
    confirmDeleteTemplate: "Delete the template? Linked decks keep a copy of the layout.",
    viewKeys: "Keys",
    viewInfo: "Info & behaviour",
    infoTitle: "Information",
    behaviorTitle: "Behaviour",
    factDock: "Network Dock",
    factPanel: "Virtual panel",
    factGrid: "Grid",
    factBridge: "Stream Assistant Bridge",
    factName: "Name",
    factVersion: "Version",
    factDeck: "Stream Deck",
    factDisplay: "Display",
    factLayout: "Layout",
    factSerial: "Serial number",
    factFirmware: "Firmware",
    factAddress: "IP address",
    factMac: "MAC address",
    factConnection: "Connection",
    factSince: "Connected since",
    factModel: "Model",
    factKeys: "Keys",
    factBrightnessSet: "Brightness (set)",
    factBrightnessNow: "Brightness (now)",
    factDimsAt: "Dims at",
    factTemplate: "Template",
    factPages: "Pages",
    factFolders: "folders",
    factAssigned: "Assigned keys",
    factCurrentPage: "Current page",
    stateDimmed: "dimmed",
    stateNight: "night",
    nightTitle: "Night brightness",
    nightHelp: "At night the deck uses its own brightness.",
    nightMode: "Night is",
    nightModeTime: "Time window",
    nightModeSun: "Sun has set",
    nightBrightness: "Brightness at night (%)",
    from: "From",
    to: "To",
    idleTitle: "Fade out when idle",
    idleHelp: "After a while without key presses the deck dims or turns off. A key press brings it back.",
    idleTimeout: "Fade out after (seconds)",
    idleBrightness: "Brightness when faded (%, 0 = off)",
    wakeOnly: "First press only wakes (no action, no events)",
    invalidValues: "Please fill in the fields marked red.",
    idleWhen: "Active",
    idleWhenAlways: "Always",
    idleWhenNight: "Only at night",
    idleWhenTime: "Own time window",
    idleWhenNightHelp: "Night as defined above for night brightness (time window or sun), even if that is turned off.",
    saveBehavior: "Save behaviour",
  },
};

const DOMAIN_NAMES = {
  de: {
    light: "Licht", switch: "Schalter", cover: "Storen / Abdeckung", sensor: "Sensor",
    binary_sensor: "Binärsensor", scene: "Szene", script: "Skript", automation: "Automation",
    media_player: "Medien", climate: "Klima", lock: "Schloss", fan: "Ventilator",
    button: "Taste", input_boolean: "Helfer: Schalter", input_number: "Helfer: Zahl",
    input_select: "Helfer: Auswahl", input_button: "Helfer: Taste", camera: "Kamera",
    person: "Person", vacuum: "Staubsauger", valve: "Ventil", number: "Zahl", select: "Auswahl",
    weather: "Wetter", update: "Update", device_tracker: "Geräte-Tracker", zone: "Zone",
  },
  en: {},
};

// Icon names (without "mdi:") offered before the user searches
const ICON_SUGGESTIONS = {
  light: ["lightbulb", "lightbulb-on", "lightbulb-outline", "lightbulb-off", "ceiling-light", "floor-lamp", "desk-lamp", "lamp", "led-strip-variant", "wall-sconce", "string-lights", "chandelier"],
  switch: ["toggle-switch", "toggle-switch-off", "power-plug", "power-plug-off", "power", "power-off"],
  cover: ["window-shutter", "window-shutter-open", "blinds", "blinds-open", "roller-shade", "roller-shade-closed", "curtains", "curtains-closed", "garage", "garage-open", "arrow-up", "arrow-down"],
  lock: ["lock", "lock-open-variant", "door-closed-lock", "door-open"],
  media_player: ["play", "pause", "play-pause", "stop", "skip-next", "skip-previous", "volume-high", "volume-off", "speaker", "television", "music"],
  scene: ["palette", "movie-open", "weather-night", "sofa", "silverware-fork-knife", "party-popper", "book-open-variant", "bed"],
  script: ["script-text", "play-circle", "robot", "flash"],
  climate: ["thermostat", "radiator", "radiator-off", "air-conditioner", "fire", "snowflake"],
  fan: ["fan", "fan-off", "air-purifier"],
  sensor: ["thermometer", "water-percent", "gauge", "flash", "lightning-bolt", "weather-sunny", "molecule-co2"],
  binary_sensor: ["door-open", "door-closed", "window-open", "window-closed", "motion-sensor", "motion-sensor-off", "smoke-detector", "water-alert"],
  vacuum: ["robot-vacuum", "home-import-outline"],
  _common: ["home", "folder", "folder-outline", "arrow-left", "arrow-right", "power", "bell", "alarm", "car", "door", "garage", "weather-sunny", "weather-night", "account", "heart", "star", "cog", "information-outline"],
};

// Mirrors actions.py: what "automatic" calls for an entity
const DEFAULT_SERVICES = {
  light: "toggle", switch: "toggle", fan: "toggle", input_boolean: "toggle", group: "toggle",
  siren: "toggle", humidifier: "toggle", climate: "toggle", cover: "toggle", valve: "toggle",
  scene: "turn_on", script: "turn_on", button: "press",
  input_button: "press", automation: "trigger", vacuum: "start",
};
const mediaPlayerService = (state) => {
  if (!state || ["unavailable", "unknown"].includes(state.state)) return "media_play_pause";
  const features = state.attributes.supported_features || 0;
  const has = (bits) => (features & bits) === bits;
  if (["off", "standby"].includes(state.state)) return has(128) ? "turn_on" : "media_play_pause"; // TURN_ON
  // Neither PLAY | PAUSE, but TURN_ON | TURN_OFF
  return !has(16384 | 1) && has(128 | 256) ? "turn_off" : "media_play_pause";
};
const defaultService = (entityId, state) => {
  const domain = entityId.split(".")[0];
  if (domain === "lock") return `lock.${state?.state === "locked" ? "unlock" : "lock"}`;
  if (domain === "vacuum") return `vacuum.${state?.state === "cleaning" ? "return_to_base" : "start"}`;
  if (domain === "media_player") return `media_player.${mediaPlayerService(state)}`;
  return DEFAULT_SERVICES[domain] ? `${domain}.${DEFAULT_SERVICES[domain]}` : "homeassistant.toggle";
};

// What "call action" starts with on a key with an entity: something that works, to be changed
const callPreset = (entityId) => {
  if (!entityId) return { type: "action" };
  const domain = entityId.split(".")[0];
  const service = domain === "media_player" ? "toggle" : DEFAULT_SERVICES[domain];
  return { type: "action", action: service ? `${domain}.${service}` : "", data: {}, target: { entity_id: entityId } };
};

const esc = (value) =>
  String(value ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);
const clone = (value) => JSON.parse(JSON.stringify(value));
const newId = () => Math.random().toString(16).slice(2, 10);

class StreamAssistantPanel extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({ mode: "open" });
    this._hass = null;
    this._narrow = false;
    this._started = false;
    this.entries = [];
    this.templates = [];
    this.models = [];
    this.targetKind = "entry";
    this.entryId = null;
    this.view = "keys";
    this.dockInfo = null;
    this.behaviorDraft = null;
    this.behaviorDirty = false;
    this._behaviorErrors = new Set();
    this._infoTimer = null;
    this.info = null;
    this.saved = null;
    this.draft = null;
    this.pageId = ROOT_PAGE;
    this.selected = null;
    this.images = [];
    this.dialImages = [];
    this.dirty = false;
    this.message = "";
    this.icons = [];
    this._previewTimer = null;
    this._entityStamps = "";
    this._jsonErrors = {};
  }

  set hass(hass) {
    const first = !this._hass;
    this._hass = hass;
    const menu = this.shadowRoot.querySelector("ha-menu-button");
    if (menu) menu.hass = hass;
    if (first && !this._started) {
      this._started = true;
      this._init();
    } else {
      this._maybeRefreshForStates();
    }
  }

  set narrow(value) {
    this._narrow = value;
    const menu = this.shadowRoot.querySelector("ha-menu-button");
    if (menu) menu.narrow = value;
  }

  set panel(_value) {}

  get t() {
    const lang = (this._hass?.locale?.language || this._hass?.language || "en").slice(0, 2);
    return T[lang] || T.en;
  }

  // Data

  async _init() {
    this._renderShell();
    try {
      let lists;
      [lists, this.icons, this.models] = await Promise.all([
        this._hass.callWS({ type: "stream_assistant/entries" }),
        this._hass.callWS({ type: "stream_assistant/icons" }),
        this._hass.callWS({ type: "stream_assistant/models" }),
      ]);
      this.entries = lists.entries;
      this.templates = lists.templates;
    } catch (err) {
      this.message = String(err?.message || err);
    }
    if (this.entries.length) await this._loadTarget("entry", this.entries[0].entry_id);
    else if (this.templates.length) await this._loadTarget("template", this.templates[0].template_id);
    else this._renderAll();
  }

  async _refreshLists() {
    const lists = await this._hass.callWS({ type: "stream_assistant/entries" });
    this.entries = lists.entries;
    this.templates = lists.templates;
  }

  // Parameters that address the current dock or template in WebSocket calls
  get _targetParams() {
    return this.targetKind === "template" ? { template_id: this.entryId } : { entry_id: this.entryId };
  }

  get isTemplate() {
    return this.targetKind === "template";
  }

  // Kept for the existing callers: a dock is the default target kind
  async _loadEntry(id) {
    return this._loadTarget(this.targetKind || "entry", id);
  }

  async _loadTarget(kind, id) {
    this.targetKind = kind;
    this.entryId = id;
    const result = await this._hass.callWS({ type: "stream_assistant/layout/get", ...this._targetParams });
    this.info = result;
    this.revision = result.revision;
    this.saved = result.layout;
    this.draft = clone(result.layout);
    this.pageId = result.current_page || ROOT_PAGE;
    this.selected = null;
    this.dirty = false;
    this.message = "";
    this.images = [];
    this.dialImages = [];
    this.previewError = "";
    if (this.view === "info" && !this.isTemplate) {
      await this._showView("info");
      return;
    }
    if (this.isTemplate) {
      this.view = "keys";
      clearInterval(this._infoTimer);
      this._infoTimer = null;
    }
    this._renderAll();
    this._schedulePreview(0);
  }

  get page() {
    return this.draft?.pages.find((p) => p.id === this.pageId) || this.draft?.pages[0];
  }

  _isBackKey(index) {
    return Boolean(this.page?.parent) && index === 0;
  }

  // A key (index) or a dial ("d<index>") of the page
  _key(sel) {
    if (isDial(sel)) return this.page?.dials?.[String(dialIndex(sel))] || null;
    return this.page?.keys[String(sel)] || null;
  }

  _ensureKey(sel) {
    if (isDial(sel)) {
      if (!this.page.dials) this.page.dials = {};
      const dials = this.page.dials;
      if (!dials[String(dialIndex(sel))]) dials[String(dialIndex(sel))] = DEFAULT_DIAL();
      return dials[String(dialIndex(sel))];
    }
    const keys = this.page.keys;
    if (!keys[String(sel)]) keys[String(sel)] = DEFAULT_KEY();
    return keys[String(sel)];
  }

  _removeSelected() {
    if (isDial(this.selected)) delete this.page.dials?.[String(dialIndex(this.selected))];
    else delete this.page.keys[String(this.selected)];
  }

  _changed() {
    this.dirty = true;
    this.message = "";
    this._renderStatus();
    this._schedulePreview();
  }

  _schedulePreview(delay = 250) {
    clearTimeout(this._previewTimer);
    this._previewTimer = setTimeout(() => this._preview(), delay);
  }

  async _preview() {
    if (!this.entryId || !this.info?.model || !this.page) return;
    // An answer for another deck, template or page must not paint over this one
    const request = (this._previewRequest = (this._previewRequest || 0) + 1);
    const target = `${this.targetKind}:${this.entryId}:${this.page.id}`;
    try {
      const result = await this._hass.callWS({
        type: "stream_assistant/preview",
        ...this._targetParams,
        page: this._cleanPage(this.page),
      });
      if (request !== this._previewRequest || target !== `${this.targetKind}:${this.entryId}:${this.page?.id}`) return;
      this.images = result.images;
      this.dialImages = result.dials || [];
      this.previewError = "";
      this._renderDeck();
      this._followPictures();
    } catch (err) {
      if (request !== this._previewRequest) return;
      // Typing in progress (e.g. half an entity id) keeps the last preview; say why it is not updated
      this.previewError = err.message || String(err);
      this._renderPreviewError();
    }
  }

  // Camera images change without a state change
  _followPictures() {
    clearTimeout(this._pictureTimer);
    const shown = [...Object.values(this.page?.keys || {}), ...Object.values(this.page?.dials || {})];
    if (!shown.some((k) => k.picture && k.entity_id?.startsWith("camera."))) return;
    this._pictureTimer = setTimeout(() => {
      if (!this.isConnected) return; // connectedCallback goes on
      if (document.hidden || this.view === "info") this._followPictures();
      else this._preview();
    }, PICTURE_PREVIEW_MS);
  }

  _renderPreviewError() {
    const box = this.shadowRoot.getElementById("preview-error");
    if (!box) return;
    box.hidden = !this.previewError;
    box.textContent = this.previewError ? this.t.previewFailed.replace("{error}", this.previewError) : "";
  }

  _maybeRefreshForStates() {
    if (!this.page || !this._hass) return;
    const ids = [...Object.values(this.page.keys), ...Object.values(this.page.dials || {})]
      .flatMap((k) => [k.entity_id, ...(k.rules || []).map((r) => r.entity_id)])
      .filter(Boolean);
    const stamp = ids.map((id) => this._hass.states[id]?.last_updated || "").join("|");
    if (stamp !== this._entityStamps) {
      this._entityStamps = stamp;
      this._schedulePreview(400);
    }
  }

  // Remove empty optional values so the backend schema accepts the draft
  _cleanKey(key) {
    const out = clone(key);
    for (const field of ["icon", "icon_off", "entity_id", "text_color", "image"]) {
      if (!out[field]) out[field] = null;
    }
    if (out.font_size === "" || out.font_size === undefined) out.font_size = null;
    out.confirm = Boolean(out.confirm);
    out.picture = Boolean(out.picture);
    out.picture_interval = Number(out.picture_interval) || 10;
    out.rules = (out.rules || []).map((rule) => ({
      ...rule,
      entity_id: rule.entity_id || null,
      attribute: (rule.attribute || "").trim() || null,
      value: String(rule.value ?? ""),
      color: rule.color || null,
      text_color: rule.text_color || null,
      icon: rule.icon || null,
      blink: Boolean(rule.blink),
    }));
    if ("rotate" in out) {
      const step = parseFloat(out.step);
      out.step = step > 0 ? step : null;
    }
    for (const slot of ACTION_SLOTS) {
      if (out[slot]) out[slot] = this._cleanAction(out[slot], out.entity_id);
    }
    return out;
  }

  // Incomplete actions become "none"; incomplete steps are left out of a sequence
  _cleanAction(action, keyEntity) {
    const none = { type: "none" };
    if (action.type === "default") {
      const entity = action.entity_id || keyEntity;
      return entity ? { type: "default", entity_id: entity } : none;
    }
    if (action.type === "action") {
      if (!action.action) return none;
      return { type: "action", action: action.action, data: action.data || {}, target: action.target || {} };
    }
    if (action.type === "page") return action.page ? { type: "page", page: action.page } : none;
    if (action.type === "delay") {
      return { type: "delay", seconds: Math.min(3600, Math.max(0.1, Number(action.seconds) || 1)) };
    }
    if (action.type === "sequence") {
      const steps = action.steps.map((step) => this._cleanAction(step, keyEntity)).filter((step) => step.type !== "none");
      return steps.length ? { type: "sequence", steps } : none;
    }
    return { type: action.type };
  }

  // A key with nothing on it and no action is not stored (it would light up in the "on" colour)
  _isEmptyKey(key) {
    return (
      !key.title && !key.icon && !key.icon_off && !key.entity_id && !key.image &&
      !(key.second_line === "text" && key.second_text) &&
      PRESS_SLOTS.every((slot) => (key[slot]?.type || "none") === "none") &&
      (key.rotate || "none") === "none"
    );
  }

  _cleanPage(page) {
    const keys = {};
    for (const [index, key] of Object.entries(page.keys)) {
      const clean = this._cleanKey(key);
      if (!this._isEmptyKey(clean)) keys[index] = clean;
    }
    const dials = {};
    for (const [index, dial] of Object.entries(page.dials || {})) {
      const clean = this._cleanKey(dial);
      if (!this._isEmptyKey(clean)) dials[index] = clean;
    }
    return { id: page.id, name: page.name, parent: page.parent || null, keys, dials };
  }

  async _save() {
    if (Object.keys(this._jsonErrors).length) {
      this.message = this.t.invalidJson;
      this._renderStatus();
      return;
    }
    const layout = { pages: this.draft.pages.map((p) => this._cleanPage(p)) };
    try {
      const result = await this._hass.callWS({
        type: "stream_assistant/layout/save",
        ...this._targetParams,
        layout,
        revision: this.revision,
      });
      this.revision = result.revision;
      this.saved = result.layout;
      this.draft = clone(result.layout);
      if (!this.draft.pages.some((p) => p.id === this.pageId)) this.pageId = ROOT_PAGE;
      this.dirty = false;
      this.message = this.t.saved;
    } catch (err) {
      this.message = err?.code === "conflict" ? this.t.conflict : String(err?.message || err);
    }
    this._renderAll();
    this._schedulePreview(0);
  }

  // Reload from the server: also the way out of a save conflict
  async _discard() {
    const pageId = this.pageId;
    this._jsonErrors = {};
    await this._loadEntry(this.entryId);
    if (this.draft.pages.some((p) => p.id === pageId)) {
      this.pageId = pageId;
      this._renderAll();
      this._schedulePreview(0);
    }
  }

  async _showOnDeck() {
    if (this.dirty) await this._save();
    const result = await this._hass.callWS({
      type: "stream_assistant/show_page",
      entry_id: this.entryId,
      page_id: this.pageId,
    });
    this.info.current_page = result.current_page;
    this._renderTabs();
  }

  // Templates

  get _infoActive() {
    return this.view === "info" && !this.isTemplate;
  }

  // Unsaved keys or unsaved behaviour: ask before throwing them away
  _confirmLeave() {
    return (!this.dirty && !this.behaviorDirty) || confirm(this.t.leaveUnsaved);
  }

  async _afterTemplateChange(kind, id) {
    await this._refreshLists();
    await this._loadTarget(kind, id);
  }

  _openTemplateDialog() {
    const t = this.t;
    this._picker = { kind: "template" };
    const dlg = this.shadowRoot.getElementById("picker");
    const models = this.models
      .map((m) => `<option value="${esc(m.id)}">${esc(m.name)} (${m.cols} × ${m.rows})</option>`)
      .join("") + `<option value="grid">${esc(t.freeGrid)}</option>`;
    dlg.innerHTML = `
      <div class="dlg-head"><h2>${t.newTemplate}</h2><button type="button" class="icon-btn" data-role="pk-close" aria-label="${esc(t.close)}"><ha-icon icon="mdi:close"></ha-icon></button></div>
      <div class="dlg-body">
        <p class="help">${t.templateHelp}</p>
        <label>${t.templateName}<input id="tpl-name" maxlength="60" placeholder="${esc(t.templateNamePlaceholder)}"></label>
        <label>${t.model}<select id="tpl-model">${models}</select></label>
        <div class="grid-size" id="tpl-grid" hidden>
          <label>${t.cols}<input id="tpl-cols" type="number" min="1" max="16" value="5"></label>
          <label>${t.rows}<input id="tpl-rows" type="number" min="1" max="8" value="3"></label>
          <label>${t.dials}<input id="tpl-dials" type="number" min="0" max="8" value="0"></label>
        </div>
      </div>
      <div class="dlg-foot">
        <button type="button" class="btn" data-role="pk-close">${t.cancel}</button>
        <button type="button" class="btn primary" data-role="tpl-create">${t.create}</button>
      </div>`;
    dlg.showModal();
    this.shadowRoot.getElementById("tpl-name").focus();
  }

  async _createTemplate() {
    const name = this.shadowRoot.getElementById("tpl-name").value.trim();
    let model = this.shadowRoot.getElementById("tpl-model").value;
    if (model === "grid") {
      const value = (id, min, max) => Math.max(min, Math.min(max, Math.round(Number(this.shadowRoot.getElementById(id).value) || min)));
      const dials = value("tpl-dials", 0, 8);
      model = `grid_${value("tpl-cols", 1, 16)}x${value("tpl-rows", 1, 8)}${dials ? `_d${dials}` : ""}`;
    }
    if (!name) return;
    if (!this._confirmLeave()) return;
    this._closePicker();
    const result = await this._hass.callWS({ type: "stream_assistant/template/create", name, model });
    await this._afterTemplateChange("template", result.template_id);
  }

  // Import of Elgato Stream Deck app profiles (profile_import.py)

  _openImportDialog() {
    if (!this._confirmLeave()) return;
    this._picker = { kind: "import" };
    this._import = { step: "file", error: "" };
    this._renderImport();
    this.shadowRoot.getElementById("picker").showModal();
  }

  _renderImport() {
    const t = this.t;
    const state = this._import;
    const dlg = this.shadowRoot.getElementById("picker");
    let body = "";
    let foot = `<button type="button" class="btn" data-role="pk-close">${t.close}</button>`;
    if (state.step === "file") {
      body = `<p class="help">${t.importHelp}</p>
        <label>${t.importFile}<input id="imp-file" type="file" accept=".streamDeckProfile,.streamDeckProfilesBackup,.zip"></label>
        ${state.busy ? `<p>${t.importReading}</p>` : ""}`;
      foot = `<button type="button" class="btn" data-role="pk-close">${t.cancel}</button>
        <button type="button" class="btn primary" data-role="imp-upload" ${state.busy ? "disabled" : ""}>${t.importUpload}</button>`;
    } else if (state.step === "choose") {
      const single = state.profiles.length === 1;
      body = state.profiles
        .map((p, i) => {
          const models = this.models.map((m) => [m.id, `${m.name} (${m.cols} × ${m.rows})`]);
          if (!models.some(([id]) => id === p.suggested_model)) {
            const grid = /^grid_(\d+)x(\d+)/.exec(p.suggested_model);
            models.push([p.suggested_model, grid ? `${grid[1]} × ${grid[2]}` : p.suggested_model]);
          }
          const options = models
            .map(([id, name]) => `<option value="${esc(id)}" ${id === p.suggested_model ? "selected" : ""}>${esc(name)}</option>`)
            .join("");
          const info = t.importProfileInfo
            .replace("{pages}", p.pages)
            .replace("{folders}", p.folders)
            .replace("{ha}", p.ha_controls)
            .replace("{controls}", p.controls);
          return `<fieldset class="imp-profile">
            <label class="check"><input type="checkbox" id="imp-use-${i}" ${single || p.ha_controls ? "checked" : ""}> <b>${esc(p.name)}</b></label>
            <p class="help">${esc(info)}</p>
            <label>${t.templateName}<input id="imp-name-${i}" maxlength="60" value="${esc(p.name)}"></label>
            <label>${t.model}<select id="imp-model-${i}">${options}</select></label>
          </fieldset>`;
        })
        .join("");
      foot = `<button type="button" class="btn" data-role="pk-close">${t.cancel}</button>
        <button type="button" class="btn primary" data-role="imp-create" ${state.busy ? "disabled" : ""}>${t.importStart}</button>`;
    } else {
      body = state.results.map((r) => this._importResultHtml(r)).join("");
      foot = `<button type="button" class="btn" data-role="imp-copy">${t.importCopy}</button>
        <button type="button" class="btn" data-role="pk-close">${t.close}</button>
        <button type="button" class="btn primary" data-role="imp-open">${t.importOpen}</button>`;
    }
    dlg.innerHTML = `
      <div class="dlg-head"><h2>${state.step === "done" ? t.importDone : t.importElgato}</h2><button type="button" class="icon-btn" data-role="pk-close" aria-label="${esc(t.close)}"><ha-icon icon="mdi:close"></ha-icon></button></div>
      <div class="dlg-body">${body}${state.error ? `<p class="warn-text">${esc(state.error)}</p>` : ""}</div>
      <div class="dlg-foot">${foot}</div>`;
  }

  _importLines(result) {
    const t = this.t;
    const where = (r) =>
      r.control === "dial"
        ? t.importDial.replace("{c}", r.col + 1)
        : t.importKey.replace("{c}", r.col + 1).replace("{r}", r.row + 1);
    const line = (r) => {
      const reason = (t.importReasons[r.reason] || r.reason).replace("{detail}", r.detail);
      const label = [r.title, r.action].filter(Boolean).join(" – ");
      const detail = r.detail && !["moved", "link_added"].includes(r.reason) ? ` (${r.detail})` : "";
      return { page: r.page, where: where(r), label, text: reason + detail };
    };
    return {
      skipped: result.report.filter((r) => r.skipped).map(line),
      changed: result.report.filter((r) => !r.skipped).map(line),
    };
  }

  _importResultHtml(result) {
    const t = this.t;
    const { skipped, changed } = this._importLines(result);
    const table = (title, lines) =>
      lines.length
        ? `<h3>${esc(title)} (${lines.length})</h3><table class="imp-report"><tbody>${lines
            .map((l) => `<tr><td>${esc(l.page)}</td><td>${esc(l.where)}</td><td>${esc(l.label)}</td><td>${esc(l.text)}</td></tr>`)
            .join("")}</tbody></table>`
        : "";
    const summary = t.importSummary
      .replace("{name}", result.name)
      .replace("{pages}", result.pages)
      .replace("{controls}", result.controls)
      .replace("{images}", result.images);
    return `<section class="imp-result"><p><b>${esc(summary)}</b></p>
      ${result.image_folder ? `<p class="help">${esc(t.importImages.replace("{folder}", result.image_folder))}</p>` : ""}
      ${skipped.length || changed.length ? table(t.importSkipped, skipped) + table(t.importChanged, changed) : `<p>${t.importNothing}</p>`}
    </section>`;
  }

  async _uploadImport() {
    const t = this.t;
    const file = this.shadowRoot.getElementById("imp-file")?.files?.[0];
    if (!file) return;
    const form = new FormData();
    form.append("file", file, file.name);
    this._import = { step: "file", busy: true, error: "" };
    this._renderImport();
    try {
      const response = await this._hass.fetchWithAuth("/api/stream_assistant/import/elgato", { method: "POST", body: form });
      const data = await response.json().catch(() => ({ error: `HTTP ${response.status}` }));
      if (!response.ok) throw new Error(t.importErrors[data.error] || data.error || `HTTP ${response.status}`);
      this._import = { step: "choose", token: data.token, profiles: data.profiles, error: "" };
    } catch (err) {
      this._import = { step: "file", error: err.message || String(err) };
    }
    this._renderImport();
  }

  async _createImport() {
    const t = this.t;
    const state = this._import;
    const root = this.shadowRoot;
    const chosen = state.profiles
      .map((p, i) => ({
        use: root.getElementById(`imp-use-${i}`).checked,
        id: p.id,
        name: root.getElementById(`imp-name-${i}`).value.trim().slice(0, 60) || p.name,
        model: root.getElementById(`imp-model-${i}`).value,
      }))
      .filter((c) => c.use)
      .map(({ use, ...c }) => c);
    if (!chosen.length) {
      state.error = t.importNone;
      this._renderImport();
      return;
    }
    state.busy = true;
    state.error = "";
    this._renderImport();
    try {
      const result = await this._hass.callWS({ type: "stream_assistant/import/create", token: state.token, profiles: chosen });
      this._import = { step: "done", results: result.templates, error: "" };
      await this._refreshLists();
    } catch (err) {
      state.busy = false;
      state.error = err.message || String(err);
    }
    this._renderImport();
  }

  async _copyImportReport() {
    const lines = [];
    for (const result of this._import.results) {
      const { skipped, changed } = this._importLines(result);
      lines.push(`# ${result.name}`);
      for (const [title, rows] of [[this.t.importSkipped, skipped], [this.t.importChanged, changed]]) {
        if (rows.length) lines.push(`## ${title}`, ...rows.map((l) => `- ${l.page}, ${l.where}: ${[l.label, l.text].filter(Boolean).join(" – ")}`));
      }
      lines.push("");
    }
    try {
      await navigator.clipboard.writeText(lines.join("\n"));
      this._import.error = "";
      this.message = this.t.importCopied;
      this._renderStatus();
    } catch (err) {
      this._import.error = err.message || String(err);
      this._renderImport();
    }
  }

  // Export and import of layout files (layout_io.py)

  _openFilesDialog() {
    if (!this._confirmLeave()) return;
    this._picker = { kind: "files" };
    this._files = { busy: false, error: "" };
    this._renderFiles();
    this.shadowRoot.getElementById("picker").showModal();
  }

  _renderFiles() {
    const t = this.t;
    const state = this._files;
    const busy = state.busy ? "disabled" : "";
    this.shadowRoot.getElementById("picker").innerHTML = `
      <div class="dlg-head"><h2>${t.filesTitle}</h2><button type="button" class="icon-btn" data-role="pk-close" aria-label="${esc(t.close)}"><ha-icon icon="mdi:close"></ha-icon></button></div>
      <div class="dlg-body">
        <p class="help">${esc(t.filesHelp)}</p>
        <h3>${t.exportTitle}</h3>
        <div class="row-buttons">
          ${this.entryId ? `<button type="button" class="btn" data-role="exp-current" ${busy}>${t.exportCurrent}</button>` : ""}
          <button type="button" class="btn" data-role="exp-all" ${busy}>${t.exportAll}</button>
        </div>
        <p class="help">${esc(t.exportHelp)}</p>
        ${state.done ? `<p>${esc(t.exportDone.replace("{file}", state.done))}</p>` : ""}
        <h3>${t.importLayoutTitle}</h3>
        <p class="help">${esc(t.importLayoutHelp)}</p>
        <label>${t.layoutFile}<input id="lay-file" type="file" accept=".json,application/json"></label>
        ${state.busy ? `<p>${t.importReading}</p>` : ""}
        ${state.error ? `<p class="warn-text">${esc(state.error)}</p>` : ""}
      </div>
      <div class="dlg-foot">
        <button type="button" class="btn" data-role="pk-close">${t.close}</button>
        <button type="button" class="btn primary" data-role="lay-upload" ${busy}>${t.importLayoutStart}</button>
      </div>`;
  }

  async _exportLayout(all) {
    const state = this._files;
    state.busy = true;
    state.error = "";
    this._renderFiles();
    try {
      const params = all ? { all: true } : this._targetParams;
      const content = await this._hass.callWS({ type: "stream_assistant/export", ...params });
      const base = all ? "stream-assistant-backup" : `stream-assistant-${content.items[0]?.name || "layout"}`;
      const file = `${base.toLowerCase().replace(/[^a-z0-9äöü]+/g, "-").replace(/^-|-$/g, "")}.json`;
      const url = URL.createObjectURL(new Blob([JSON.stringify(content, null, 1)], { type: "application/json" }));
      const link = document.createElement("a");
      link.href = url;
      link.download = file;
      link.click();
      setTimeout(() => URL.revokeObjectURL(url), 10000);
      this._files = { busy: false, error: "", done: file };
    } catch (err) {
      this._files = { busy: false, error: err.message || String(err) };
    }
    this._renderFiles();
  }

  async _uploadLayout() {
    const t = this.t;
    const file = this.shadowRoot.getElementById("lay-file")?.files?.[0];
    if (!file) return;
    const form = new FormData();
    form.append("file", file, file.name);
    this._files = { busy: true, error: "" };
    this._renderFiles();
    try {
      const response = await this._hass.fetchWithAuth("/api/stream_assistant/import/layout", { method: "POST", body: form });
      const data = await response.json().catch(() => ({ error: `HTTP ${response.status}` }));
      if (!response.ok) throw new Error(t.importErrors[data.error] || data.error || `HTTP ${response.status}`);
      await this._refreshLists();
      // The Elgato import's report view shows what was created
      this._picker = { kind: "import" };
      this._import = { step: "done", results: data.templates, error: "" };
      this._renderImport();
    } catch (err) {
      this._files = { busy: false, error: err.message || String(err) };
      this._renderFiles();
    }
  }

  async _openImported() {
    const first = this._import.results[0];
    this._closePicker();
    if (first) await this._afterTemplateChange("template", first.template_id);
  }

  async _saveAsTemplate() {
    const t = this.t;
    if (this.dirty) await this._save();
    const name = prompt(t.templateName, this.info.title);
    if (!name) return;
    await this._hass.callWS({ type: "stream_assistant/template/create", name: name.slice(0, 60), from_entry_id: this.entryId });
    await this._afterTemplateChange("entry", this.entryId);
    this.message = t.savedAsTemplate;
    this._renderStatus();
  }

  async _link(templateId) {
    const t = this.t;
    if (!templateId || !this._confirmLeave() || !confirm(t.confirmLink)) {
      this._renderLinkBar();
      return;
    }
    const result = await this._hass.callWS({ type: "stream_assistant/link", entry_id: this.entryId, template_id: templateId });
    await this._afterTemplateChange("entry", this.entryId);
    if (result.dropped) {
      this.message = t.droppedKeys.replace("{n}", result.dropped);
      this._renderStatus();
    }
  }

  async _detach() {
    if (!this._confirmLeave() || !confirm(this.t.confirmDetach)) return;
    await this._hass.callWS({ type: "stream_assistant/detach", entry_id: this.entryId });
    await this._afterTemplateChange("entry", this.entryId);
  }

  async _renameTemplate() {
    const name = prompt(this.t.rename, this.info.title);
    if (!name) return;
    await this._hass.callWS({ type: "stream_assistant/template/rename", template_id: this.entryId, name: name.slice(0, 60) });
    await this._refreshLists();
    this.info.title = name.slice(0, 60);
    this._renderAll();
  }

  async _renameDeck() {
    const fallback = this.info.default_title || this.info.title;
    const name = prompt(this.t.renameDeck.replace("{name}", fallback), this.info.title);
    if (name === null) return;
    try {
      const result = await this._hass.callWS({ type: "stream_assistant/rename", entry_id: this.entryId, name: name.trim().slice(0, 60) });
      await this._refreshLists();
      this.info.title = result.title;
      this._renderAll();
    } catch (err) {
      this.message = err.message || String(err);
      this._renderStatus();
    }
  }

  async _deleteTemplate() {
    if (!confirm(this.t.confirmDeleteTemplate)) return;
    await this._hass.callWS({ type: "stream_assistant/template/delete", template_id: this.entryId });
    await this._refreshLists();
    this.dirty = false;
    if (this.entries.length) await this._loadTarget("entry", this.entries[0].entry_id);
    else if (this.templates.length) await this._loadTarget("template", this.templates[0].template_id);
    else {
      this.info = null;
      this._renderAll();
    }
  }

  // A folder below the current page, or a top-level page (parent null, no back key)
  _addPage(parent) {
    const name = prompt(parent ? this.t.folderName : this.t.pageName);
    if (!name) return;
    const page = { id: newId(), name: name.slice(0, 40), parent, keys: {} };
    this.draft.pages.push(page);
    this.pageId = page.id;
    this.selected = null;
    this._changed();
    this._renderAll();
  }

  _renamePage() {
    const name = prompt(this.t.rename, this.page.name);
    if (!name) return;
    this.page.name = name.slice(0, 40);
    this._changed();
    this._renderTabs();
  }

  // Folder: becomes a top-level page. Page: becomes a folder of the root page, and what is
  // on its first key moves to the first free place, as the back key would hide it.
  _convertPage() {
    const page = this.page;
    if (page.id === ROOT_PAGE) return;
    if (page.parent) {
      page.parent = null;
    } else {
      if (page.keys["0"]) {
        const free = this._freePlace(page, false, 1);
        if (free === null) {
          this.message = this.t.noRoomForBack.replace("{page}", () => page.name);
          this._renderStatus();
          return;
        }
        page.keys[String(free)] = page.keys["0"];
        delete page.keys["0"];
      }
      page.parent = ROOT_PAGE;
    }
    this.selected = null;
    this._changed();
    this._renderAll();
  }

  // The first empty key (or dial) of a page, null when it is full
  _freePlace(page, dial, first = 0) {
    const model = this.info?.model;
    const controls = this._controls(page, dial);
    const count = dial ? model?.dials : model?.key_count;
    for (let n = first; n < (count || 0); n += 1) {
      if (!controls[String(n)]) return n;
    }
    return null;
  }

  _deletePage() {
    if (this.page.id === ROOT_PAGE) return;
    const question = this.page.parent ? this.t.confirmDeleteFolder : this.t.confirmDeletePage;
    if (!confirm(question.replace("{name}", () => this.page.name))) return;
    const doomed = new Set([this.page.id]);
    let grew = true;
    while (grew) {
      grew = false;
      for (const p of this.draft.pages) {
        if (p.parent && doomed.has(p.parent) && !doomed.has(p.id)) {
          doomed.add(p.id);
          grew = true;
        }
      }
    }
    const parent = this.page.parent || ROOT_PAGE;
    this.draft.pages = this.draft.pages.filter((p) => !doomed.has(p.id));
    // Keys that opened a deleted page do nothing now
    const gone = (action) => action?.type === "page" && doomed.has(action.page);
    for (const p of this.draft.pages) {
      for (const key of [...Object.values(p.keys), ...Object.values(p.dials || {})]) {
        for (const slot of ACTION_SLOTS) {
          if (gone(key[slot])) key[slot] = { type: "none" };
          else if (key[slot]?.steps) key[slot].steps = key[slot].steps.filter((step) => !gone(step));
        }
      }
    }
    this.pageId = parent;
    this.selected = null;
    this._changed();
    this._renderAll();
  }

  // Rendering

  _renderShell() {
    this.shadowRoot.innerHTML = `
      <style>${STYLE}</style>
      <div class="toolbar">
        <ha-menu-button></ha-menu-button>
        <div class="main-title">Stream Assistant</div>
        <nav class="header-views" id="header-views"></nav>
      </div>
      <div class="content" id="content"></div>
      <dialog id="picker" class="dlg"></dialog>`;
    const menu = this.shadowRoot.querySelector("ha-menu-button");
    menu.hass = this._hass;
    menu.narrow = this._narrow;
    this.shadowRoot.addEventListener("click", (ev) => this._onClick(ev));
    this.shadowRoot.addEventListener("input", (ev) => this._onInput(ev));
    this.shadowRoot.addEventListener("change", (ev) => this._onChange(ev));
    // Dragging uses pointer events: HTML drag and drop cannot drag buttons in Firefox, needs
    // workarounds on touch screens, and stops when a preview repaints the dragged key
    this.shadowRoot.addEventListener("pointerdown", (ev) => this._onPointerDown(ev));
    this.shadowRoot.addEventListener("click", (ev) => this._swallowClick(ev), true);
    this.shadowRoot.addEventListener("contextmenu", (ev) => this._drag?.active && ev.preventDefault());
  }

  // Drag and drop: a key or dial onto another of its kind swaps them; onto a page tab moves it
  // there. Mouse drags start after a few pixels, touch drags after holding the key.
  _onPointerDown(ev) {
    if (ev.button !== 0 || this._drag) return;
    const el = ev.target.closest?.('[data-role="key"][data-drag]');
    if (!el) return;
    const raw = el.dataset.key;
    const drag = {
      pageId: this.pageId,
      sel: raw.startsWith("d") ? raw : Number(raw),
      id: ev.pointerId,
      touch: ev.pointerType !== "mouse",
      x: ev.clientX,
      y: ev.clientY,
      active: false,
      source: el,
    };
    this._drag = drag;
    const move = (e) => this._onPointerMove(e);
    const up = (e) => this._onPointerUp(e);
    // A touch drag blocks scrolling once it has started
    const touchMove = (e) => drag.active && e.cancelable && e.preventDefault();
    drag.cleanup = () => {
      clearTimeout(drag.timer);
      window.removeEventListener("pointermove", move);
      window.removeEventListener("pointerup", up);
      window.removeEventListener("pointercancel", up);
      window.removeEventListener("touchmove", touchMove);
    };
    window.addEventListener("pointermove", move);
    window.addEventListener("pointerup", up);
    window.addEventListener("pointercancel", up);
    window.addEventListener("touchmove", touchMove, { passive: false });
    if (drag.touch) drag.timer = setTimeout(() => this._startDrag(), TOUCH_HOLD_MS);
  }

  _onPointerMove(ev) {
    const drag = this._drag;
    if (!drag || ev.pointerId !== drag.id) return;
    const moved = Math.hypot(ev.clientX - drag.x, ev.clientY - drag.y);
    if (!drag.active) {
      // A touch that moves before the hold time is a scroll
      if (drag.touch && moved > DRAG_THRESHOLD) this._endDrag();
      else if (!drag.touch && moved > DRAG_THRESHOLD) this._startDrag();
      if (!this._drag?.active) return;
    }
    ev.preventDefault();
    drag.ghost.style.transform = `translate(${ev.clientX}px, ${ev.clientY}px)`;
    const target = this._dropTarget(ev.clientX, ev.clientY);
    if (drag.dropEl && drag.dropEl !== target?.el) drag.dropEl.classList.remove("drop");
    drag.dropEl = target?.el || null;
    target?.el.classList.add("drop");
  }

  _startDrag() {
    const drag = this._drag;
    if (!drag || drag.active) return;
    drag.active = true;
    const rect = drag.source.getBoundingClientRect();
    const ghost = document.createElement("div");
    ghost.className = "drag-ghost";
    ghost.innerHTML = drag.source.innerHTML;
    const size = Math.min(rect.width, 80);
    ghost.style.cssText = `width:${size}px;height:${Math.min(rect.height, 80)}px;margin:${-size / 2}px 0 0 ${-size / 2}px;transform:translate(${drag.x}px, ${drag.y}px)`;
    this.shadowRoot.appendChild(ghost);
    drag.ghost = ghost;
    drag.source.classList.add("lifted");
    navigator.vibrate?.(15);
  }

  _onPointerUp(ev) {
    const drag = this._drag;
    if (!drag || ev.pointerId !== drag.id) return;
    const target = drag.active && ev.type === "pointerup" ? this._dropTarget(ev.clientX, ev.clientY) : null;
    // The click that follows the end of a drag must not select the key under the pointer
    if (drag.active) this._swallowUntil = Date.now() + 400;
    this._endDrag();
    if (!target || drag.pageId !== this.pageId) return;
    if (target.page) this._moveToPage(drag.sel, target.page);
    else this._swapControls(drag.sel, target.sel);
  }

  _swallowClick(ev) {
    if (this._swallowUntil && Date.now() < this._swallowUntil) {
      this._swallowUntil = 0;
      ev.stopPropagation();
      ev.preventDefault();
    }
  }

  _dropTarget(x, y) {
    const drag = this._drag;
    if (!drag) return null;
    const el = this.shadowRoot.elementFromPoint(x, y)?.closest?.('[data-role="key"], [data-role="page"]');
    if (!el) return null;
    if (el.dataset.role === "page") {
      return el.dataset.page !== drag.pageId ? { el, page: el.dataset.page } : null;
    }
    const raw = el.dataset.key;
    const sel = raw.startsWith("d") ? raw : Number(raw);
    if (sel === drag.sel || isDial(sel) !== isDial(drag.sel) || this._isBackKey(sel)) return null;
    return { el, sel };
  }

  _endDrag() {
    const drag = this._drag;
    if (!drag) return;
    this._drag = null;
    drag.cleanup();
    drag.ghost?.remove();
    drag.dropEl?.classList.remove("drop");
    drag.source.classList.remove("lifted");
    // A preview that arrived during the drag was held back
    if (this._deckPending) this._renderDeck();
  }

  _controls(page, dial) {
    if (!dial) return page.keys;
    if (!page.dials) page.dials = {};
    return page.dials;
  }

  _swapControls(from, to) {
    const dial = isDial(from);
    const controls = this._controls(this.page, dial);
    const [a, b] = dial ? [String(dialIndex(from)), String(dialIndex(to))] : [String(from), String(to)];
    const moving = controls[a];
    if (controls[b]) controls[a] = controls[b];
    else delete controls[a];
    controls[b] = moving;
    // Keep the old preview images in place until the new preview arrives
    const images = dial ? this.dialImages : this.images;
    const [i, j] = dial ? [dialIndex(from), dialIndex(to)] : [from, to];
    [images[i], images[j]] = [images[j], images[i]];
    if (this.selected === from) this.selected = to;
    else if (this.selected === to) this.selected = from;
    this._changed();
    this._renderDeck();
    this._renderForm();
  }

  _moveToPage(sel, pageId) {
    const target = this.draft.pages.find((p) => p.id === pageId);
    const model = this.info?.model;
    if (!target || !model) return;
    const dial = isDial(sel);
    const controls = this._controls(target, dial);
    // In folders the first key always goes back
    const free = this._freePlace(target, dial, !dial && target.parent ? 1 : 0);
    if (free === null) {
      const name = target.id === ROOT_PAGE ? this.t.root : target.name;
      this.message = this.t.pageFull.replace("{page}", name);
      this._renderStatus();
      return;
    }
    const source = this._controls(this.page, dial);
    const index = String(dial ? dialIndex(sel) : sel);
    controls[String(free)] = source[index];
    delete source[index];
    if (dial) this.dialImages[dialIndex(sel)] = undefined;
    else this.images[sel] = undefined;
    if (this.selected === sel) this.selected = null;
    this._changed();
    this._renderDeck();
    this._renderForm();
  }

  _renderAll() {
    const t = this.t;
    const content = this.shadowRoot.getElementById("content");
    if (!this.entries.length && !this.templates.length) {
      content.innerHTML = `<div class="card empty">${esc(this.message || t.noEntries)}
        <p><button class="btn" data-role="new-template">${t.newTemplate}</button>
        <button class="btn" data-role="import-elgato">${t.importElgato}</button></p></div>`;
      return;
    }
    const option = (kind, id, title) => {
      const selected = kind === this.targetKind && id === this.entryId;
      return `<option value="${kind}:${esc(id)}" ${selected ? "selected" : ""}>${esc(title)}</option>`;
    };
    const entryOptions = this.entries.map((e) => option("entry", e.entry_id, e.title)).join("");
    const templateOptions = this.templates
      .map((tpl) => option("template", tpl.template_id, `${tpl.title} (${tpl.model?.name || "?"})`))
      .join("");
    content.innerHTML = `
      <div class="topbar">
        <label class="inline">${t.device}
          <select data-role="entry">
            ${entryOptions ? `<optgroup label="${esc(t.devices)}">${entryOptions}</optgroup>` : ""}
            ${templateOptions ? `<optgroup label="${esc(t.templatesGroup)}">${templateOptions}</optgroup>` : ""}
          </select>
        </label>
        <button class="btn small" data-role="new-template">${t.newTemplate}</button>
        <button class="btn small" data-role="import-elgato" title="${esc(t.importElgato)}" aria-label="${esc(t.importElgato)}"><ha-icon icon="mdi:import"></ha-icon></button>
        <button class="btn small" data-role="layout-files" title="${esc(t.filesTitle)}" aria-label="${esc(t.filesTitle)}"><ha-icon icon="mdi:file-swap-outline"></ha-icon></button>
        <span id="status-chip"></span>
        <span class="spacer"></span>
        <span id="status-text" class="status-text"></span>
        ${this._infoActive
          ? "" /* The info view has its own "save behaviour" button; these act on the keys */
          : `<button class="btn" data-role="discard">${t.discard}</button>
        <button class="btn primary" data-role="save">${t.save}</button>`}
      </div>
      <div class="linkbar card" id="linkbar"></div>
      ${!this.isTemplate && this.view === "info" ? this._infoViewHtml() : `<div class="layout">
        <section class="left">
          <div class="tabs" id="tabs"></div>
          <div class="card deck-card">
            <div class="deck" id="deck"></div>
            <p class="warn-text" id="preview-error" hidden></p>
            <p class="hint">${t.hint}</p>
          </div>
        </section>
        <aside class="card right" id="form"></aside>
      </div>`}`;
    this._renderStatus();
    this._renderHeaderViews();
    this._renderLinkBar();
    this._renderTabs();
    this._renderDeck();
    this._renderForm();
    this._renderFacts();
  }

  // View switch lives in the header bar, like tabs of HA's own pages
  _renderHeaderViews() {
    const t = this.t;
    const views = this.shadowRoot.getElementById("header-views");
    if (!views) return;
    if (this.isTemplate || !this.entries.length) {
      views.innerHTML = "";
      return;
    }
    const tab = (view, icon, label) =>
      `<button class="header-tab ${this.view === view ? "active" : ""}" data-role="view" data-view="${view}" aria-pressed="${this.view === view}" aria-label="${esc(label)}">
        <ha-icon icon="${icon}"></ha-icon><span>${label}</span></button>`;
    views.innerHTML = tab("keys", "mdi:keyboard-outline", t.viewKeys) + tab("info", "mdi:information-outline", t.viewInfo);
  }

  // Info & behavior view (docks only)

  async _showView(view) {
    this.view = view;
    clearInterval(this._infoTimer);
    this._infoTimer = null;
    this.behaviorDirty = false;
    this._behaviorErrors = new Set();
    if (view === "info") {
      await this._loadInfo();
      this.behaviorDraft = clone(this.dockInfo.behavior);
      this._infoTimer = setInterval(() => this._loadInfo().then(() => this._renderFacts()), 5000);
    }
    this._renderAll();
    if (view === "keys") this._schedulePreview(0);
  }

  async _loadInfo() {
    try {
      this.dockInfo = await this._hass.callWS({ type: "stream_assistant/info", entry_id: this.entryId });
    } catch (err) {
      this.message = String(err?.message || err);
    }
  }

  disconnectedCallback() {
    clearTimeout(this._pictureTimer);
    clearInterval(this._infoTimer);
    this._infoTimer = null;
  }

  connectedCallback() {
    this._followPictures();
    // Coming back to the panel: keep the info page live again
    if (this.view === "info" && !this._infoTimer && this.entryId && !this.isTemplate) {
      this._infoTimer = setInterval(() => this._loadInfo().then(() => this._renderFacts()), 5000);
    }
  }

  _fmtDate(iso) {
    if (!iso) return "–";
    return new Date(iso).toLocaleString(this._hass?.locale?.language || undefined, {
      dateStyle: "short",
      timeStyle: "short",
    });
  }

  _renderFacts() {
    const facts = this.shadowRoot.getElementById("facts");
    if (!facts || !this.dockInfo) return;
    const t = this.t;
    const i = this.dockInfo;
    const yes = (v) => (v ? t.connected : t.disconnected);
    const tpl = i.layout.template_id ? this.templates.find((x) => x.template_id === i.layout.template_id)?.title || "?" : t.ownLayout;
    const page = this.draft?.pages.find((p) => p.id === i.layout.current_page);
    let brightness = `${i.brightness.current} %`;
    if (i.brightness.dimmed) brightness += ` (${t.stateDimmed})`;
    else if (i.brightness.night_active) brightness += ` (${t.stateNight})`;
    const deckFacts = [
      [t.factDeck, ""],
      [t.factModel, i.deck.model || "–"],
      [t.factSerial, i.deck.serial || "–"],
      [t.factFirmware, i.deck.firmware || "–"],
      [t.factConnection, yes(i.deck.connected)],
      [t.factSince, this._fmtDate(i.deck.connected_since)],
      [t.factKeys, i.deck.key_count ?? "–"],
    ];
    const hardware = i.virtual
      ? [
          [t.factPanel, ""],
          [t.factGrid, i.deck.model || "–"],
          [t.factKeys, i.deck.key_count ?? "–"],
        ]
      : i.kind === "bridge"
      ? [
          [t.factBridge, ""],
          [t.factName, i.dock.name || "–"],
          [t.factVersion, i.dock.firmware || "–"],
          [t.factAddress, i.dock.host],
          [t.factConnection, yes(i.dock.connected)],
          ...deckFacts,
        ]
      : [
          [t.factDock, ""],
          [t.factSerial, i.dock.serial],
          [t.factFirmware, i.dock.firmware || "–"],
          [t.factAddress, i.dock.host],
          [t.factMac, i.dock.mac || "–"],
          [t.factConnection, yes(i.dock.connected)],
          [t.factDeck, ""],
          [t.factModel, i.deck.model || "–"],
          [t.factSerial, i.deck.serial || "–"],
          [t.factFirmware, i.deck.firmware || "–"],
          [t.factConnection, yes(i.deck.connected)],
          [t.factSince, this._fmtDate(i.deck.connected_since)],
          [t.factKeys, i.deck.key_count ?? "–"],
        ];
    const rows = [
      ...hardware,
      [t.factDisplay, ""],
      [t.factBrightnessSet, `${i.brightness.base} %`],
      [t.factBrightnessNow, brightness],
      [t.factDimsAt, i.brightness.dims_at ? this._fmtDate(i.brightness.dims_at) : "–"],
      [t.factLayout, ""],
      [t.factTemplate, tpl],
      [t.factPages, `${i.layout.pages} (${i.layout.folders} ${t.factFolders})`],
      [t.factAssigned, i.layout.keys],
      [t.factCurrentPage, page ? (page.id === ROOT_PAGE ? t.root : page.name) : i.layout.current_page],
    ];
    facts.innerHTML = rows
      .map(([k, v]) => (v === "" ? `<dt class="fact-group">${esc(k)}</dt>` : `<dt>${esc(k)}</dt><dd>${esc(v)}</dd>`))
      .join("");
  }

  _infoViewHtml() {
    const t = this.t;
    const b = this.behaviorDraft || { night: {}, idle: {} };
    const n = b.night;
    const idle = b.idle;
    const checked = (v) => (v ? "checked" : "");
    return `<div class="layout">
      <section class="card info-card">
        <h2>${t.infoTitle}</h2>
        <dl class="facts" id="facts"></dl>
      </section>
      <section class="card info-card">
        <h2>${t.behaviorTitle}</h2>
        <div class="section">
          <label class="check toggle"><input type="checkbox" data-bfield="night.enabled" ${checked(n.enabled)}>${t.nightTitle}</label>
          <p class="help">${t.nightHelp}</p>
          <div class="grid2 ${n.enabled ? "" : "disabled"}">
            <label>${t.nightMode}<select data-bfield="night.mode">
              <option value="time" ${n.mode === "time" ? "selected" : ""}>${t.nightModeTime}</option>
              <option value="sun" ${n.mode === "sun" ? "selected" : ""}>${t.nightModeSun}</option>
            </select></label>
            <label>${t.nightBrightness}<input type="number" min="0" max="100" data-bfield="night.brightness" value="${esc(n.brightness)}"></label>
            ${n.mode === "sun" ? "" : `<label>${t.from}<input type="time" data-bfield="night.start" value="${esc(n.start)}"></label>
            <label>${t.to}<input type="time" data-bfield="night.end" value="${esc(n.end)}"></label>`}
          </div>
        </div>
        <div class="section">
          <label class="check toggle"><input type="checkbox" data-bfield="idle.enabled" ${checked(idle.enabled)}>${t.idleTitle}</label>
          <p class="help">${t.idleHelp}</p>
          <div class="grid2 ${idle.enabled ? "" : "disabled"}">
            <label>${t.idleTimeout}<input type="number" min="5" max="86400" data-bfield="idle.timeout" value="${esc(idle.timeout)}"></label>
            <label>${t.idleBrightness}<input type="number" min="0" max="100" data-bfield="idle.brightness" value="${esc(idle.brightness)}"></label>
            <label>${t.idleWhen}<select data-bfield="idle.when">
              <option value="always" ${idle.when === "always" ? "selected" : ""}>${t.idleWhenAlways}</option>
              <option value="night" ${idle.when === "night" ? "selected" : ""}>${t.idleWhenNight}</option>
              <option value="time" ${idle.when === "time" ? "selected" : ""}>${t.idleWhenTime}</option>
            </select></label>
            <span></span>
            ${idle.when === "time" ? `<label>${t.from}<input type="time" data-bfield="idle.start" value="${esc(idle.start)}"></label>
            <label>${t.to}<input type="time" data-bfield="idle.end" value="${esc(idle.end)}"></label>` : ""}
          </div>
          ${idle.when === "night" ? `<p class="help">${t.idleWhenNightHelp}</p>` : ""}
          <label class="check"><input type="checkbox" data-bfield="idle.wake_only" ${checked(idle.wake_only)}>${t.wakeOnly}</label>
        </div>
        <div class="form-foot"><button class="btn primary" data-role="save-behavior">${t.saveBehavior}</button></div>
      </section>
    </div>`;
  }

  _onBehaviorInput(el) {
    const [group, field] = el.dataset.bfield.split(".");
    let value = el.value;
    if (el.type === "checkbox") value = el.checked;
    else if (el.type === "number" || el.type === "time") {
      // An emptied or out-of-range field must not silently become 0 / be sent
      const invalid = el.value === "" || !el.checkValidity();
      el.classList.toggle("invalid", invalid);
      this._behaviorErrors[invalid ? "add" : "delete"](el.dataset.bfield);
      if (invalid) {
        this.behaviorDirty = true;
        this._renderStatus();
        return;
      }
      if (el.type === "number") value = Number(value);
    }
    this.behaviorDraft[group][field] = value;
    this.behaviorDirty = true;
    this.message = this.t.unsaved;
    this._renderStatus();
  }

  async _saveBehavior() {
    if (this._behaviorErrors.size) {
      this.message = this.t.invalidValues;
      this._renderStatus();
      return;
    }
    try {
      this.dockInfo = await this._hass.callWS({
        type: "stream_assistant/behavior/set",
        entry_id: this.entryId,
        behavior: this.behaviorDraft,
      });
      this.behaviorDraft = clone(this.dockInfo.behavior);
      this.behaviorDirty = false;
      this.message = this.t.saved;
    } catch (err) {
      this.message = String(err?.message || err);
    }
    this._renderAll();
  }

  _renderLinkBar() {
    const t = this.t;
    const bar = this.shadowRoot.getElementById("linkbar");
    if (!bar || !this.info) return;
    if (this.isTemplate) {
      const used = this.info.linked?.length ? this.info.linked.join(", ") : t.notUsed;
      bar.innerHTML = `<ha-icon icon="mdi:file-document-outline"></ha-icon>
        <span class="link-text">${esc(t.templateInfo.replace("{model}", this.info.model?.name || "?"))} · ${esc(t.usedBy)}: ${esc(used)}</span>
        <span class="spacer"></span>
        <button class="btn small" data-role="rename-template">${t.rename}</button>
        <button class="btn small danger" data-role="delete-template">${t.deleteTemplate}</button>`;
      return;
    }
    if (this.info.template_id) {
      const tpl = this.templates.find((x) => x.template_id === this.info.template_id);
      const dropped = this.info.template_dropped
        ? `<span class="warn-text">${esc(t.droppedKeys.replace("{n}", this.info.template_dropped))}</span>`
        : "";
      bar.innerHTML = `<ha-icon icon="mdi:link-variant"></ha-icon>
        <span class="link-text">${esc(t.linkedTo.replace("{name}", tpl?.title || "?"))} ${dropped}</span>
        <span class="spacer"></span>
        <button class="btn small" data-role="rename-deck">${t.rename}</button>
        <button class="btn small" data-role="open-template">${t.openTemplate}</button>
        <button class="btn small" data-role="detach">${t.detach}</button>`;
      return;
    }
    const options = this.templates
      .map((tpl) => `<option value="${esc(tpl.template_id)}">${esc(tpl.title)} (${esc(tpl.model?.name || "?")})</option>`)
      .join("");
    bar.innerHTML = `<ha-icon icon="mdi:link-variant-off"></ha-icon>
      <span class="link-text">${t.ownLayout}</span>
      <span class="spacer"></span>
      ${options ? `<select data-role="link" aria-label="${esc(t.assignTemplate)}"><option value="">${t.assignTemplate}</option>${options}</select>` : ""}
      <button class="btn small" data-role="rename-deck">${t.rename}</button>
      <button class="btn small" data-role="save-as-template">${t.saveAsTemplate}</button>`;
  }

  _renderStatus() {
    const t = this.t;
    const chip = this.shadowRoot.getElementById("status-chip");
    const text = this.shadowRoot.getElementById("status-text");
    if (!chip || !this.info) return;
    if (this.isTemplate) {
      chip.className = "chip neutral";
      chip.textContent = t.virtual;
    } else {
      const ok = this.info.deck_connected;
      chip.className = `chip ${ok ? "ok" : "bad"}`;
      chip.textContent = ok ? t.connected : t.disconnected;
    }
    text.textContent = this.message || (this.dirty ? t.unsaved : "");
    text.classList.toggle("warn", this.dirty);
  }

  _pageDepth(page) {
    let depth = 0;
    let current = page;
    while (current?.parent && depth < 10) {
      current = this.draft.pages.find((p) => p.id === current.parent);
      depth += 1;
    }
    return depth;
  }

  _renderTabs() {
    const t = this.t;
    const tabs = this.shadowRoot.getElementById("tabs");
    if (!tabs || !this.draft) return;
    const pages = this.draft.pages
      .map((p) => {
        const active = p.id === this.pageId;
        const onDeck = !this.isTemplate && p.id === this.info?.current_page;
        const name = p.id === ROOT_PAGE ? t.root : p.name;
        const icon = p.id === ROOT_PAGE ? "home-outline" : p.parent ? "folder-outline" : "file-outline";
        return `<button class="tab ${active ? "active" : ""}" data-role="page" data-page="${esc(p.id)}" style="--depth:${this._pageDepth(p)}">
          <ha-icon icon="mdi:${icon}"></ha-icon><span>${esc(name)}</span>${onDeck ? `<span class="dot" title="${esc(t.shownOnDeck)}"></span>` : ""}
        </button>`;
      })
      .join("");
    const removable = this.page && this.page.id !== ROOT_PAGE;
    const deleteText = this.page?.parent ? t.deleteFolder : t.deletePage;
    const [convertText, convertHint] = this.page?.parent ? [t.toPage, t.toPageHint] : [t.toFolder, t.toFolderHint];
    tabs.innerHTML = `${pages}
      <button class="tab add" data-role="add-folder">${t.newFolder}</button>
      <button class="tab add" data-role="add-page" title="${esc(t.newPageHint)}">${t.newPage}</button>
      <span class="spacer"></span>
      ${removable ? `<button class="btn small" data-role="rename">${t.rename}</button><button class="btn small" data-role="convert-page" title="${esc(convertHint)}">${convertText}</button><button class="btn small danger" data-role="delete-page">${deleteText}</button>` : ""}
      ${this.isTemplate ? "" : `<button class="btn small" data-role="show">${this.pageId === this.info?.current_page ? t.shownOnDeck : t.showOnDeck}</button>`}`;
  }

  _renderDeck() {
    const deck = this.shadowRoot.getElementById("deck");
    if (!deck) return;
    // Repainting would take the dragged key away; _endDrag paints afterwards
    this._deckPending = Boolean(this._drag);
    if (this._deckPending) return;
    const model = this.info?.model;
    if (!model) {
      deck.innerHTML = `<div class="empty">${esc(this.t.noDeck)}</div>`;
      return;
    }
    deck.style.setProperty("--cols", model.cols);
    const cells = [];
    for (let i = 0; i < model.key_count; i += 1) {
      const img = this.images[i] ? `<img alt="" src="data:image/jpeg;base64,${this.images[i]}">` : "";
      const key = this._key(i);
      const label = `${this.t.key} ${i + 1}${key?.title ? `: ${key.title}` : ""}`;
      cells.push(
        `<button class="key ${this.selected === i ? "selected" : ""} ${!key && !this._isBackKey(i) ? "blank" : ""}" data-role="key" data-key="${i}" ${key && !this._isBackKey(i) ? "data-drag" : ""} aria-label="${esc(label)}">${img}</button>`
      );
    }
    if (model.dials) cells.push(this._dialsHtml(model));
    deck.innerHTML = cells.join("");
  }

  // Touch strip segments above the dials; both select the dial
  _dialsHtml(model) {
    const t = this.t;
    const segments = [];
    const knobs = [];
    for (let i = 0; i < model.dials; i += 1) {
      const sel = `d${i}`;
      const dial = this._key(sel);
      const label = `${t.dial} ${i + 1}${dial?.title ? `: ${dial.title}` : ""}`;
      const state = `${this.selected === sel ? "selected" : ""} ${dial ? "" : "blank"}`;
      const drag = dial ? "data-drag" : "";
      const img = this.dialImages[i] ? `<img alt="" src="data:image/jpeg;base64,${this.dialImages[i]}">` : "";
      if (model.touch_width) {
        segments.push(`<button class="segment ${state}" data-role="key" data-key="${sel}" ${drag} aria-label="${esc(`${t.touchStrip} · ${label}`)}">${img}</button>`);
      }
      knobs.push(`<button class="knob ${state}" data-role="key" data-key="${sel}" ${drag} aria-label="${esc(label)}"><ha-icon icon="mdi:knob"></ha-icon></button>`);
    }
    const ratio = model.touch_width ? `${model.touch_width / model.dials} / ${model.touch_height}` : "1";
    return `${segments.length ? `<div class="strip" style="--dials:${model.dials};--segment:${ratio}">${segments.join("")}</div>` : ""}
      <div class="knobs" style="--dials:${model.dials}">${knobs.join("")}</div>`;
  }

  // Imported or hand-written actions can also target lists, areas or devices, or name the
  // entity in the data: shown as text until an entity is picked
  _callTargetField(slot, action) {
    const target = action.target || {};
    if (typeof target.entity_id === "string") return this._entityField(`${slot}:target`, target.entity_id, "");
    const other = [...Object.values(target), action.data?.entity_id].flat().filter(Boolean).join(", ");
    return this._entityField(`${slot}:target`, null, other || this.t.callTargetHint);
  }

  // An action by its slot: "short", or "short.2" for the third step of the sequence there
  _action(key, slot) {
    const [name, step] = slot.split(".");
    return step === undefined ? key[name] : key[name]?.steps?.[Number(step)];
  }

  _setAction(key, slot, action) {
    const [name, step] = slot.split(".");
    if (step === undefined) key[name] = action;
    else key[name].steps[Number(step)] = action;
  }

  // What a newly chosen kind of action starts with
  _newAction(type, slot, key) {
    if (type === "action") return callPreset(key.entity_id);
    if (type === "delay") return { type, seconds: 1 };
    if (type === "sequence") {
      const before = key[slot]?.type;
      return { type, steps: [before && before !== "none" ? key[slot] : { type: "default" }] };
    }
    return { type };
  }

  _sequenceFields(slot, action) {
    const t = this.t;
    const steps = action.steps.map((step, i) => `<div class="rule">
        <div class="rule-head"><b>${esc(t.stepName.replace("{n}", i + 1))}</b><span class="spacer"></span>
          ${i ? `<button type="button" class="icon-btn" data-role="step-up" data-slot="${slot}" data-step="${i}" aria-label="${esc(t.stepUp)}"><ha-icon icon="mdi:arrow-up"></ha-icon></button>` : ""}
          <button type="button" class="icon-btn" data-role="step-delete" data-slot="${slot}" data-step="${i}" aria-label="${esc(t.stepDelete)}"><ha-icon icon="mdi:delete-outline"></ha-icon></button>
        </div>${this._actionFields(`${slot}.${i}`, step)}</div>`);
    const add = action.steps.length < MAX_STEPS ? `<div><button type="button" class="btn small" data-role="step-add" data-slot="${slot}">${t.stepAdd}</button></div>` : "";
    return `<p class="help">${esc(t.sequenceHint)}</p>${steps.join("")}${add}`;
  }

  _changeSteps(role, slot, index) {
    const { steps } = this._ensureKey(this.selected)[slot];
    if (role === "step-add") steps.push({ type: "default" });
    else if (role === "step-delete") steps.splice(index, 1);
    else steps.splice(index - 1, 0, ...steps.splice(index, 1));
    // The fields are drawn again from the last valid data
    for (const name of Object.keys(this._jsonErrors)) {
      if (name.startsWith(`${slot}.`)) delete this._jsonErrors[name];
    }
    this._changed();
    this._renderForm();
  }

  _actionFields(slot, action) {
    const t = this.t;
    const dial = isDial(this.selected);
    const isStep = slot.includes(".");
    const labels = {
      short: dial ? t.dialPress : t.short,
      long: dial ? t.dialLong : t.long,
      double: dial ? t.dialDouble : t.double,
      left: t.turnLeft,
      right: t.turnRight,
    };
    const name = labels[slot] || t.stepName.replace("{n}", Number(slot.split(".")[1]) + 1);
    const pages = this.draft.pages
      .filter((p) => p.id !== this.pageId)
      .map((p) => `<option value="${esc(p.id)}" ${action.page === p.id ? "selected" : ""}>${esc(p.id === ROOT_PAGE ? t.root : p.name)}</option>`)
      .join("");
    const types = [
      ...(isStep ? [] : [["none", t.aNone]]),
      ["default", t.aDefault],
      ["page", t.aPage],
      ["back", t.aBack],
      ["action", t.aCall],
      ...(isStep ? [["delay", t.aDelay]] : []),
      ...(PRESS_SLOTS.includes(slot) ? [["sequence", t.aSequence]] : []),
    ]
      .map(([value, label]) => `<option value="${value}" ${action.type === value ? "selected" : ""}>${label}</option>`)
      .join("");
    let extra = "";
    if (action.type === "default") {
      const entity = action.entity_id || this._key(this.selected)?.entity_id;
      const runs = entity ? `${t.runs}: ${defaultService(entity, this._hass.states[entity])}` : t.needsEntity;
      extra = `<div class="field"><span class="field-label">${t.targetEntity}</span>${this._entityField(`${slot}:entity_id`, action.entity_id, t.targetEntityHint)}</div>
        <p class="help">${esc(runs)}</p>`;
    } else if (action.type === "page") {
      extra = `<label>${t.page}<select data-slot="${slot}" data-afield="page"><option value=""></option>${pages}</select></label>`;
    } else if (action.type === "action") {
      extra = `<label>${t.actionName}<input list="sa-services" data-slot="${slot}" data-afield="action" value="${esc(action.action || "")}" placeholder="light.turn_on"></label>
        <div class="field"><span class="field-label">${t.callTarget}</span>${this._callTargetField(slot, action)}</div>
        <label>${t.actionData}<textarea rows="3" data-slot="${slot}" data-afield="data" placeholder='{"brightness_pct": 40}'>${esc(JSON.stringify(action.data || {}, null, 0) === "{}" ? "" : JSON.stringify(action.data))}</textarea></label>`;
    }
    if (action.type === "delay") {
      extra = `<label>${t.seconds}<input type="number" min="0.1" max="3600" step="0.1" data-slot="${slot}" data-afield="seconds" value="${esc(action.seconds ?? 1)}"></label>`;
    } else if (action.type === "sequence") {
      extra = this._sequenceFields(slot, action);
    }
    if (slot === "double" && action.type !== "none") extra = `<p class="help">${esc(t.doubleHint)}</p>${extra}`;
    return `<div class="field">${isStep ? "" : `<span class="field-label">${name}</span>`}
      <div class="action-row">
        <select data-slot="${slot}" data-afield="type" aria-label="${esc(name)}">${types}</select>
        ${isStep ? "" : this._testButton(slot)}
      </div></div>${extra}`;
  }

  // gesture: short | double | long, or left | right for dials
  _testButton(gesture) {
    const t = this.t;
    // Turning has two buttons side by side: name the direction
    const [icon, label] = { left: ["mdi:rotate-left", t.turnLeft], right: ["mdi:rotate-right", t.turnRight] }[gesture] || ["mdi:play", t.test];
    return `<button type="button" class="btn small test" data-role="test" data-gesture="${gesture}" title="${esc(t.testHint)}">
      <ha-icon icon="${icon}"></ha-icon>${esc(label)}</button>`;
  }

  async _test(gesture) {
    const t = this.t;
    if (Object.keys(this._jsonErrors).length) {
      this.message = t.invalidJson;
      this._renderStatus();
      return;
    }
    const dial = isDial(this.selected);
    const control = dial ? { dial: dialIndex(this.selected) } : { key: this.selected };
    const rotate = gesture === "left" || gesture === "right" ? { rotate: gesture } : {};
    const names = { short: dial ? t.dialPress : t.short, long: dial ? t.dialLong : t.long, double: dial ? t.dialDouble : t.double, left: t.turnLeft, right: t.turnRight };
    try {
      await this._hass.callWS({
        type: "stream_assistant/press",
        ...this._targetParams,
        ...control,
        ...rotate,
        ...(gesture === "long" || gesture === "double" ? { [gesture]: true } : {}),
        page: this._cleanPage(this.page),
      });
      const name = dial ? `${t.dial} ${dialIndex(this.selected) + 1}` : `${t.key} ${this.selected + 1}`;
      this.message = `${t.tested}: ${name} · ${names[gesture]}`;
      if (!this.isTemplate) {
        // A folder/back action switches the deck page
        await this._refreshLists();
        const current = this.entries.find((e) => e.entry_id === this.entryId);
        if (current) this.info.current_page = current.current_page;
        this._renderTabs();
      }
    } catch (err) {
      this.message = String(err?.message || err);
    }
    this._renderStatus();
  }

  _renderForm() {
    const t = this.t;
    const form = this.shadowRoot.getElementById("form");
    if (!form) return;
    const model = this.info?.model;
    if (this.selected === null || !model) {
      form.innerHTML = `<div class="empty">${esc(t.hint)}</div>`;
      return;
    }
    const index = this.selected;
    const dial = isDial(index);
    const position = dial ? t.dialHint : `${t.row} ${Math.floor(index / model.cols) + 1} · ${t.col} ${(index % model.cols) + 1}`;
    if (!dial && this._isBackKey(index)) {
      form.innerHTML = `<h2>${t.key} ${index + 1}</h2><p class="sub">${position}</p><p>${t.backKey}</p>${this._testButton("short")}`;
      return;
    }
    const key = this._key(index) || (dial ? DEFAULT_DIAL() : DEFAULT_KEY());
    const serviceOptions = Object.entries(this._hass.services || {})
      .flatMap(([domain, services]) => Object.keys(services).map((s) => `<option value="${esc(domain)}.${esc(s)}"></option>`))
      .join("");
    const second = key.second_line || "state";
    form.innerHTML = `
      <datalist id="sa-services">${serviceOptions}</datalist>
      <div class="form-head">
        <h2>${dial ? `${t.dial} ${dialIndex(index) + 1}` : `${t.key} ${index + 1}`}</h2>
        <span class="sub">${esc(position)}</span>
      </div>
      <div class="section">
        <h3>${t.sectionState}</h3>
        <div class="field"><span class="field-label">${t.entity}</span>${this._entityField("key:entity_id", key.entity_id, t.noEntity)}</div>
        <p class="help">${t.entityHint}</p>
      </div>
      <div class="section">
        <h3>${t.sectionLook}</h3>
        <label>${t.titleField}<input data-field="title" maxlength="255" value="${esc(key.title)}" placeholder="${esc(t.titleHint)}"></label>
        <div class="grid2">
          <div class="field"><span class="field-label">${t.iconOn}</span>${this._iconField("key:icon", key.icon)}</div>
          <div class="field"><span class="field-label">${t.iconOff}</span>${this._iconField("key:icon_off", key.icon_off)}</div>
        </div>
        <p class="help">${t.iconAutoHint}</p>
        ${this._pictureFields(key)}
        <label>${t.second}<select data-field="second_line">
          <option value="state" ${second === "state" ? "selected" : ""}>${t.secondState}</option>
          <option value="text" ${second === "text" ? "selected" : ""}>${t.secondText}</option>
          <option value="none" ${second === "none" ? "selected" : ""}>${t.secondNone}</option>
        </select></label>
        ${second === "text" ? `<label>${t.secondTextField}<input data-field="second_text" maxlength="255" value="${esc(key.second_text)}"></label>` : ""}
        <p class="help">${esc(t.templateHint)}</p>
        <div class="grid3">
          <label>${t.onColor}<input type="color" data-field="on_color" value="${esc(key.on_color)}"></label>
          <label>${t.offColor}<input type="color" data-field="off_color" value="${esc(key.off_color)}"></label>
          <label>${t.textColor}<span class="color-auto"><input type="color" data-field="text_color" value="${esc(key.text_color || "#ffffff")}" ${key.text_color ? "" : "disabled"}>
            <label class="check"><input type="checkbox" data-role="auto-text" ${key.text_color ? "" : "checked"}>${t.autoText}</label></span></label>
        </div>
      </div>
      <div class="section">
        <h3>${t.sectionRules}</h3>
        <p class="help">${t.rulesHelp}</p>
        ${this._rulesHtml(key)}
      </div>
      <div class="section">
        <h3>${t.sectionActions}</h3>
        ${dial ? this._rotateFields(key) : ""}
        ${this._actionFields("short", key.short)}
        ${this._actionFields("double", key.double || { type: "none" })}
        ${this._actionFields("long", key.long)}
        <label class="check"><input type="checkbox" data-role="confirm" ${key.confirm ? "checked" : ""}>${t.confirm}</label>
        <p class="help">${esc(t.confirmHint)}</p>
      </div>
      <div class="form-foot">
        <button class="btn danger" data-role="clear-key">${dial ? t.clearDial : t.clearKey}</button>
      </div>`;
    this._hydrateStateIcons(form);
  }

  _pictureFields(key) {
    const t = this.t;
    const domain = key.entity_id?.split(".")[0];
    const possible = [...PICTURE_DOMAINS, "media_player"].includes(domain) || this._hass.states[key.entity_id]?.attributes.entity_picture;
    if (!possible && !key.picture) return "";
    let interval = "";
    if (key.picture && domain === "camera") {
      const current = Number(key.picture_interval) || 10;
      const choices = [...new Set([...PICTURE_INTERVALS, current])].sort((a, b) => a - b);
      const label = (s) => (s >= 60 && s % 60 === 0 ? t.everyMinutes.replace("{n}", s / 60) : t.everySeconds.replace("{n}", s));
      interval = `<label>${t.pictureInterval}<select data-role="picture-interval">
        ${choices.map((s) => `<option value="${s}" ${s === current ? "selected" : ""}>${esc(label(s))}</option>`).join("")}</select></label>`;
    }
    return `<label class="check"><input type="checkbox" data-role="picture" ${key.picture ? "checked" : ""}>${t.picture}</label>
      <p class="help">${esc(t.pictureHint)}</p>${interval}`;
  }

  _rulesHtml(key) {
    const t = this.t;
    const rules = key.rules || [];
    const keep = (i, field, value, fallback) => `<span class="color-auto">
        <input type="color" data-rule="${i}" data-rfield="${field}" value="${esc(value || fallback)}" ${value ? "" : "disabled"} aria-label="${esc(field === "color" ? t.ruleColor : t.ruleTextColor)}">
        <label class="check"><input type="checkbox" data-role="rule-keep" data-rule="${i}" data-rkey="${field}" ${value ? "" : "checked"}>${t.ruleKeep}</label></span>`;
    const items = rules.map((rule, i) => {
      const operators = Object.entries(t.operators)
        .map(([value, label]) => `<option value="${value}" ${rule.operator === value ? "selected" : ""}>${esc(label)}</option>`)
        .join("");
      return `<div class="rule">
        <div class="rule-head"><b>${esc(t.rule.replace("{n}", i + 1))}</b><span class="spacer"></span>
          ${i ? `<button type="button" class="icon-btn" data-role="rule-up" data-rule="${i}" aria-label="${esc(t.ruleUp)}"><ha-icon icon="mdi:arrow-up"></ha-icon></button>` : ""}
          <button type="button" class="icon-btn" data-role="rule-delete" data-rule="${i}" aria-label="${esc(t.ruleDelete)}"><ha-icon icon="mdi:delete-outline"></ha-icon></button>
        </div>
        <div class="field"><span class="field-label">${t.ruleEntity}</span>${this._entityField(`rule${i}:entity_id`, rule.entity_id, t.ruleOwnEntity)}</div>
        <div class="grid3">
          <label>${t.ruleAttribute}<input data-rule="${i}" data-rfield="attribute" maxlength="64" value="${esc(rule.attribute || "")}" placeholder="${esc(t.ruleAttributeHint)}"></label>
          <label>${t.ruleOperator}<select data-rule="${i}" data-rfield="operator">${operators}</select></label>
          <label>${t.ruleValue}<input data-rule="${i}" data-rfield="value" maxlength="64" value="${esc(rule.value ?? "")}"></label>
        </div>
        <div class="grid2">
          <label>${t.ruleColor}${keep(i, "color", rule.color, "#c62828")}</label>
          <label>${t.ruleTextColor}${keep(i, "text_color", rule.text_color, "#ffffff")}</label>
        </div>
        <div class="field"><span class="field-label">${t.ruleIcon}</span>${this._iconField(`rule${i}:icon`, rule.icon, t.ruleKeep)}</div>
        <label class="check"><input type="checkbox" data-rule="${i}" data-rfield="blink" ${rule.blink ? "checked" : ""}>${t.ruleBlink}</label>
      </div>`;
    });
    const add = rules.length < MAX_RULES ? `<button type="button" class="btn small" data-role="rule-add">${t.ruleAdd}</button>` : "";
    return `${items.join("")}<div>${add}</div>`;
  }

  _rule(index) {
    return this._ensureKey(this.selected).rules?.[Number(index)];
  }

  _rotateFields(dial) {
    const t = this.t;
    const rotate = dial.rotate || "none";
    const options = [
      ["none", t.rotateNone],
      ["adjust", t.rotateAdjust],
      ["actions", t.rotateActions],
    ]
      .map(([value, label]) => `<option value="${value}" ${rotate === value ? "selected" : ""}>${label}</option>`)
      .join("");
    let extra = "";
    if (rotate === "adjust") {
      const domain = dial.entity_id?.split(".")[0];
      const unit = ADJUSTABLE[domain];
      let help = t.adjustHelp;
      if (!dial.entity_id) help = t.adjustNeedsEntity;
      else if (unit === undefined) help = t.adjustUnsupported;
      extra = `<p class="help">${esc(help)}</p>
        <label>${t.step}${unit ? ` (${unit})` : ""}<input type="number" min="0" step="any" data-field="step" value="${esc(dial.step ?? "")}" placeholder="${esc(t.stepAuto)}"></label>
        <div class="action-row">${this._testButton("left")}${this._testButton("right")}</div>`;
    } else if (rotate === "actions") {
      extra = this._actionFields("left", dial.left || { type: "none" }) + this._actionFields("right", dial.right || { type: "none" });
    }
    return `<label>${t.rotate}<select data-field="rotate">${options}</select></label>${extra}`;
  }

  // Pickers

  _getTarget(target) {
    const [scope, field] = target.split(":");
    const key = this._key(this.selected) || DEFAULT_KEY();
    const rule = /^rule(\d+)$/.exec(scope);
    if (rule) return key.rules?.[Number(rule[1])]?.[field];
    if (scope === "key") return key[field];
    const action = this._action(key, scope);
    return field === "target" ? action?.target?.entity_id : action?.[field];
  }

  _setTarget(target, value) {
    const [scope, field] = target.split(":");
    const key = this._ensureKey(this.selected);
    const rule = /^rule(\d+)$/.exec(scope);
    if (rule) key.rules[Number(rule[1])][field] = value || null;
    else if (scope === "key") key[field] = value || null;
    else if (field === "target") this._action(key, scope).target = value ? { entity_id: value } : {};
    else this._action(key, scope)[field] = value || null;
    const isPicture = PICTURE_DOMAINS.includes(value?.split(".")[0]);
    if (scope === "key" && field === "entity_id" && isPicture) key.picture = true;
    // A new key with an entity should do the obvious thing right away
    if (scope === "key" && field === "entity_id" && value && !isPicture && key.short.type === "none") {
      key.short = { type: "default" };
    }
    // ... and a dial turns it, when it can be adjusted
    if (scope === "key" && field === "entity_id" && value && isDial(this.selected) && (key.rotate || "none") === "none" && ADJUSTABLE[value.split(".")[0]] !== undefined) {
      key.rotate = "adjust";
    }
    this._changed();
    this._renderForm();
  }

  _entityInfo(entityId) {
    const hass = this._hass;
    const state = hass.states[entityId];
    const reg = hass.entities?.[entityId];
    const device = reg?.device_id ? hass.devices?.[reg.device_id] : undefined;
    const areaId = reg?.area_id || device?.area_id || null;
    return {
      id: entityId,
      state,
      name: state?.attributes.friendly_name || reg?.name || entityId,
      domain: entityId.split(".")[0],
      areaId,
      area: areaId ? hass.areas?.[areaId]?.name || areaId : "",
      deviceId: reg?.device_id || null,
      device: device ? device.name_by_user || device.name || "" : "",
      hidden: Boolean(reg?.hidden || reg?.entity_category),
    };
  }

  _stateText(state) {
    if (!state) return "";
    try {
      if (this._hass.formatEntityState) return this._hass.formatEntityState(state);
    } catch (_err) {
      // fall through
    }
    return state.state;
  }

  _entityField(target, entityId, emptyText) {
    const t = this.t;
    const info = entityId ? this._entityInfo(entityId) : null;
    const body = info
      ? `<ha-state-icon data-entity="${esc(info.id)}"></ha-state-icon>
         <span class="pick-text"><span class="pick-main">${esc(info.name)}</span><span class="pick-sub">${esc([info.area, info.id].filter(Boolean).join(" · "))}</span></span>`
      : `<span class="pick-text"><span class="pick-sub">${esc(emptyText)}</span></span>`;
    return `<div class="pick">
      <button type="button" class="pick-btn" data-role="pick-entity" data-target="${target}" aria-label="${esc(t.pickEntity)}">${body}</button>
      ${info ? `<button type="button" class="icon-btn" data-role="pick-clear" data-target="${target}" aria-label="${esc(t.remove)}"><ha-icon icon="mdi:close"></ha-icon></button>` : ""}
    </div>`;
  }

  _iconField(target, icon, emptyText) {
    const t = this.t;
    return `<div class="pick">
      <button type="button" class="pick-btn" data-role="pick-icon" data-target="${target}" aria-label="${esc(t.pickIcon)}">
        ${icon ? `<ha-icon icon="${esc(icon)}"></ha-icon>` : `<ha-icon class="muted" icon="mdi:auto-fix"></ha-icon>`}
        <span class="pick-text"><span class="${icon ? "pick-main" : "pick-sub"}">${esc(icon ? icon.slice(4) : emptyText || t.autoIcon)}</span></span>
      </button>
      ${icon ? `<button type="button" class="icon-btn" data-role="pick-clear" data-target="${target}" aria-label="${esc(t.remove)}"><ha-icon icon="mdi:close"></ha-icon></button>` : ""}
    </div>`;
  }

  // ha-state-icon needs real properties, not attributes
  _hydrateStateIcons(root) {
    const defined = customElements.get("ha-state-icon");
    for (const el of root.querySelectorAll("ha-state-icon[data-entity]")) {
      const state = this._hass.states[el.dataset.entity];
      if (defined && state) {
        el.hass = this._hass;
        el.stateObj = state;
      } else {
        const fallback = document.createElement("ha-icon");
        fallback.icon = state?.attributes.icon || "mdi:shape-outline";
        el.replaceWith(fallback);
      }
    }
  }

  _openEntityPicker(target) {
    const t = this.t;
    this._picker = { kind: "entity", target, search: "", area: "", device: "", domain: "", all: false };
    const infos = Object.keys(this._hass.states).map((id) => this._entityInfo(id));
    this._pickerEntities = infos;
    const areas = Object.values(this._hass.areas || {}).sort((a, b) => a.name.localeCompare(b.name));
    const domains = [...new Set(infos.map((i) => i.domain))].sort();
    const dlg = this.shadowRoot.getElementById("picker");
    dlg.innerHTML = `
      <div class="dlg-head"><h2>${t.pickEntity}</h2><button type="button" class="icon-btn" data-role="pk-close" aria-label="${esc(t.close)}"><ha-icon icon="mdi:close"></ha-icon></button></div>
      <div class="filters">
        <input type="search" id="pk-search" placeholder="${esc(t.search)}" aria-label="${esc(t.search)}">
        <select id="pk-area" aria-label="${esc(t.allAreas)}"><option value="">${t.allAreas}</option>
          ${areas.map((a) => `<option value="${esc(a.area_id)}">${esc(a.name)}</option>`).join("")}
          <option value="__none">${t.noArea}</option></select>
        <select id="pk-device" aria-label="${esc(t.allDevices)}"></select>
        <select id="pk-domain" aria-label="${esc(t.allTypes)}"><option value="">${t.allTypes}</option>
          ${domains.map((d) => `<option value="${esc(d)}">${esc(DOMAIN_NAMES[this._lang]?.[d] || d)}</option>`).join("")}</select>
        <label class="check"><input type="checkbox" id="pk-all">${t.showHidden}</label>
      </div>
      <div class="pk-list" id="pk-list"></div>
      <div class="dlg-foot"><button type="button" class="btn" data-role="pk-none">${t.noEntity}</button></div>`;
    this._renderDeviceOptions();
    this._renderEntityList();
    dlg.showModal();
    this.shadowRoot.getElementById("pk-search").focus();
  }

  get _lang() {
    return (this._hass?.locale?.language || this._hass?.language || "en").slice(0, 2) === "de" ? "de" : "en";
  }

  _renderDeviceOptions() {
    const t = this.t;
    const p = this._picker;
    const devices = new Map();
    for (const info of this._pickerEntities) {
      if (!info.deviceId || (p.area && (p.area === "__none" ? info.areaId : info.areaId !== p.area))) continue;
      devices.set(info.deviceId, info.device);
    }
    const sorted = [...devices.entries()].sort((a, b) => a[1].localeCompare(b[1]));
    if (p.device && !devices.has(p.device)) p.device = "";
    this.shadowRoot.getElementById("pk-device").innerHTML =
      `<option value="">${t.allDevices}</option>` +
      sorted.map(([id, name]) => `<option value="${esc(id)}" ${id === p.device ? "selected" : ""}>${esc(name || id)}</option>`).join("");
  }

  _renderEntityList() {
    const t = this.t;
    const p = this._picker;
    const words = p.search.toLowerCase().split(/\s+/).filter(Boolean);
    const matches = this._pickerEntities
      .filter((i) => p.all || !i.hidden)
      .filter((i) => !p.area || (p.area === "__none" ? !i.areaId : i.areaId === p.area))
      .filter((i) => !p.device || i.deviceId === p.device)
      .filter((i) => !p.domain || i.domain === p.domain)
      .filter((i) => {
        const hay = `${i.name} ${i.id} ${i.area} ${i.device}`.toLowerCase();
        return words.every((w) => hay.includes(w));
      })
      .sort((a, b) => (a.area || "~").localeCompare(b.area || "~") || a.name.localeCompare(b.name));
    const limit = 250;
    let html = "";
    let lastArea = null;
    for (const i of matches.slice(0, limit)) {
      if (i.area !== lastArea) {
        html += `<div class="pk-group">${esc(i.area || t.noArea)}</div>`;
        lastArea = i.area;
      }
      html += `<button type="button" class="pk-row" data-role="pk-pick" data-entity="${esc(i.id)}">
        <ha-state-icon data-entity="${esc(i.id)}"></ha-state-icon>
        <span class="pick-text"><span class="pick-main">${esc(i.name)}</span><span class="pick-sub">${esc([i.device, i.id].filter(Boolean).join(" · "))}</span></span>
        <span class="pk-state">${esc(this._stateText(i.state))}</span>
      </button>`;
    }
    if (!matches.length) html = `<p class="empty">${t.noResults}</p>`;
    else if (matches.length > limit) html += `<p class="help">${t.moreResults}</p>`;
    const list = this.shadowRoot.getElementById("pk-list");
    list.innerHTML = html;
    this._hydrateStateIcons(list);
  }

  _iconSuggestions() {
    const key = this._key(this.selected);
    const domain = key?.entity_id?.split(".")[0];
    return [...(ICON_SUGGESTIONS[domain] || []), ...ICON_SUGGESTIONS._common];
  }

  _openIconPicker(target) {
    const t = this.t;
    this._picker = { kind: "icon", target, search: "" };
    const dlg = this.shadowRoot.getElementById("picker");
    dlg.innerHTML = `
      <div class="dlg-head"><h2>${t.pickIcon}</h2><button type="button" class="icon-btn" data-role="pk-close" aria-label="${esc(t.close)}"><ha-icon icon="mdi:close"></ha-icon></button></div>
      <div class="filters"><input type="search" id="ic-search" placeholder="${esc(t.iconSearch)}" aria-label="${esc(t.iconSearch)}"></div>
      <div class="ic-grid" id="ic-grid"></div>
      <div class="dlg-foot"><button type="button" class="btn" data-role="ic-auto">${t.autoIcon}</button></div>`;
    this._renderIconGrid();
    dlg.showModal();
    this.shadowRoot.getElementById("ic-search").focus();
  }

  _renderIconGrid() {
    const t = this.t;
    const words = this._picker.search.toLowerCase().split(/[\s,]+/).filter(Boolean);
    let names;
    let heading = "";
    if (!words.length) {
      names = [...new Set(this._iconSuggestions())].filter((n) => this.icons.includes(n));
      heading = `<div class="pk-group ic-head">${t.suggestions}</div>`;
    } else {
      names = this.icons
        .filter((n) => words.every((w) => n.includes(w)))
        .sort((a, b) => Number(!a.startsWith(words[0])) - Number(!b.startsWith(words[0])) || a.length - b.length);
    }
    const limit = 180;
    const current = this._getTarget(this._picker.target);
    const grid = this.shadowRoot.getElementById("ic-grid");
    grid.innerHTML =
      heading +
      (names.length
        ? names
            .slice(0, limit)
            .map(
              (n) => `<button type="button" class="ic-cell ${current === `mdi:${n}` ? "selected" : ""}" data-role="ic-pick" data-icon="mdi:${esc(n)}" title="${esc(n)}">
                <ha-icon icon="mdi:${esc(n)}"></ha-icon><span>${esc(n)}</span></button>`
            )
            .join("")
        : `<p class="empty">${t.noResults}</p>`) +
      (names.length > limit ? `<p class="help ic-head">${t.moreResults}</p>` : "");
  }

  _closePicker() {
    this.shadowRoot.getElementById("picker")?.close();
    this._picker = null;
  }

  // Events

  _onClick(ev) {
    const target = ev.target.closest("[data-role]");
    if (!target) {
      // Click on the dialog backdrop closes it
      if (ev.target.id === "picker") this._closePicker();
      return;
    }
    const role = target.dataset.role;
    if (role === "test") {
      this._test(target.dataset.gesture);
    } else if (role === "view") {
      // Leaving the info view drops unsaved behaviour; leaving the keys keeps the key draft
      const leavingInfo = this.view === "info";
      if (this.view !== target.dataset.view && (!leavingInfo || !this.behaviorDirty || confirm(this.t.leaveUnsaved))) {
        this._showView(target.dataset.view);
      }
    } else if (role === "save-behavior") {
      this._saveBehavior();
    } else if (role === "new-template") {
      this._openTemplateDialog();
    } else if (role === "tpl-create") {
      this._createTemplate();
    } else if (role === "import-elgato") {
      this._openImportDialog();
    } else if (role === "layout-files") {
      this._openFilesDialog();
    } else if (role === "exp-current" || role === "exp-all") {
      this._exportLayout(role === "exp-all");
    } else if (role === "lay-upload") {
      this._uploadLayout();
    } else if (role === "imp-upload") {
      this._uploadImport();
    } else if (role === "imp-create") {
      this._createImport();
    } else if (role === "imp-copy") {
      this._copyImportReport();
    } else if (role === "imp-open") {
      this._openImported();
    } else if (role === "save-as-template") {
      this._saveAsTemplate();
    } else if (role === "open-template") {
      if (this._confirmLeave()) this._loadTarget("template", this.info.template_id);
    } else if (role === "detach") {
      this._detach();
    } else if (role === "rename-template") {
      this._renameTemplate();
    } else if (role === "rename-deck") {
      this._renameDeck();
    } else if (role === "delete-template") {
      this._deleteTemplate();
    } else if (role === "pick-entity") {
      this._openEntityPicker(target.dataset.target);
    } else if (role === "pick-icon") {
      this._openIconPicker(target.dataset.target);
    } else if (role === "pick-clear") {
      this._setTarget(target.dataset.target, null);
    } else if (role === "rule-add" || role === "rule-delete" || role === "rule-up") {
      const key = this._ensureKey(this.selected);
      const rules = (key.rules = key.rules || []);
      const i = Number(target.dataset.rule);
      if (role === "rule-add") rules.push(DEFAULT_RULE());
      else if (role === "rule-delete") rules.splice(i, 1);
      else [rules[i - 1], rules[i]] = [rules[i], rules[i - 1]];
      this._changed();
      this._renderForm();
    } else if (role === "step-add" || role === "step-delete" || role === "step-up") {
      this._changeSteps(role, target.dataset.slot, Number(target.dataset.step));
    } else if (role === "pk-close") {
      this._closePicker();
    } else if (role === "pk-pick" || role === "pk-none") {
      const { target: field } = this._picker;
      this._closePicker();
      this._setTarget(field, role === "pk-pick" ? target.dataset.entity : null);
    } else if (role === "ic-pick" || role === "ic-auto") {
      const { target: field } = this._picker;
      this._closePicker();
      this._setTarget(field, role === "ic-pick" ? target.dataset.icon : null);
    } else if (role === "key") {
      const sel = target.dataset.key;
      this.selected = sel.startsWith("d") ? sel : Number(sel);
      this._renderDeck();
      this._renderForm();
    } else if (role === "page") {
      this.pageId = target.dataset.page;
      this.selected = null;
      this.images = [];
      this.dialImages = [];
      this._renderTabs();
      this._renderDeck();
      this._renderForm();
      this._schedulePreview(0);
    } else if (role === "add-folder") {
      this._addPage(this.pageId);
    } else if (role === "add-page") {
      this._addPage(null);
    } else if (role === "rename") {
      this._renamePage();
    } else if (role === "convert-page") {
      this._convertPage();
    } else if (role === "delete-page") {
      this._deletePage();
    } else if (role === "show") {
      this._showOnDeck();
    } else if (role === "save") {
      this._save();
    } else if (role === "discard") {
      this._discard();
    } else if (role === "clear-key") {
      this._removeSelected();
      this._changed();
      this._renderDeck();
      this._renderForm();
    }
  }

  _onInput(ev) {
    const el = ev.target;
    if (el.dataset.bfield && el.type !== "checkbox" && el.tagName !== "SELECT") {
      this._onBehaviorInput(el);
      return;
    }
    if (el.id === "pk-search" && this._picker) {
      this._picker.search = el.value;
      this._renderEntityList();
      return;
    }
    if (el.id === "ic-search" && this._picker) {
      this._picker.search = el.value;
      this._renderIconGrid();
      return;
    }
    if (el.dataset.rfield && el.type !== "checkbox" && el.tagName !== "SELECT" && this.selected !== null) {
      this._rule(el.dataset.rule)[el.dataset.rfield] = el.value;
      this._changed();
      return;
    }
    if (el.dataset.field && this.selected !== null) {
      const key = this._ensureKey(this.selected);
      key[el.dataset.field] = el.value;
      if (el.dataset.field === "icon") {
        const preview = this.shadowRoot.getElementById("icon-preview");
        if (preview) preview.icon = el.value || "mdi:help-box-outline";
      }
      this._changed();
    } else if (el.dataset.slot && el.dataset.afield !== "type" && el.dataset.afield !== "page") {
      const key = this._ensureKey(this.selected);
      const action = this._action(key, el.dataset.slot);
      if (el.dataset.afield === "data") {
        const errorKey = `${el.dataset.slot}`;
        try {
          action.data = el.value.trim() ? JSON.parse(el.value) : {};
          delete this._jsonErrors[errorKey];
          el.classList.remove("invalid");
        } catch (_err) {
          this._jsonErrors[errorKey] = true;
          el.classList.add("invalid");
        }
      } else {
        action[el.dataset.afield] = el.value;
      }
      this._changed();
    }
  }

  _onChange(ev) {
    const el = ev.target;
    if (el.dataset.bfield && (el.type === "checkbox" || el.tagName === "SELECT")) {
      this._onBehaviorInput(el);
      // The redraw fills every field from the (valid) draft again
      this._behaviorErrors.clear();
      this._renderAll();
      return;
    }
    if (this._picker?.kind === "entity" && ["pk-area", "pk-device", "pk-domain", "pk-all"].includes(el.id)) {
      const p = this._picker;
      if (el.id === "pk-area") {
        p.area = el.value;
        this._renderDeviceOptions();
      } else if (el.id === "pk-device") p.device = el.value;
      else if (el.id === "pk-domain") p.domain = el.value;
      else p.all = el.checked;
      this._renderEntityList();
      return;
    }
    if (el.id === "tpl-model") {
      this.shadowRoot.getElementById("tpl-grid").hidden = el.value !== "grid";
      return;
    }
    if (el.dataset.role === "entry") {
      const [kind, ...rest] = el.value.split(":");
      if (this._confirmLeave()) this._loadTarget(kind, rest.join(":"));
      else this._renderAll();
    } else if (el.dataset.role === "link") {
      this._link(el.value);
    } else if (el.dataset.rfield && (el.type === "checkbox" || el.tagName === "SELECT")) {
      this._rule(el.dataset.rule)[el.dataset.rfield] = el.type === "checkbox" ? el.checked : el.value;
      this._changed();
    } else if (el.dataset.role === "rule-keep") {
      const rule = this._rule(el.dataset.rule);
      rule[el.dataset.rkey] = el.checked ? null : el.dataset.rkey === "color" ? "#c62828" : "#ffffff";
      this._changed();
      this._renderForm();
    } else if (el.dataset.role === "picture") {
      this._ensureKey(this.selected).picture = el.checked;
      this._changed();
      this._renderForm();
    } else if (el.dataset.role === "picture-interval") {
      this._ensureKey(this.selected).picture_interval = Number(el.value);
      this._changed();
    } else if (el.dataset.role === "confirm") {
      this._ensureKey(this.selected).confirm = el.checked;
      this._changed();
    } else if (el.dataset.role === "auto-text") {
      const key = this._ensureKey(this.selected);
      key.text_color = el.checked ? null : "#ffffff";
      this._changed();
      this._renderForm();
    } else if (el.dataset.field === "second_line" || el.dataset.field === "rotate") {
      this._renderForm();
    } else if (el.dataset.slot && (el.dataset.afield === "type" || el.dataset.afield === "page")) {
      const key = this._ensureKey(this.selected);
      if (el.dataset.afield === "type") {
        this._setAction(key, el.dataset.slot, this._newAction(el.value, el.dataset.slot, key));
        for (const name of Object.keys(this._jsonErrors)) {
          if (name === el.dataset.slot || name.startsWith(`${el.dataset.slot}.`)) delete this._jsonErrors[name];
        }
      } else {
        this._action(key, el.dataset.slot).page = el.value;
      }
      this._changed();
      this._renderForm();
    }
  }
}

const STYLE = `
  :host { display: block; min-height: 100vh; background: var(--primary-background-color); color: var(--primary-text-color); font-family: var(--paper-font-body1_-_font-family, Roboto, sans-serif); }
  .toolbar { display: flex; align-items: center; height: var(--header-height, 56px); padding: 0 12px; background: var(--app-header-background-color, var(--primary-color)); color: var(--app-header-text-color, #fff); border-bottom: var(--app-header-border-bottom, none); box-sizing: border-box; }
  .main-title { margin-left: 12px; font-size: 20px; }
  .content { padding: 16px; max-width: 1400px; margin: 0 auto; box-sizing: border-box; }
  .card { background: var(--card-background-color, #fff); border-radius: var(--ha-card-border-radius, 12px); border: 1px solid var(--divider-color, #e0e0e0); box-sizing: border-box; }
  .empty { padding: 24px; color: var(--secondary-text-color); }
  .topbar { display: flex; flex-wrap: wrap; align-items: center; gap: 12px; margin-bottom: 16px; }
  .spacer { flex: 1 1 auto; }
  .inline { display: inline-flex; align-items: center; gap: 8px; font-size: 14px; color: var(--secondary-text-color); }
  select, input, textarea { font: inherit; font-size: 14px; color: var(--primary-text-color); background: var(--card-background-color, #fff); border: 1px solid var(--divider-color, #ccc); border-radius: 8px; padding: 8px 10px; min-height: 40px; box-sizing: border-box; width: 100%; }
  .inline select { width: auto; }
  textarea { min-height: 64px; resize: vertical; font-family: monospace; }
  input[type=color] { padding: 2px; height: 40px; cursor: pointer; }
  input:disabled { opacity: 0.4; }
  .invalid { border-color: var(--error-color, #db4437); }
  .chip { padding: 4px 12px; border-radius: 999px; font-size: 13px; font-weight: 500; }
  .chip.ok { background: rgba(67, 160, 71, 0.15); color: var(--success-color, #2e7d32); }
  .chip.bad { background: rgba(219, 68, 55, 0.15); color: var(--error-color, #c62828); }
  .status-text { font-size: 13px; color: var(--secondary-text-color); }
  .status-text.warn { color: var(--warning-color, #e65100); }
  .btn { height: 40px; padding: 0 16px; border-radius: 8px; border: 1px solid var(--divider-color, #ccc); background: transparent; color: var(--primary-text-color); font: inherit; font-size: 14px; font-weight: 500; cursor: pointer; }
  .btn.primary { background: var(--primary-color); color: var(--text-primary-color, #fff); border-color: var(--primary-color); }
  .btn.danger { color: var(--error-color, #c62828); }
  .btn.small { height: 36px; padding: 0 12px; font-size: 13px; }
  .layout { display: flex; flex-wrap: wrap; gap: 16px; align-items: flex-start; }
  .left { flex: 999 1 560px; min-width: 0; display: flex; flex-direction: column; gap: 12px; }
  .right { flex: 1 1 360px; min-width: 0; padding: 16px 20px; }
  .tabs { display: flex; flex-wrap: wrap; align-items: center; gap: 8px; }
  .tab { display: inline-flex; align-items: center; gap: 6px; height: 40px; padding: 0 14px; margin-left: calc(var(--depth, 0) * 4px); border-radius: 8px; border: 1px solid var(--divider-color, #ccc); background: var(--card-background-color, #fff); color: var(--primary-text-color); font: inherit; font-size: 14px; cursor: pointer; }
  .tab ha-icon { --mdc-icon-size: 18px; }
  .tab.active { background: var(--primary-color); border-color: var(--primary-color); color: var(--text-primary-color, #fff); }
  .tab.add { border-style: dashed; color: var(--secondary-text-color); }
  .dot { width: 8px; height: 8px; border-radius: 50%; background: var(--success-color, #43a047); }
  .deck-card { padding: 24px; display: flex; flex-direction: column; align-items: center; gap: 12px; }
  .deck { display: grid; grid-template-columns: repeat(var(--cols, 5), minmax(0, 96px)); gap: 12px; padding: 20px; background: #17181a; border-radius: 22px; max-width: 100%; box-sizing: border-box; }
  .key { width: 100%; aspect-ratio: 1; padding: 0; border: 2px solid transparent; border-radius: 12px; background: #000; overflow: hidden; cursor: pointer; outline-offset: 3px; }
  .key img { width: 100%; height: 100%; display: block; }
  .key.blank { border: 2px dashed #4a4d52; }
  .key.selected { outline: 3px solid var(--primary-color); }
  .key:focus-visible { outline: 3px solid var(--accent-color, #ff9800); }
  .strip, .knobs { grid-column: 1 / -1; display: grid; grid-template-columns: repeat(var(--dials), minmax(0, 1fr)); }
  .strip { gap: 2px; border-radius: 10px; overflow: hidden; background: #000; }
  .segment { position: relative; aspect-ratio: var(--segment); padding: 0; border: 2px solid transparent; background: #000; overflow: hidden; cursor: pointer; }
  .segment img { width: 100%; height: 100%; display: block; }
  .segment.blank { border: 2px dashed #4a4d52; }
  .knobs { gap: 12px; justify-items: center; }
  .knob { width: 48px; height: 48px; border-radius: 50%; border: 2px solid transparent; background: radial-gradient(circle at 40% 35%, #555, #222); color: #bbb; cursor: pointer; }
  .knob.blank { border: 2px dashed #4a4d52; }
  .segment.selected::after { content: ""; position: absolute; inset: 0; box-shadow: inset 0 0 0 3px var(--primary-color); }
  .knob.selected { outline: 3px solid var(--primary-color); }
  [data-drag] { cursor: grab; -webkit-touch-callout: none; user-select: none; -webkit-user-select: none; }
  [data-drag] img { pointer-events: none; -webkit-user-drag: none; }
  .lifted { opacity: 0.35; }
  .drag-ghost { position: fixed; left: 0; top: 0; z-index: 10; pointer-events: none; border-radius: 12px; overflow: hidden; background: #000; opacity: 0.9; box-shadow: 0 6px 20px rgba(0, 0, 0, 0.45); display: flex; align-items: center; justify-content: center; color: #bbb; }
  .drag-ghost img { width: 100%; height: 100%; display: block; }
  .key.drop, .knob.drop, .segment.drop, .tab.drop { outline: 3px dashed var(--accent-color, #ff9800); outline-offset: 3px; }
  .hint { margin: 0; font-size: 13px; color: var(--secondary-text-color); text-align: center; }
  .form-head { display: flex; align-items: baseline; gap: 12px; }
  .form-head h2 { white-space: nowrap; }
  h2 { margin: 0; font-size: 18px; font-weight: 500; }
  .sub { font-size: 13px; color: var(--secondary-text-color); }
  .section { display: flex; flex-direction: column; gap: 10px; margin-top: 18px; }
  .rule { display: flex; flex-direction: column; gap: 10px; padding: 12px; border: 1px solid var(--divider-color, #ccc); border-radius: 10px; }
  .rule-head { display: flex; align-items: center; gap: 4px; }
  h3 { margin: 0; font-size: 12px; font-weight: 700; letter-spacing: 0.06em; text-transform: uppercase; color: var(--secondary-text-color); }
  label { display: flex; flex-direction: column; gap: 4px; font-size: 13px; color: var(--secondary-text-color); }
  label.check { flex-direction: row; align-items: center; gap: 6px; }
  label.check input { width: auto; min-height: 0; }
  .help { margin: -4px 0 0; font-size: 12px; color: var(--secondary-text-color); }
  .grid2 { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 10px; }
  .grid3 { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 10px; }
  .icon-input { display: flex; align-items: center; gap: 8px; }
  .color-auto { display: flex; flex-wrap: wrap; align-items: center; gap: 4px 8px; }
  .color-auto input[type=color] { flex: 0 0 48px; width: 48px; }
  .form-foot { display: flex; justify-content: flex-end; margin-top: 20px; }
  .header-views { display: flex; align-self: stretch; margin-left: auto; gap: 4px; }
  .header-tab { display: inline-flex; align-items: center; gap: 6px; padding: 0 14px; border: none; border-bottom: 2px solid transparent; background: transparent; color: inherit; opacity: 0.75; font: inherit; font-size: 14px; font-weight: 500; cursor: pointer; }
  .header-tab ha-icon { --mdc-icon-size: 20px; }
  .header-tab:hover { opacity: 1; }
  .header-tab.active { opacity: 1; border-bottom-color: currentColor; }
  @media (max-width: 600px) { .header-tab span { display: none; } }
  .info-card { flex: 1 1 420px; min-width: 0; padding: 16px 20px; }
  .facts { display: grid; grid-template-columns: minmax(140px, max-content) minmax(0, 1fr); gap: 6px 16px; margin: 12px 0 0; font-size: 14px; }
  .facts dt { color: var(--secondary-text-color); }
  .facts dd { margin: 0; overflow-wrap: anywhere; }
  .facts .fact-group { grid-column: 1 / -1; margin-top: 10px; font-size: 12px; font-weight: 700; letter-spacing: 0.06em; text-transform: uppercase; color: var(--primary-text-color); }
  .toggle { font-size: 15px; color: var(--primary-text-color); font-weight: 500; }
  .disabled { opacity: 0.5; }
  .linkbar { display: flex; flex-wrap: wrap; align-items: center; gap: 10px; padding: 10px 16px; margin-bottom: 16px; font-size: 14px; }
  .linkbar ha-icon { color: var(--secondary-text-color); }
  .linkbar select { width: auto; }
  .link-text { min-width: 0; }
  .warn-text { color: var(--warning-color, #e65100); margin-left: 6px; }
  .chip.neutral { background: var(--secondary-background-color, rgba(0,0,0,0.06)); color: var(--secondary-text-color); }
  .dlg-body { display: flex; flex-direction: column; gap: 12px; padding: 8px 24px 16px; }
  .grid-size { display: grid; grid-template-columns: 1fr 1fr; gap: 12px; }
  .grid-size[hidden] { display: none; }
  .action-row { display: flex; gap: 8px; align-items: center; }
  .action-row select { flex: 1 1 auto; min-width: 0; }
  .btn.test { flex: 0 0 auto; display: inline-flex; align-items: center; gap: 4px; height: 40px; }
  .btn.test ha-icon { --mdc-icon-size: 18px; }
  .field { display: flex; flex-direction: column; gap: 4px; min-width: 0; }
  .field-label { font-size: 13px; color: var(--secondary-text-color); }
  .pick { display: flex; align-items: center; gap: 4px; min-width: 0; }
  .pick-btn { flex: 1 1 auto; min-width: 0; display: flex; align-items: center; gap: 10px; min-height: 44px; padding: 6px 10px; border: 1px solid var(--divider-color, #ccc); border-radius: 8px; background: var(--card-background-color, #fff); color: var(--primary-text-color); font: inherit; text-align: left; cursor: pointer; }
  .pick-btn:hover { border-color: var(--primary-color); }
  .pick-text { display: flex; flex-direction: column; min-width: 0; }
  .pick-main { font-size: 14px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  .pick-sub { font-size: 12px; color: var(--secondary-text-color); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  .muted { color: var(--secondary-text-color); }
  .icon-btn { width: 40px; height: 40px; flex: 0 0 auto; display: inline-flex; align-items: center; justify-content: center; border: none; border-radius: 50%; background: transparent; color: var(--secondary-text-color); cursor: pointer; }
  .icon-btn:hover { background: var(--secondary-background-color, rgba(0,0,0,0.06)); }
  .dlg { width: min(720px, calc(100vw - 32px)); max-height: calc(100vh - 64px); padding: 0; border: none; border-radius: var(--ha-dialog-border-radius, 16px); background: var(--card-background-color, #fff); color: var(--primary-text-color); box-shadow: 0 8px 32px rgba(0,0,0,0.3); }
  .dlg[open] { display: flex; flex-direction: column; }
  .dlg::backdrop { background: rgba(0, 0, 0, 0.45); }
  .dlg-head { display: flex; align-items: center; justify-content: space-between; padding: 16px 16px 8px 24px; }
  .filters { display: flex; flex-wrap: wrap; gap: 8px; padding: 8px 24px 12px; border-bottom: 1px solid var(--divider-color, #e0e0e0); }
  .filters input[type=search] { flex: 1 1 100%; }
  .filters select { flex: 1 1 160px; width: auto; }
  .pk-list, .ic-grid { overflow-y: auto; padding: 8px 16px 16px; min-height: 200px; }
  .pk-group { padding: 12px 8px 4px; font-size: 12px; font-weight: 700; letter-spacing: 0.06em; text-transform: uppercase; color: var(--secondary-text-color); }
  .pk-row { width: 100%; display: flex; align-items: center; gap: 12px; min-height: 48px; padding: 4px 8px; border: none; border-radius: 8px; background: transparent; color: var(--primary-text-color); font: inherit; text-align: left; cursor: pointer; }
  .pk-row:hover, .pk-row:focus-visible { background: var(--secondary-background-color, rgba(0,0,0,0.06)); }
  .pk-row .pick-text { flex: 1 1 auto; }
  .pk-state { flex: 0 0 auto; font-size: 13px; color: var(--secondary-text-color); max-width: 35%; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  .ic-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(92px, 1fr)); gap: 6px; align-content: start; }
  .ic-head { grid-column: 1 / -1; }
  .ic-cell { display: flex; flex-direction: column; align-items: center; gap: 4px; padding: 10px 4px; border: 1px solid transparent; border-radius: 8px; background: transparent; color: var(--primary-text-color); font: inherit; cursor: pointer; }
  .ic-cell:hover, .ic-cell:focus-visible { background: var(--secondary-background-color, rgba(0,0,0,0.06)); }
  .ic-cell.selected { border-color: var(--primary-color); }
  .ic-cell ha-icon { --mdc-icon-size: 28px; }
  .ic-cell span { font-size: 11px; color: var(--secondary-text-color); max-width: 100%; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  .dlg-foot { display: flex; justify-content: flex-end; gap: 8px; padding: 12px 24px 16px; border-top: 1px solid var(--divider-color, #e0e0e0); }
  .dlg-body { overflow-y: auto; }
  .imp-profile { display: flex; flex-direction: column; gap: 8px; margin: 0; padding: 12px; border: 1px solid var(--divider-color, #e0e0e0); border-radius: 8px; }
  .imp-result h3 { margin: 12px 0 4px; font-size: 14px; }
  .row-buttons { display: flex; flex-wrap: wrap; gap: 8px; }
  .imp-report { width: 100%; border-collapse: collapse; font-size: 12px; }
  .imp-report td { padding: 4px 6px; border-top: 1px solid var(--divider-color, #e0e0e0); vertical-align: top; overflow-wrap: anywhere; }
  .imp-report td:last-child { color: var(--secondary-text-color); }
  .imp-report td:nth-child(-n+2) { white-space: nowrap; overflow-wrap: normal; }
  @media (max-width: 600px) { .grid2, .grid3 { grid-template-columns: minmax(0, 1fr); } .content { padding: 8px; } }
`;

// An open tab keeps the old version until it is reloaded; defining twice would throw
if (!customElements.get("stream-assistant-panel")) {
  customElements.define("stream-assistant-panel", StreamAssistantPanel);
}
