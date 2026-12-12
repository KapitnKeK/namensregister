# Konzept — Oberfläche „Namensregister"

Ergänzt `DESIGN.md` (verbindlich) um die konkreten Entscheidungen der Umsetzung.

## Leitbild
Ein **Register**, in dem jeder Name eine Zeile hat. Papier, Tinte, 1-px-Linien, Stempel. Es soll aussehen wie ein sorgfältig geführtes Amtsbuch, nicht wie ein Dashboard. Die Oberfläche ist ein Werkzeug zum **Nachsehen und gezielten Ändern**, keine Kennzahlen-Show.

## Wo ich bewusst vom Üblichen abweiche
| Üblich | Hier |
|---|---|
| Kacheln mit Schatten und großer Zahl | Linienzeilen, Zahlen nur als Wörter in Zilla („5 Tage") |
| Runde Pillen als Status | eckige **Stempel**, Versalien Condensed, im Detail leicht schräg |
| Lucide/Heroicons, überall farbig | **eigener Satz**, einfarbig (Tinte), Farbe nur als Zustand und nur mit Text daneben |
| Blau-Violett-Verlauf, Glas | Papier-Ton, kein Verlauf, kein Weichzeichner |
| Modal-Overlays mit Dimmen | **Bogen**: der Änderungsbogen ersetzt die Ansicht wie ein neues Blatt (Handy) oder steht als Spalte rechts (Desktop) |
| Spinner | **Ladelinie**: dünne Linie oben, die sich füllt |
| Toasts mit Emoji | ein **Zettel** (Hinweis mit Linie links), bleibt stehen bis gelesen |
| Fett für alles | Gewicht nur Zilla 500/600, Mono 400/600; Hierarchie über Größe, Versalien und Linien |

## Raster und Typo
- Basis 4 px; Seitenrand 16 px (Handy), 24 px (Desktop). Inhaltsbreite Handy voll, Desktop Seitenstreifen 188 px + Inhalt max. 1040 px.
- Zeilenhöhe in Listen 64 px (Handy), Zielflächen ≥ 44 px.
- **Zilla Slab** 400/500/600: Überschrift Seite 30/34, Bogen-Titel 26, Zählwörter 22. **IBM Plex Mono** 400/600: Namen 16, Ziel 12.5, Tabellen 13. **Plex Condensed** 600/700, Versalien, Sperrung 0,12 em: Beschriftungen 11–12.
- Zahlen immer tabellarisch (`font-variant-numeric: tabular-nums`).

## Farbe (nur diese)
Hell: Papier `#F3EFE6`, Tinte `#1C1B18`, Mute `#7A7568`, Linie `#CFC8B8`; Rot `#A23B2A`, Grün `#2F6B4F`, Blau `#2D4A74`, Ocker `#9A6A12`. Dunkel: `#1F1E1A`, `#ECE6D6`, `#9A9482`, `#3B3830`; `#E0806C`, `#7CC29C`, `#8DA9D6`, `#D9A441`.
Bedeutung: **Blau = intern**, **Grün = in Ordnung/vorhanden**, **Ocker = Achtung/nur lesen/läuft bald ab**, **Rot = Abweichung/Fehler/löschen/schreiben an**. „Öffentlich" ist Tinte mit Rahmen doppelt (Doppellinie), damit es nicht noch eine fünfte Farbe braucht.

## Zustände
- **Laden:** Ladelinie oben, Liste bleibt stehen.
- **Leer:** Zettel „Keine Namen gefunden. Filter zurücksetzen." mit Knopf.
- **Fehler:** Zettel mit rotem Rand, Text „Der Server antwortet nicht." + Knopf „Noch einmal".
- **Adapter nicht erreichbar:** im Kopf der Punkt wird ein Kreuz, in der Zeile ersetzt ein gestricheltes Siegel das Zeichen; Detail zeigt „Cloudflare nicht erreichbar, Angaben vom {Zeit}".
- **401:** Zettel „Du bist nicht angemeldet." + Knopf „Anmelden“(Link `/anmelden`).
- **Modus lesen:** Ocker-Streifen „NUR LESEN" oben, Bearbeiten-Knöpfe grau mit Hinweis „Schreiben ist aus."

## Bildschirme (Skizzen)

### Register (Handy)
```
╔════════════════════════════════════╗
║ NUR LESEN   ● CF ● DNS ● NPM ● SSO ║  Streifen
╠════════════════════════════════════╣
║ Namensregister                     ║  Zilla 30
║ 28 Namen · 4 abweichend · 2 laufen ║
║ in 5 Tagen ab                      ║
║ ┌────────────────────────┐ ⌕       ║  Suche (Linie)
║ ART ▾  STATUS ▾  SYSTEM ▾          ║
╟────────────────────────────────────╢
║ wiki.example.com          [UNVOLLST.]║
║ 198.51.100.250:8080               ║
║ ☁ ✓  ⛁ ✗  ⇄ ✓  🔒 5T               ║  vier Siegel (eigene Icons)
╟────────────────────────────────────╢
```
Siegel je Zeile: **CF** (Wolke) · **DNS** (Rack) · **NPM** (Weiche) · **TLS** (Siegel). Zustand: gefüllte Raute-Linie = vorhanden, offene = fehlt, Ausrufe-Dreieck = abweicht.

### Register (Desktop ≥ 960)
```
┌ Reiter ─────┬─────────────────────────────────────────┬─ Detailbogen ───────┐
│ Register    │ Zählzeile                               │ wiki.example.com      │
│ Zertifikate │ Suche  Filter                           │ [BEIDES][UNVOLLST.] │
│ Zugänge     ├─────────────────────────────────────────┤ ÖFFENTLICH · CF     │
│ Protokoll   │ Linienzeilen … Tabelle mit Spalten      │ INTERN · TECHNITIUM │
│ Einstellung │ Name | Art | CF | DNS | NPM | TLS | Stat│ WEITERLEITUNG · NPM │
└─────────────┴─────────────────────────────────────────┴─────────────────────┘
```

### Detailbogen
Name (Zilla 26) mit Stempeln (Art, Status). Darunter Abschnitte mit Kopfzeile in Versalien und Linie, je Abschnitt rechts „BEARBEITEN": ÖFFENTLICH (CLOUDFLARE) · INTERN (TECHNITIUM .80/.81) · WEITERLEITUNG (NPMPLUS) · ZERTIFIKAT (Ablaufband) · ANMELDUNG (SSO) · ERREICHBARKEIT („JETZT PRÜFEN", Schrittliste) · VERLAUF.

