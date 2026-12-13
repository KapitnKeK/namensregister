# Namensregister

**One screen for everything that makes a hostname work:** public DNS, internal DNS, reverse-proxy hosts, TLS certificates, access rules, health checks and an inventory of your API credentials. Look, search, preview every change, apply it, roll it back.

> A self-hosted web app in the style of an old register book (paper, ink, ruled lines, stamps). Mobile first, light and dark.
> Status: **0.2.0**, used daily by its author at home. The UI and the API field names are in **German**; code comments too. See [Language](#language--sprache).

![Register on a phone](docs/screens/handy-register-hell.png)

## What it does

- **Register** of all names, merged from your systems: *public* (Cloudflare), *internal* (Technitium), *proxy host* (NPMplus), certificate, SSO client, reachability. Filters for kind and status; per name the four seals **CF · DNS · NPM · TLS** show where an entry exists.
- **Internal DNS in the zone model:** one primary Technitium server is the source of truth and the only one written; any number of secondaries follow by zone transfer. The register shows the roles and the zone serials and tells *"transfer still running"* from *"really differs"*. No zones are ever created or deleted by the app.
- **Finds drift:** a name that resolves internally but has no proxy host, a proxy host without internal DNS, DNS servers that disagree, certificates about to expire, dead targets.
- **Changes are never direct.** Every change becomes a *preview* (before/after), needs a confirmation, takes a *snapshot* of the affected system, is applied, **verified** (resolution/HTTP), and **rolled back automatically** if the check fails. Deleting and protected names require typing the name.
- **Create** single entries or a whole service in one go (internal DNS + proxy host + certificate + public DNS). **Request, renew and delete certificates** (Let's Encrypt via NPMplus, DNS or HTTP challenge, wildcard).
- **Credentials inventory:** which token, which rights, which expiry, *where the secret lives* (never the value).
- **Read-only mode** and a write switch in the settings. Login via OpenID Connect, only the users you list.
- **Pluggable adapters:** the four roles (public DNS, internal DNS, reverse proxy, SSO) can be filled by your own provider. See [docs/ADAPTER.md](docs/ADAPTER.md).

|  |  |
|---|---|
| ![Detail sheet](docs/screens/desktop-register-detail-hell.png) | ![Change sheet](docs/screens/desktop-bogen-hell.png) |
| ![Menu](docs/screens/desktop-menue-hell.png) | ![Certificates](docs/screens/desktop-zertifikate-hell.png) |

## Try it in 30 seconds (no real systems needed)

```sh
docker compose -f docker-compose.demo.yml up --build
# open http://localhost:8780 — everything is simulated with example.com data
```

Without Docker: `python3 web/dev/mock_server.py --modus schreiben` (standard library only).

## Install

1. `cp config.example.yaml config.yaml` and `cp .env.example .env`, fill both. **Secrets only in `.env`**, never in the YAML file.
2. Create an OIDC client in your identity provider (redirect `https://<your-host>/anmelden/rueck`), put client id/secret in the config.
3. Create API credentials with the *least* rights: Cloudflare token (Zone → DNS → Edit, Zone → Zone → Read, only your zones); a Technitium API token per server; a dedicated NPMplus user.
4. `docker compose up -d --build`, open the URL, log in. The app starts **read-only**; switch writing on in *Settings* when you are ready.

Technitium and NPMplus often use self-signed certificates. The app does **not** trust them blindly: set the SHA-256 fingerprint of the server certificate (`TN_PIN_<ID>`, `NPM_PIN`); without a fingerprint the connection is refused.
Kubernetes example with NetworkPolicies: [deploy/kubernetes/dnsmaster.example.yaml](deploy/kubernetes/dnsmaster.example.yaml).

## Configuration

`config.example.yaml` is commented line by line. Short version:

| What | Where |
|---|---|
| zones, servers (one primary, any number of secondaries for Technitium), URLs, who may log in, protected names, which adapter fills which role | `config.yaml` |
| tokens, passwords, OIDC client secret, emergency token | environment / `.env` |
| write mode | `schreiben:` (start value), then the switch in *Settings* (stored in the database) |

## Security model

1. **Preview → confirmation → snapshot → apply → verify → automatic rollback.**
2. **Protected entries** (zone apex, MX/TXT/DKIM/SPF, `_acme-challenge`, names you list, this app itself): shown, changed only after typing the name.
3. **Read-only by default**; the API answers `403 schreiben_aus` to every write while off.
4. Secrets only in the environment; never in API answers, logs or the protocol. Pinned certificates for self-signed endpoints.
5. CSRF header on every write, httpOnly session cookie, only listed OIDC users.
6. Run it **inside your network** (not on the internet). The container is read-only, non-root, no capabilities.

Report vulnerabilities privately: see [SECURITY.md](SECURITY.md).

## Development

```sh
python3 -m venv .venv && . .venv/bin/activate
pip install -r server/requirements.txt websockets
cd server && python -m pytest -q          # 95 tests, no network
python web/dev/klicktest.py               # 26 browser tests against the mock (needs Chromium)
```

Layout: `server/dnsmaster/` (FastAPI, SQLite), `server/dnsmaster/adapters/`, `web/` (plain HTML/CSS/JS modules, no build step), `web/dev/` (mock server, fixtures, browser tests), `deploy/`, `docs/`, [API.md](API.md) (the contract between server and UI), [DESIGN.md](DESIGN.md).

## Roadmap

- Neutral role names instead of the historical `cloudflare/technitium/npm/keycloak` (API v2).
- More adapters: AdGuard Home, Pi-hole, GoDaddy, Hetzner DNS, Route 53, Caddy/Traefik, nginx.
- Zone consolidation helper (many single-name zones → one zone) with export (the zone model itself is built in since 0.2.0, see [docs/ADAPTER.md](docs/ADAPTER.md)).
- English UI (i18n) and English identifiers.
- Optional automatic zone-transfer setup (today a one-time manual step in Technitium).

## License

MIT, see [LICENSE](LICENSE). Fonts: SIL OFL 1.1, see [THIRD-PARTY.md](THIRD-PARTY.md).

## Language / Sprache

Code, comments, API field names and the UI are German (this is a personal project that grew in German). The README and the adapter guide are bilingual. Translating the UI strings is welcome — see CONTRIBUTING.

---

# Namensregister (Deutsch)

**Eine Oberfläche für alles, was einen Namen zum Laufen bringt:** öffentlicher DNS, interner DNS, Reverse-Proxy-Hosts, TLS-Zertifikate, Zugriffsregeln, Erreichbarkeit und ein Inventar der API-Zugänge. Ansehen, suchen, jede Änderung vorher prüfen, anwenden, zurückrollen.

Selbst gehostete Web-App im Stil eines alten Amtsbuchs (Papier, Tinte, Linien, Stempel), zuerst fürs Handy gebaut, hell und dunkel.

## Was es kann

- **Register** aller Namen aus deinen Systemen zusammengeführt: öffentlich (Cloudflare), intern (Technitium), Proxy-Host (NPMplus), Zertifikat, SSO-Client, Erreichbarkeit. Filter nach Art und Status; vier Siegel **CF · DNS · NPM · TLS** zeigen, wo ein Eintrag existiert.
- **Interner DNS im Zonenmodell:** ein Primärserver (Technitium) ist die Wahrheit und der einzige, auf dem geschrieben wird; beliebig viele Sekundärserver folgen per Zonenübertragung. Das Register zeigt die Rollen und die Zonenserien und unterscheidet „Übertragung läuft“ von „weicht wirklich ab“. Die App legt nie Zonen an oder löscht sie.
- **Findet Abweichungen:** Name löst intern, hat aber keinen Proxy-Host; Proxy-Host ohne internen DNS; DNS-Server, die sich widersprechen; ablaufende Zertifikate; tote Ziele.
- **Nie direkt ändern:** Vorschau (vorher/nachher) → Bestätigung → Schnappschuss des Systems → Anwenden → **Prüfen** → bei Fehler **automatisch zurückrollen**. Löschen und geschützte Namen verlangen, dass man den Namen tippt.
- **Anlegen** einzelner Einträge oder eines ganzen Dienstes in einem Rutsch (interner DNS + Proxy-Host + Zertifikat + öffentlicher DNS). **Zertifikate beantragen, erneuern, löschen** (Let's Encrypt über NPMplus, DNS- oder HTTP-Challenge, Wildcard).
- **Zugänge-Inventar:** welcher Token, welche Rechte, welcher Ablauf, *wo das Secret liegt* (nie der Wert).
- **Nur-lesen-Modus** und Schreibschalter in den Einstellungen. Anmeldung per OpenID Connect, nur die Nutzer, die du einträgst.
- **Austauschbare Adapter** für die vier Rollen (öffentlicher DNS, interner DNS, Reverse-Proxy, SSO): [docs/ADAPTER.md](docs/ADAPTER.md).

## Ausprobieren (ohne echte Systeme)

```sh
docker compose -f docker-compose.demo.yml up --build     # dann http://localhost:8780
```

## Installation in Kürze

1. `config.example.yaml` → `config.yaml`, `.env.example` → `.env`, beides ausfüllen. **Secrets nur in `.env`.**
2. OIDC-Client im Anmeldedienst anlegen (Rücksprung `https://<dein-host>/anmelden/rueck`).
3. API-Zugänge mit den **kleinsten** Rechten anlegen: Cloudflare-Token (Zone → DNS → Bearbeiten, Zone → Zone → Lesen, nur deine Zonen), je Technitium-Server ein API-Token, ein eigener NPMplus-Benutzer.
4. `docker compose up -d --build`. Die App startet **nur lesend**; Schreiben schaltest du in den Einstellungen ein.

Selbst signierte Zertifikate (Technitium, NPMplus) werden **nicht blind akzeptiert**: den SHA-256-Fingerabdruck in `TN_PIN_<ID>` bzw. `NPM_PIN` eintragen, sonst wird die Verbindung verweigert.

## Sicherheit, Entwicklung, Lizenz

Siehe oben (Security model, Development). Lizenz MIT. Schwachstellen bitte vertraulich melden: [SECURITY.md](SECURITY.md).
