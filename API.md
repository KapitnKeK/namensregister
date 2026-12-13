# API-Vertrag (Server ⇄ Oberfläche)

Alle Pfade unter `/api`, JSON, UTF-8, deutsche Feldnamen. Anmeldung per OpenID Connect (getestet mit Keycloak); Session-Cookie `dm_sitzung`, httpOnly, SameSite=Lax. Ohne Sitzung: `401` mit `{"anmelden":"/anmelden"}`. Alle schreibenden Aufrufe brauchen Header `X-DM-CSRF` (Wert aus `/api/ich`).
Der Server hat einen **Betriebsmodus**: `lesen` (Schreib-Endpunkte antworten `403 {"fehler":"schreiben_aus"}`) oder `schreiben`. Ab 0.2.0 steuert ihn ein **Schalter in den Einstellungen** (`PUT /api/einstellungen {"schreiben":true|false}`), der in der Datenbank steht und Neustarts überlebt; die Umgebungsvariable `DNSMASTER_SCHREIBEN=aus|ein` ist nur der Anfangswert, solange der Schalter nie benutzt wurde.
Änderungen am Vertrag: Server-Seite schreibt sie in `API-AENDERUNGEN.md` (Datum, was, warum), die Oberfläche liest das.

## Allgemein
- Fehler: HTTP-Status + `{"fehler":"kuerzel","meldung":"Text auf Deutsch"}`.
- Zeiten ISO-8601 mit Zeitzone.
- „Art" eines Namens: `oeffentlich` (Cloudflare + NPM), `intern` (Technitium + NPM, nur LAN), `beides`, `nur-dns` (ohne NPM-Host), `weiterleitung` (NPM-Weiterleitung), `geschuetzt` (Mail/TXT/Zertifikats-Challenges, nur anzeigen), `unbekannt`.
- Status eines Namens: `ok`, `abweichend` (Systeme widersprechen sich), `veraltet` (Ziel antwortet nicht/zeigt auf abgeschaltetes), `unvollstaendig` (z. B. intern ohne DNS), `geschuetzt`.

## Lesen
- `GET /api/ich` → `{"name":"admin","modus":"lesen|schreiben","csrf":"…","version":"0.2.0","adapter":[{"system":"cloudflare|technitium|npm|keycloak","ok":true,"meldung":"…","zuletzt":"…"}]}`
- `GET /api/eintraege?art=&status=&suche=&system=` → Liste:
```json
{"name":"wiki.example.com","zone":"example.com","art":"beides","status":"unvollstaendig","verwaltet":false,
 "ziel":{"schema":"http","host":"198.51.100.250","port":8080},
 "quellen":{
   "cloudflare":{"vorhanden":true,"typ":"CNAME","inhalt":"example.com","proxied":false,"id":"…"},
   "technitium":{"vorhanden":false,"ip":null,"server":{"ns1":false,"ns2":false},"primaer":"ns1","serien":{"ns1":30,"ns2":30},"uebertragung_laeuft":false},
   "npm":{"vorhanden":true,"id":24,"zugriff":"offen|nur-lan|liste:<name>","zertifikat_id":2,"ssl_erzwungen":true,"aktiv":true}},
 "zertifikat":{"id":2,"gueltig_bis":"2026-12-17T16:19:35+01:00","tage":5,"name":"*.example.com"},
 "sso":{"keycloak_client":"xwiki","aktiv":true},
 "erreichbar":{"http":200,"ms":120,"tls_tage":5,"geprueft":"…"},
 "hinweise":["Intern nicht aufgelöst (Technitium fehlt)"]}
```
- `GET /api/eintraege/{name}` → wie oben plus `"verlauf":[{"zeit":"…","akteur":"admin","aktion":"…"}]`, `"roh":{"cloudflare":[…],"technitium":[…],"npm":{…}}` (nur Einträge zu diesem Namen, keine Secrets).
- `GET /api/zonen` → `[{"system":"cloudflare|technitium","name":"example.com","typ":"Primary|Secondary|…","eintraege":28,"status":"ok|uebertragung","server":"ns1","serie":30}]` (bei Technitium je Server und Zone; `status` `uebertragung` = der Sekundärserver hinkt, die Zonenübertragung läuft noch)
- `GET /api/zertifikate` → `[{"id":2,"name":"example.com, *.example.com","anbieter":"letsencrypt","herausgeber":"…","domains":["example.com","*.example.com"],"gueltig_bis":"…","tage":5,"verwendet_von":["wiki.example.com",…],"erneuerung":"certbot/dns-cloudflare","letzter_versuch":"…"}]`
- `GET /api/zugaenge` → Inventar der API-Zugänge **ohne Werte**: `[{"name":"Cloudflare API-Token","system":"cloudflare","rechte":["DNS Edit","Zone Read","Zone Write"],"geltungsbereich":"alle Zonen","ablauf":null,"zuletzt_geprueft":"…","ok":true,"tresor":"Passwortmanager: Cloudflare API-Token","hinweis":"Ablaufdatum fehlt"}]`
- `GET /api/abweichungen` → Liste der Namen mit Status ≠ ok und je Abweichung ein Satz.
- `GET /api/protokoll?limit=&name=` → `[{"id":1,"zeit":"…","akteur":"admin","aktion":"anlegen","system":"technitium","name":"…","ergebnis":"ok|fehler","schnappschuss":"s-…"}]`
- `GET /api/schnappschuesse` → `[{"id":"s-20261212-120000","zeit":"…","system":"technitium","grund":"vor Anwenden v-12","groesse":1234}]`
- `GET /api/pruefung/{name}` → macht jetzt einen Erreichbarkeits-Check (DNS intern, HTTP, TLS) und liefert Ergebnis je Schritt (`[{"schritt":"dns-intern","ok":true,"detail":"198.51.100.215"},…]`).

