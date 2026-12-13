# Adapter guide · Adapter-Anleitung

English first, Deutsch darunter.

## English

### Roles and adapters

The core knows four **roles**. Each role is filled by one adapter (a Python class), chosen in `config.yaml`:

| Role key (historical) | Meaning | Built in |
|---|---|---|
| `cloudflare` | public DNS | Cloudflare |
| `technitium` | internal DNS (one or many servers) | Technitium |
| `npm` | reverse proxy: hosts, certificates, access rules | NPMplus |
| `keycloak` | SSO, read only: which names have a client | Keycloak |

A role without an entry is off. The key names are historical; the roadmap renames them to neutral names (API v2). The *provider* behind a role is the `typ:`:

```yaml
adapter:
  cloudflare:
    typ: "my_package.godaddy:GoDaddy"     # built-in name or "module:Class"
    zonen: [example.com]
```

### The contract

An adapter is a class with `system = "<role key>"`, `__init__(self, cfg, client=None)` and these methods. Steps are plain dicts (JSON-serializable, they are stored in the database):

| Method | Purpose |
|---|---|
| `lesen()` | Return the current state. Public DNS: `{zone: [entry]}` with `entry = {id, zone, name, typ, inhalt, proxied, ttl}`. Internal DNS: `{server_id: [entry]}`. Never raise for "empty". Raise `AdapterFehler` if the system is unreachable. |
| `gesund()` | `(ok, text)` health check. |
| `planen(op, name, daten)` | **Changes nothing.** Returns a list of *steps* for `op` in `anlegen / aendern / loeschen`. Step = `schritt(system, op, name, vorher, nachher, risiko, warnung, **details)`. Set `bestaetigung_noetig=True` for deletes and `geschuetzt=True` for protected entries (apex, mail types). Raise `AdapterFehler(..., "existiert")` if it already exists and `"nicht_gefunden"` if it does not; the core relies on these codes. |
| `anwenden(schritt)` | **Writes.** Use only what the step contains (`details`, `vorher`, `nachher`). |
| `pruefen(schritt)` | Read back and return `(ok, text)`. If `False`, the core rolls back. |
| `exportieren(namen=None)` | Snapshot: `{"betroffen": None | [names], "daten": ...}`. Must contain everything `rueckschritte` needs. |
| `rueckschritte(snapshot)` | Steps that restore the snapshotted names (create what vanished, change what differs, delete what is new). Return `[]` when nothing is left to do. |

Rules: no secrets in steps, snapshots, logs or exceptions; timeouts on every network call; translate provider errors to `AdapterFehler(message, code)`; be idempotent where the provider allows.

### Add a new DNS provider (example: GoDaddy)

1. Copy `server/dnsmaster/adapters/_vorlage.py` to `my_package/godaddy.py` (or into `adapters/`). It is an in-memory implementation that already passes the contract tests.
2. Replace every `# ERSETZEN` spot by provider API calls. Read the token from the environment in `__init__` (add the variable to `.env.example`).
3. Add your class to `ANBIETER` in `server/tests/test_adapter_vertrag.py` and make the contract tests pass (with a fake HTTP client, see `tests/test_adapter.py` for the Cloudflare example).
4. Register: `typ: "my_package.godaddy:GoDaddy"` in the config. To ship it with the project, add it to `TYPEN` in `adapters/__init__.py`.
5. Add the "where does the secret live" hint under `tresor:` and the credential check to `/api/zugaenge` if you like.

### Add a new proxy or resolver (example: AdGuard Home as internal DNS)

Fill the role `technitium` (internal DNS): `lesen()` returns `{server_id: [entry]}` with `entry = {name, typ, inhalt, ttl, zone, zone_typ, serien}`; the core merges the servers by `server_id` and compares. `serien` is `{server_id: zone serial}` (optional): with it the core can tell *"zone transfer still running"* (secondary serial < primary serial) from *"really differs"* (same serial, different content). The first server in the config (or `primaer:`) is the **primary**: it is the source of truth, and an adapter must write **only there**. If your resolver has no zones, set `zone` to the name's registrable domain. A reverse proxy (role `npm`) must additionally provide `lesen() -> {"hosts", "weiterleitungen", "zertifikate", "listen"}` as the NPM adapter does; see `adapters/npm.py` and `tests/fixtures/npm.json`.


