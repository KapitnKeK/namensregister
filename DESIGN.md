# Gestaltung — „Namensregister"

Gestaltungskonzept „Namensregister“: **ein Amtsbuch / Grundbuch für Namen**. Papier, Tinte, Linien statt Karten, Stempel für Zustände. Gefühl: alt, rustikal, ruhig, genau. **Kein KI-Look**: keine Verläufe, kein Glas, keine Schatten-Karten, keine runden Pillen überall, kein Violett-Blau-Neon, keine Emojis, keine Standard-Icon-Sätze ohne Anpassung, keine zentrierten Hero-Texte, keine „Dashboard-Kacheln mit großer Zahl und kleinem Pfeil".

## Grundlagen
- **Papier/Tinte**: hell `paper #F3EFE6`, `ink #1C1B18`, `mute #7A7568`, `rule #CFC8B8`; dunkel `paper #1F1E1A`, `ink #ECE6D6`, `mute #9A9482`, `rule #3B3830`. Zustandsfarben aus derselben Familie: Stempel-Rot `#A23B2A` (dunkel `#E0806C`), Tinten-Grün `#2F6B4F` (`#7CC29C`), Tinten-Blau `#2D4A74` (`#8DA9D6`), Ocker `#9A6A12` (`#D9A441`). Maximal diese vier plus Papier/Tinte. Farbe trägt nie allein Bedeutung: immer Symbol + Text.
- **Schriften** (lokal, `web/fonts`, keine CDN): Zilla Slab für Überschriften und große Wörter, **IBM Plex Mono** für Namen, IPs, Einträge, Zahlen (Tabellenziffern), **IBM Plex Sans Condensed** in Großbuchstaben mit Sperrung für kleine Beschriftungen.
- **Linien statt Karten**: Trennung durch 1-px-Linien in `rule`, Abstände auf 4-px-Raster, Rahmen nur dort, wo ein „Formular/Bogen" gemeint ist. Ecken eckig (Radius 0–2 px).
- **Stempel** für Status: kleine Rahmen mit Condensed-Großbuchstaben (z. B. ÖFFENTLICH, INTERN, ABWEICHEND, VERALTET, GESCHÜTZT), Rahmenfarbe = Zustandsfarbe, minimal gedreht (−1,5°) nur bei großen Stempeln im Detailbogen, in der Liste gerade.
- **Icons**: eigener Satz, Linien 1,6 px, quadratische Enden, spitze Ecken, 24er Raster, ein Sprite `web/icons.svg`. Brauchbar: Register/Buch, Wolke (Cloudflare), Server/Rack (Technitium), Tor/Weiche (Proxy), Schloss/Siegel (Zertifikat), Schlüssel (Zugang), Haus (intern), Globus-Kompass (öffentlich), Uhr (Ablauf), Lupe, Stift, Plus, Papierkorb, Warndreieck, Haken, Kreuz, Pfeil-Wechsel (Abgleich), Schild (SSO), Schreibfeder (Protokoll), Kamera/Rückspulpfeil (Schnappschuss). Nicht färben außer im Zustand.
- **Bewegung**: kaum. 120 ms Einblenden, `prefers-reduced-motion` respektieren.

## Layout
- **Handy zuerst** (390 px), danach Desktop (≥ 960 px: links ein Seitenstreifen mit Reiter-Beschriftungen wie Karteireiter, rechts Inhalt, Detailbogen als rechte Spalte statt Seite).
- Navigation: **Register** (Namen) · **Zertifikate** · **Zugänge** · **Protokoll** (mit Schnappschüssen) · **Einstellungen**. Oben dauerhaft ein Streifen mit Modus: „NUR LESEN" (Ocker) oder „SCHREIBEN AN" (Rot), dazu je Adapter ein kleiner Punkt mit Symbol (Cloudflare, Technitium, NPM, Keycloak).
- **Register (Startseite)**: oben Suche + Filterreihe (Art, Status, System), darunter die **Namensliste als Linienzeilen**: Name in Mono (groß), darunter Ziel klein; rechts eine Reihe aus vier kleinen Siegelzeichen **CF · DNS · NPM · TLS** (vorhanden / fehlt / abweichend), am Rand der Stempel. Kopfzeile mit Zählung „28 Namen · 4 abweichend · 2 laufen in 5 Tagen ab".
- **Detailbogen**: Name als Überschrift (Zilla), darunter drei Spalten bzw. Abschnitte „Öffentlich (Cloudflare)", „Intern (Technitium .80/.81)", „Weiterleitung (NPMplus)", dann „Zertifikat", „Anmeldung (SSO)", „Erreichbarkeit" mit „Jetzt prüfen", „Verlauf". Bearbeiten pro Abschnitt.
- **Änderungsbogen** (Vorschau): Spalten „Vorher" / „Nachher" in Mono, entfernte Zeilen durchgestrichen in Stempel-Rot, neue unterstrichen in Tinten-Grün, Risiko als Stempel, darunter „Anwenden" erst aktiv, wenn bei geschützten Einträgen der Name getippt wurde („Unterschrift").
- **Neuer Dienst**: Schrittfolge auf Linien: 1 Name & Ziel · 2 Art (intern / öffentlich) & Zugriff · 3 Zertifikat · 4 Zusätze (Zabbix-Check, SSO-Client) · 5 Vorschau → Änderungsbogen.
- **Zertifikate**: Liste mit „Ablaufband": waagerechte Linie je Zertifikat mit Markierung für heute und Ablauf, daneben Tage in Zilla. Warnstufen Ocker (<14 Tage), Rot (<5).
- **Zugänge**: Tabelle (Name, System, Rechte, Geltungsbereich, Ablauf, Tresor-Verweis); niemals Werte; fehlendes Ablaufdatum als Ocker-Hinweis.
- **Protokoll**: Zeitleiste in Mono mit Akteur, Aktion, Ergebnis; Schnappschüsse mit Knopf „Zurückspielen" (führt in die Vorschau).
- Leere Zustände, Ladezustände, Fehler und „Adapter nicht erreichbar" **eigens gestaltet** (kurze Sätze, Papier-Hinweiszettel mit Linie, kein Spinner-Zirkus; Laden = dünne Linie, die sich füllt).
- Barrierefrei: Kontrast ≥ 4,5:1, Fokusrahmen sichtbar, Tastatur komplett, Zielgrößen ≥ 44 px auf dem Handy, `lang="de"`.