## Ändern (nur Modus `schreiben`)
Zweistufig: erst **Vorschau**, dann **Anwenden**. Nie direkt schreiben.
- `POST /api/vorschau` Body `{"aenderungen":[{"op":"anlegen|aendern|loeschen","system":"cloudflare|technitium|npm","name":"test.example.com","daten":{…}}]}` → `{"vorschau_id":"v-…","gueltig_bis":"…","schritte":[{"nr":1,"system":"technitium","op":"anlegen","vorher":null,"nachher":{…},"risiko":"niedrig|mittel|hoch","warnung":null,"bestaetigung_noetig":false}],"geschuetzt":false}`
  `daten` je System: cloudflare `{"typ":"CNAME","inhalt":"example.com","ttl":1,"proxied":false}`; technitium `{"typ":"A","ip":"198.51.100.215"}`; npm `{"ziel_host":"…","ziel_port":8080,"schema":"http","zugriff":"offen|nur-lan","zertifikat_id":2,"ssl_erzwungen":true,"websocket":true}`.
  Geschützte Einträge (Apex, MX/TXT/DKIM/SPF, `_acme-challenge`, der Host des DNS-Masters selbst) liefern `"geschuetzt":true` und brauchen im Anwenden `"bestaetigung":"<name>"` (Namen tippen).
- `POST /api/anwenden` Body `{"vorschau_id":"v-…","bestaetigung":"…optional"}` → `{"ergebnis":"ok|teilweise|fehler|zurueckgerollt","schritte":[{"nr":1,"ok":true,"pruefung":"…"}],"schnappschuss":"s-…"}`. Ablauf serverseitig: Schnappschuss → Schreiben → Prüfen (Auflösung/HTTP) → bei Fehler automatisch zurück.
- `POST /api/zurueck/{schnappschuss}` → stellt das betroffene System aus dem Schnappschuss wieder her (wieder über Vorschau-Schritt: Antwort ist eine Vorschau, dann Anwenden).
- `POST /api/neuer-dienst/vorschau` Body `{"name":"foo.example.com","ziel_host":"192.0.2.x","ziel_port":8080,"schema":"http","art":"intern|oeffentlich","zugriff":"nur-lan|offen","zertifikat_id":2,"zabbix_check":true,"keycloak_client":false}` → wie `/api/vorschau` (mehrere Schritte über mehrere Systeme), danach `/api/anwenden`.
- `POST /api/zertifikate/{id}/erneuern` → löst die Erneuerung aus (Vorschau/Anwenden nicht nötig, aber Protokoll).
- `POST /api/eintraege/{name}/verwaltet` Body `{"verwaltet":true}` → Schalter „verwaltet/beobachtet".
- `POST /api/export` → erzeugt Export (JSON) aller Systeme als Schnappschuss `s-…` und gibt ihn zurück.