### Internal DNS in the zone model (built-in Technitium adapter)

- **One primary, any number of secondaries.** `adapter.technitium.primaer` names the primary (default: the first `server`). Entries are *records inside zones* (`example.com`, `lan.example.com`); there is one zone per domain, not one zone per name.
- **Writing only on the primary.** `anwenden()` adds, replaces or removes the record in its zone. Any write call to a secondary (`zones/records/*`, `zones/create`, `zones/delete`, `zones/options/set`) is **refused in code** (`technitium_sekundaer`); only `zones/resync` (start a transfer) is allowed on a secondary.
- **No zones are created or deleted.** A name without a matching zone on the primary is rejected (`zone_unbekannt`). `zonen:` in the config limits which zones are touched; their apex names are protected. `interne_zonen:` marks zones that exist only on your network (kind *internal* even without a proxy host).
- **After a write, `pruefen()`** checks the primary immediately and then waits up to `warten_s` seconds (default 20, every `pruefabstand_s`) for every secondary to answer the same. After half of that time it triggers one `zones/resync`. A secondary that is still behind is **reported, not rolled back** (the change is correct on the primary). Zone serials (SOA) are read to explain why.
- **One-time setup in Technitium:** on the primary set the zone option `zoneTransfer=UseSpecifiedNetworkACL` with the secondaries' addresses and `notify=SpecifiedNameServers` with the same addresses; on each secondary create the same zone with type *Secondary* and the primary as source. Check that the serials match. Technitium API tokens: one per server (`TN_TOKEN_<ID>`), certificate fingerprints in `TN_PIN_<ID>`.
- **Migrating from many single-name zones** (an old AdGuard-style layout) to one zone per domain is a one-off job you do in Technitium: add the records to the parent zone, check the answers are unchanged, then delete the child zones, take an export first (`POST /api/export`).

### Test requirements

- Contract test green (`pytest server/tests/test_adapter_vertrag.py`).
- Fixtures contain **only placeholder data** (`example.com`, `192.0.2.x`), never real names, addresses or tokens.
- No real network in the test suite.

---

## Deutsch

### Rollen und Adapter

Der Kern kennt vier **Rollen** (öffentlicher DNS, interner DNS, Reverse-Proxy, SSO). Jede Rolle füllt ein Adapter (Python-Klasse), gewählt in `config.yaml` über `typ:` (eingebauter Name oder `"modul:Klasse"`). Die Schlüsselnamen (`cloudflare`, `technitium`, `npm`, `keycloak`) sind historisch; eine Rolle ohne Eintrag ist aus.

### Der Vertrag

Ein Adapter hat `system = "<Rollenschlüssel>"`, `__init__(self, cfg, client=None)` und diese Methoden. Schritte sind einfache Dicts (JSON, werden in der Datenbank gespeichert):

| Methode | Zweck |
|---|---|
| `lesen()` | Aktuellen Zustand liefern (öffentlicher DNS: `{zone: [eintrag]}`, interner DNS: `{server_id: [eintrag]}`). „Leer“ ist kein Fehler; ist das System nicht erreichbar: `AdapterFehler`. |
| `gesund()` | `(ok, text)` |
| `planen(op, name, daten)` | **Ändert nichts.** Liefert Schritte für `anlegen / aendern / loeschen`. Löschen: `bestaetigung_noetig=True`; geschützte Einträge: `geschuetzt=True`. Kürzel `existiert` und `nicht_gefunden` verlangt der Kern. |
| `anwenden(schritt)` | **Schreibt.** Nur das benutzen, was im Schritt steht. |
| `pruefen(schritt)` | Zurücklesen, `(ok, text)`. Bei `False` rollt der Kern zurück. |
| `exportieren(namen=None)` | Schnappschuss mit allem, was `rueckschritte` braucht. |
| `rueckschritte(schnappschuss)` | Schritte, die die gesicherten Namen wiederherstellen. Nichts mehr zu tun → `[]`. |

Regeln: keine Secrets in Schritten, Schnappschüssen, Logs oder Fehlermeldungen; Zeitlimits an jedem Netzaufruf; Anbieterfehler in `AdapterFehler(text, kürzel)` übersetzen.

### Neuen DNS-Anbieter hinzufügen (Beispiel GoDaddy)