### Änderungsbogen
```
 ÄNDERUNGSBOGEN              Nr. v-0042
 Nach Bestätigung wird geschrieben.
 ─────────────────────────────────────
 1  TECHNITIUM · ANLEGEN        [NIEDRIG]
    VORHER   —
    NACHHER  wiki.example.com  A  198.51.100.215
 2  NPM · ÄNDERN                 [MITTEL]
    VORHER   zugriff: offen
    NACHHER  zugriff: nur-lan
 ─────────────────────────────────────
 GESCHÜTZT: Tippe den Namen zur Bestätigung
 [ wiki.example.com          ]
 [ABBRECHEN]            [ANWENDEN]
```
Entfernte Zeilen rot durchgestrichen, neue grün unterstrichen. Anwenden bleibt gesperrt, bis (falls nötig) der Name stimmt und der Modus „schreiben" ist.

### Neuer Dienst (Schritte)
`1 NAME & ZIEL · 2 ART & ZUGRIFF · 3 ZERTIFIKAT · 4 ZUSÄTZE · 5 VORSCHAU`; Fortschritt als Linie mit fünf Marken oben, ein Schritt pro Bildschirm (Handy).

### Zertifikate
Je Zertifikat: Name (Mono), Anbieter, Verwendet-von (ausklappbar), **Ablaufband**: waagerechte Linie über 90 Tage, Marke „heute", Ende mit Datum; daneben „5 TAGE" in Zilla, Farbe nach Warnstufe (Ocker < 14, Rot < 5). Knopf „ERNEUERN".

### Zugänge, Protokoll, Einstellungen
Zugänge: Tabelle/Zeilen mit Name, System-Symbol, Rechte (als kleine Stempel), Geltungsbereich, Ablauf, Tresor-Verweis in Mono, Hinweis in Ocker. Protokoll: Zeitleiste (Mono), je Eintrag Aktion, Akteur, Ergebnis; darunter Schnappschüsse mit „ZURÜCKSPIELEN". Einstellungen: Darstellung (System/Hell/Dunkel), Prüfintervall, Warnschwelle, Export-Knopf, Angemeldet als …