## Einstellungen
- `GET/PUT /api/einstellungen` → `{"darstellung":"system|hell|dunkel","pruefintervall_min":10,"zertifikat_warnung_tage":14}`


## Schreibende Endpunkte (Vorschau, Anwenden, Zertifikate)
- **`verwaltet` ist veraltet**: Jeder Name ist bearbeitbar (`verwaltet` ist immer `true`, `POST /api/eintraege/{name}/verwaltet` ändert nichts). Neu je Eintrag: `angelegt_von_app` (bool, vom Dienst angelegt) und `schutzgrund` (Text oder `null`: der DNS-Master selbst, Apex einer Zone, `_acme-challenge…`, Mail-/Dienst-Eintrag). Geschützte Namen verlangen im Anwenden die Tippbestätigung.
- **Löschen verlangt immer die Tippbestätigung** (`bestaetigung_text` = Name).
- **`POST /api/zertifikate/vorschau`** Body `{"aktion":"anlegen","domains":["x.example.com","*.example.com"],"challenge":"dns|http"}` · `{"aktion":"erneuern","id":2}` · `{"aktion":"loeschen","id":7}` → normale Vorschau (System `npm-zertifikat`, Schritte `anlegen`/`aendern` (= erneuern)/`loeschen`), danach `POST /api/anwenden`. Wildcard nur mit `dns`. Löschen nur für **nicht verwendete** Zertifikate (`409 in_benutzung`), immer mit Namen tippen. Das Cloudflare-Token geht nur im Aufruf an NPMplus (`dns_provider_credentials`), nie in Vorschau/Protokoll/Schnappschuss/Fehlermeldung. Ein gelöschtes Zertifikat lässt sich nicht aus einem Schnappschuss zurückholen.
- **`POST /api/neuer-dienst/vorschau`**: `art` jetzt `intern` (Technitium + Proxy, nur LAN), `oeffentlich` (Cloudflare + Proxy), `beides` (alle drei). Was es in einem System schon gibt, wird übersprungen (`uebersprungen: ["technitium: gibt es schon"]`); gibt es alles schon: `409 existiert`. Ohne `zertifikat_id` wird ein vorhandenes passendes (genau oder Wildcard) gewählt.
- **`GET/PUT /api/einstellungen`** enthält `schreiben` (bool, siehe oben). Änderungen am Schalter stehen im Protokoll (`schreiben-an`/`schreiben-aus`).
- Fehlerkürzel: `in_benutzung` (409), `ungueltig`/`zone_unbekannt`/`daten_fehlen` (400), `existiert`/`nicht_gefunden` (409), sonst 502.

## 0.2.0 (Technitium im Zonenmodell)
- `quellen.technitium.server` ist ein Objekt `{<Server-Kennung>: true|false}` (Kennungen aus der Konfiguration, zum Beispiel `ns1`, `ns2`). Neu: `primaer` (Kennung des Primärservers), `serien` (SOA-Zonenserie je Server), `uebertragung_laeuft` (ein Sekundärserver hinkt).
- Status/Hinweise: Fehlt ein Eintrag auf einem Sekundärserver, dessen Zonenserie **kleiner** ist als die des Primärservers, ist das **kein** `abweichend`, sondern der Hinweis „Zonenübertragung läuft“. Bei gleicher Serie ist es `abweichend`. Der Primärserver ist die Wahrheit.
- Schreiben: Der Dienst ändert Technitium nur auf dem Primärserver (Eintrag in seiner Zone, nie Zonen anlegen oder löschen) und prüft danach mit Wartezeit, ob die Sekundärserver gleich antworten (einmaliger `zones/resync`). Eine Änderung, die ein Sekundärserver noch nicht hat, wird gemeldet und nicht zurückgerollt.
- `GET /api/zonen`: neue Felder `server`, `serie`, Status `uebertragung`.