1. `server/dnsmaster/adapters/_vorlage.py` kopieren (läuft im Speicher und besteht den Vertragstest schon).
2. Alle `# ERSETZEN`-Stellen durch Aufrufe der Anbieter-API ersetzen; Token aus der Umgebung lesen (Variable in `.env.example` ergänzen).
3. Klasse in `ANBIETER` in `server/tests/test_adapter_vertrag.py` eintragen; Tests grün machen (mit einem Fake-HTTP-Client, Vorbild `tests/test_adapter.py`).
4. In der Konfiguration `typ: "mein_paket.godaddy:GoDaddy"` setzen.

### Neuen Proxy oder Resolver hinzufügen (Beispiel AdGuard Home als interner DNS)

Die Rolle `technitium` füllen: `lesen()` liefert `{server_id: [eintrag]}` mit `eintrag = {name, typ, inhalt, ttl, zone, zone_typ, serien}`. `serien` ist `{server_id: Zonenserie}` (optional): damit unterscheidet der Kern „Zonenübertragung läuft noch“ (Serie Sekundär < Serie Primär) von „weicht wirklich ab“ (gleiche Serie, anderer Inhalt). Der erste Server in der Konfiguration (oder `primaer:`) ist der **Primärserver**: er ist die Wahrheit, und ein Adapter schreibt **nur dort**. Ein Reverse-Proxy (Rolle `npm`) liefert zusätzlich `{"hosts", "weiterleitungen", "zertifikate", "listen"}`, siehe `adapters/npm.py` und `tests/fixtures/npm.json`.

### Interner DNS im Zonenmodell (eingebauter Technitium-Adapter)

- **Ein Primär, beliebig viele Sekundär.** `adapter.technitium.primaer` nennt den Primärserver (Vorgabe: der erste `server`). Einträge sind *Datensätze in Zonen* (`example.com`, `lan.example.com`), eine Zone je Domain, nicht je Name.
- **Schreiben nur auf dem Primärserver.** `anwenden()` fügt den Datensatz in seiner Zone hinzu, ersetzt oder entfernt ihn. Jeder schreibende Aufruf auf einen Sekundärserver (`zones/records/*`, `zones/create`, `zones/delete`, `zones/options/set`) wird **im Code verweigert** (`technitium_sekundaer`); erlaubt ist dort nur `zones/resync` (Übertragung anstoßen).
- **Es werden nie Zonen angelegt oder gelöscht.** Ein Name ohne passende Zone auf dem Primärserver wird abgelehnt (`zone_unbekannt`). `zonen:` begrenzt, welche Zonen angefasst werden; ihre Hauptnamen sind geschützt. `interne_zonen:` markiert Zonen, die es nur im eigenen Netz gibt (Art *intern* auch ohne Proxy-Host).
- **Nach dem Schreiben prüft `pruefen()`** den Primärserver sofort und wartet dann bis zu `warten_s` Sekunden (Vorgabe 20, Abstand `pruefabstand_s`), bis jeder Sekundärserver dasselbe antwortet. Nach der halben Zeit wird einmal `zones/resync` angestoßen. Ein Sekundärserver, der noch hinterherhinkt, wird **gemeldet, nicht zurückgerollt** (die Änderung ist auf dem Primärserver richtig). Die Zonenserien (SOA) erklären, warum.
- **Einmalige Einrichtung in Technitium:** auf dem Primärserver an der Zone `zoneTransfer=UseSpecifiedNetworkACL` mit den Adressen der Sekundärserver und `notify=SpecifiedNameServers` mit denselben Adressen; auf jedem Sekundärserver dieselbe Zone vom Typ *Secondary* mit dem Primärserver als Quelle anlegen. Prüfen, dass die Serien übereinstimmen. API-Token: eins je Server (`TN_TOKEN_<ID>`), Zertifikat-Fingerabdrücke in `TN_PIN_<ID>`.
- **Umstellung von vielen Einzelzonen** (altes AdGuard-Layout) auf eine Zone je Domain machst du einmalig in Technitium: Datensätze in die Elternzone eintragen, prüfen, dass sich keine Antwort ändert, dann die Unterzonen löschen; vorher Export (`POST /api/export`).

### Testvorgaben

Vertragstest grün, Fixtures **nur mit Platzhalterdaten** (`example.com`, `192.0.2.x`), kein echtes Netz in der Testsuite.