## Icon-Liste (eigener Sprite `icons.svg`, 24er Raster, 1,6 px, eckig)
`register` (Buch), `wolke` (Cloudflare), `rack` (Technitium), `weiche` (Proxy), `siegel` (Zertifikat), `schluessel`, `haus` (intern), `kompass` (öffentlich), `uhr`, `lupe`, `stift`, `plus`, `papierkorb`, `warnung`, `haken`, `kreuz`, `abgleich`, `schild` (SSO), `feder` (Protokoll), `rueckspul` (Schnappschuss), `schloss`, `regler`, `pfeil-rechts`, `pfeil-links`, `abmelden`, `filter`, `neu` (Dokument mit Plus), `auge`, `sonne/mond`.

## Technik
Reines HTML/CSS/JS-Module, Hash-Router, kein Build. `app.css` Tokens als CSS-Variablen, `prefers-color-scheme` plus `data-thema` am `<html>`. `app.js` (Router, Zustand, Ansichten), `api.js` (fetch + CSRF), `icons.svg` per `<use href="icons.svg#name">`. Alle Texte deutsch, Escaping über `textContent`/`el()`-Helper, kein `innerHTML` mit Daten.

## Umsetzungsstand (2026-12-12)
Gebaut in `web/` (`index.html`, `app.css`, `app.js`, `ansichten.js`, `ui.js`, `api.js`, `icons.svg`, `thema.js`, `favicon.svg`), alle Bildschirme und Zustände aus diesem Konzept, geprüft mit 40 Screenshots in `docs/screens/` (Handy 390×844 und Desktop 1280×800, hell und dunkel).

Abweichungen vom Konzept und warum:
- **Graustufe `mute` im hellen Thema dunkler** (`#66625A` statt `#7A7568`): Hinweistext auf dem Zettelgrund erreicht sonst nur 4,48:1; jetzt ≥ 4,8:1. Alle Textpaare in beiden Themen messen ≥ 4,5:1.
- **Seitenspalte 410 px** statt 460 px und Spaltenköpfe **CF · DNS · NPM · TLS** statt ausgeschrieben, sonst passt die siebte Spalte (Status) bei 1280 px nicht neben den Seitenbogen.
- **Handy: „Neuer Dienst“ und Bearbeiten/Löschen nur als Symbol** (mit Titel/Tooltip), sonst brechen die Abschnittsüberschriften um.
- **Siegel „nicht nötig“** (`–` statt gestricheltes Kästchen) bei Namen, für die ein System gar nicht erwartet wird (reine DNS-Namen brauchen keinen Proxy-Host und kein Zertifikat). Das gestrichelte Kästchen bleibt für „fehlt, sollte aber da sein“.
- **Sortierung**: Namen in `lan.example` stehen hinter den Domains, sonst alphabetisch.
- **Filter „Fehlt in“** (Cloudflare / Technitium / NPMplus) statt „System“: zeigt gezielt die Lücken zwischen den Systemen. Läuft auf dem Gerät, die Liste kommt einmal vom Server.
- **Neuer Dienst auf dem Handy**: Schrittleiste als fünf Segmente plus „Schritt n von 5“; die Beschriftungen stehen erst ab Desktop daneben.
- **Doppelter Rahmen** (Außenlinie + 1 px Linie mit 3 px Abstand) statt „Doppellinie oben“ für den Änderungsbogen; wirkt wie eine Urkunde und ist sauber gerendert.

Technik: kein Build, ES-Module, Hash-Router, kein `innerHTML`, kein `eval`, keine fremden Ressourcen. Stile als CSS-Variablen; Inline-Stile nur über CSSOM (`el.style`), damit eine strenge Content-Security-Policy später keine Anpassung braucht.

## Entwicklung
```
python3 web/dev/mock_server.py --modus schreiben --port 8780   # Mock mit bereinigten Daten, dann http://127.0.0.1:8780/
python3 web/dev/szenarien.py > /tmp/s.json && python3 web/dev/shot.py /tmp/s.json   # alle Screenshots neu (docs/screens)
```
Zustände ansehen: `/dev/zustand?modus=lesen|schreiben&adapter_aus=cloudflare&leer=1&fehler=1&abgemeldet=1&langsam=800&reset=1`. Ein Eintrag mit Inhalt „fehler“ schlägt beim Anwenden fehl und wird zurückgerollt; `dns.example.com` und alle Mail-Einträge sind geschützt (Name tippen).
