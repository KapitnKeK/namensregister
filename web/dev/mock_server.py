#!/usr/bin/env python3
"""Entwicklungs-Mock für die Oberfläche (nur Python-Standardbibliothek, ein Prozess).
Liefert `web/` und die API nach ../../API.md aus bereinigten Fixtures (dev/fixtures.json).

  python3 web/dev/mock_server.py --modus lesen|schreiben [--port 8780] [--bind 127.0.0.1]

Zustände zum Ansehen (GET, ändert nur den Mock):
  /dev/zustand?modus=schreiben | adapter_aus=cloudflare | langsam=800 | leer=1 | fehler=1 | abgemeldet=1 | reset=1
Besondere Fälle: ein Eintrag mit Inhalt „fehler“ schlägt beim Anwenden fehl und wird zurückgerollt;
„example.com“, „dns.example.com“ und alle Mail-/TXT-Einträge sind geschützt (Namen tippen)."""
import argparse, copy, hashlib, json, os, sys, threading, time
from datetime import datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse, parse_qs, unquote

HIER = os.path.dirname(os.path.abspath(__file__))
WEB = os.path.dirname(HIER)
FIX = json.load(open(os.path.join(HIER, "fixtures.json")))
TZ = timezone(timedelta(hours=1))
JETZT = lambda: datetime.now(TZ)
CSRF = "dev-csrf"
SPERRE = threading.Lock()

ZUSTAND = {"modus": "lesen", "adapter_aus": set(), "langsam": 0, "leer": False, "fehler": False, "abgemeldet": False}
DB = {}

SSO = {"example.com": "portal", "sso.example.com": "sso", "photos.example.com": "immich", "cloud.example.com": "nextcloud", "home.example.com": "homeassistant", "vault.example.com": "passwords",
       "wiki.example.com": "xwiki", "terminal.example.com": "guacamole", "monitor.example.com": "zabbix"}
MAIL_NAMEN = ("example.com", "cf2024-1._domainkey.example.com", "resend._domainkey.example.com", "rsend.example.com", "send.example.com")
GESCHUETZT_ZUSATZ = ("dns.example.com",)


def zuruecksetzen():
    DB.clear()
    DB["cf"] = copy.deepcopy(FIX["cf"])
    DB["tn"] = {n: ip for n, ip in FIX["tn"].items()}
    DB["tn81_fehlt"] = {"video.example.com"}            # Vorführfall: ns2 hinkt (Zonenübertragung läuft noch, Serie ns2 < ns1)
    DB["tn81_weicht"] = {"watch.lan.example.com"}       # Vorführfall: ns2 hat den Eintrag bei gleicher Serie nicht (echte Abweichung)
    DB["npm"] = {h["name"]: copy.deepcopy(h) for h in FIX["npm"]}
    DB["certs"] = {c["id"]: {"id": c["id"], "domains": c["domains"], "ende": JETZT() + timedelta(days=c["tage"]), "versuch": JETZT() - timedelta(hours=2)} for c in FIX["certs"]}
    DB["verwaltet"] = {"wiki.example.com"}
    DB["vorschauen"] = {}
    DB["protokoll"] = [
        {"id": 3, "zeit": (JETZT() - timedelta(days=2, hours=3)).isoformat(), "akteur": "admin", "aktion": "ändern", "system": "npm", "name": "api.example.com", "ergebnis": "ok", "schnappschuss": "s-20261210-091200"},
        {"id": 2, "zeit": (JETZT() - timedelta(days=4, hours=1)).isoformat(), "akteur": "admin", "aktion": "anlegen", "system": "technitium", "name": "wiki.example.com", "ergebnis": "ok", "schnappschuss": "s-20261208-174500"},
        {"id": 1, "zeit": (JETZT() - timedelta(days=9)).isoformat(), "akteur": "admin", "aktion": "löschen", "system": "cloudflare", "name": "alt.example.com", "ergebnis": "fehler", "schnappschuss": "s-20261203-120000"}]
    DB["schnapp"] = [
        {"id": "s-20261210-091200", "zeit": (JETZT() - timedelta(days=2, hours=3)).isoformat(), "system": "npm", "grund": "vor Anwenden v-0041", "groesse": 9842},
        {"id": "s-20261208-174500", "zeit": (JETZT() - timedelta(days=4, hours=1)).isoformat(), "system": "technitium", "grund": "vor Anwenden v-0037", "groesse": 31220},
        {"id": "s-20261203-120000", "zeit": (JETZT() - timedelta(days=9)).isoformat(), "system": "cloudflare", "grund": "Export", "groesse": 5120}]
    DB["einst"] = {"darstellung": "system", "pruefintervall_min": 10, "zertifikat_warnung_tage": 14}
    DB["zaehler"] = 41


# ---------- Modell ----------
def name_zone(n):
    for z in ("lan.example.com", "example.com", "example.net"):
        if n == z or n.endswith("." + z): return z
    return n.split(".", 1)[-1]


def erreichbar(name, ziel_ok):
    h = int(hashlib.sha1(name.encode()).hexdigest(), 16)
    if not ziel_ok: return {"http": None, "ms": None, "tls_tage": None, "geprueft": (JETZT() - timedelta(minutes=3)).isoformat()}
    code = 401 if name.startswith("planung") else 302 if name in ("example.com", "chat.example.com") else 200
    return {"http": code, "ms": 40 + h % 320, "tls_tage": None, "geprueft": (JETZT() - timedelta(minutes=2 + h % 7)).isoformat()}


def cert_info(cid):
    c = DB["certs"].get(cid)
    if not c: return None
    tage = max(0, (c["ende"] - JETZT()).days)
    return {"id": c["id"], "gueltig_bis": c["ende"].isoformat(), "tage": tage, "name": ", ".join(c["domains"])}


def alle_namen():
    namen = set(r["name"] for r in DB["cf"]) | set(DB["tn"]) | set(DB["npm"])
    return sorted(namen, key=lambda n: (n.split(".")[::-1]))


def eintrag(name):
    cfr = [r for r in DB["cf"] if r["name"] == name]
    cfa = next((r for r in cfr if r["typ"] in ("A", "AAAA", "CNAME")), cfr[0] if cfr else None)
    tn_ip = DB["tn"].get(name)
    npm = DB["npm"].get(name)
    mail = name in MAIL_NAMEN or any(r["typ"] in ("MX", "TXT") for r in cfr) or name in GESCHUETZT_ZUSATZ
    q_cf = {"vorhanden": bool(cfa), "typ": cfa["typ"] if cfa else None, "inhalt": cfa["inhalt"] if cfa else None, "proxied": bool(cfa and cfa["proxied"]), "id": ("cf-" + hashlib.sha1(name.encode()).hexdigest()[:8]) if cfa else None}
    fehlt81 = name in DB["tn81_fehlt"] or name in DB.get("tn81_weicht", set())
    srv = {"ns1": tn_ip is not None, "ns2": tn_ip is not None and not fehlt81}
    lag = tn_ip is not None and name in DB["tn81_fehlt"]                       # Demo: ns2 hinkt (Serie ns2 < ns1)
    q_tn = {"vorhanden": tn_ip is not None, "ip": tn_ip, "server": srv, "primaer": "ns1",
            "serien": {"ns1": 90 if lag else 89, "ns2": 89}, "uebertragung_laeuft": lag}
    zugriff = None
    if npm:
        zugriff = "nur-lan" if (npm["listen"] and npm["typ"] == "custom") else "offen"
    q_np = {"vorhanden": bool(npm), "id": npm["id"] if npm else None, "zugriff": zugriff, "zertifikat_id": npm["cert"] if npm else None, "ssl_erzwungen": npm["ssl"] if npm else None, "aktiv": npm["aktiv"] if npm else None}
    if mail: art = "geschuetzt"
    elif npm and q_cf["vorhanden"] and q_tn["vorhanden"]: art = "beides"
    elif npm and q_cf["vorhanden"]: art = "oeffentlich"
    elif npm: art = "intern"
    elif cfa and cfa["typ"] == "CNAME" and not q_tn["vorhanden"]: art = "oeffentlich"
    else: art = "nur-dns"
    hinweise = []
    status = "ok"
    ziel_ok = True
    if mail: status = "geschuetzt"
    else:
        if npm and not q_tn["vorhanden"]: status = "unvollstaendig"; hinweise.append("Intern nicht aufgelöst: In Technitium fehlt der Eintrag.")
        if npm and not q_cf["vorhanden"] and zugriff == "offen" and art != "intern" and name.endswith("example.com") and not q_tn["vorhanden"]: pass
        if npm and q_tn["vorhanden"] and not q_cf["vorhanden"] and zugriff == "offen": status = "unvollstaendig"; hinweise.append("Kein öffentlicher Eintrag in Cloudflare, der Proxy-Host ist aber offen.")
        if q_tn["vorhanden"] and lag: hinweise.append("Zonenübertragung läuft: ns2 hat den Eintrag noch nicht (Serie ns2 = 89, ns1 = 90).")
        elif q_tn["vorhanden"] and (not srv["ns1"] or not srv["ns2"]): status = "abweichend"; hinweise.append("Nur auf ns1 vorhanden, die Sekundärserver sind aber auf dem Stand (Übertragung prüfen).")
        if not npm and (q_cf["vorhanden"] or q_tn["vorhanden"]) and name.endswith("example.com") and tn_ip and tn_ip.endswith(".215"): status = "veraltet"; hinweise.append("Kein Proxy-Host in NPMplus, der Name zeigt ins Leere.")
        if name == "games.example.com": status = "veraltet"; ziel_ok = False; hinweise = ["Das Ziel antwortet nicht: Die Windows-VM ist aus."]
        if name == "monitor.example.com": status = "abweichend"; hinweise = ["Das SSO kennt https://monitor.example.com, es gibt aber keinen Proxy-Host."]
        if name == "node1.example.com": status = "veraltet"; hinweise = ["Das Ziel .109:8080 antwortet nicht wie erwartet."]; ziel_ok = False
    ziel = None
    if npm: ziel = {"schema": npm["schema"], "host": npm["host"], "port": npm["port"]}
    elif tn_ip: ziel = {"schema": "http", "host": tn_ip, "port": None}
    zert = cert_info(npm["cert"]) if npm and npm["cert"] else None
    er = erreichbar(name, ziel_ok)
    if zert: er["tls_tage"] = zert["tage"]
    sso = {"keycloak_client": SSO[name], "aktiv": True} if name in SSO else None
    grund = "Das ist der DNS-Master selbst" if name == "dns.example.com" else "Hauptname einer Zone (Apex)" if name in ("example.com", "example.net") else "Zertifikats-Challenge" if name.startswith("_acme-challenge") else "Mail-/Dienst-Eintrag" if mail else None
    return {"name": name, "zone": name_zone(name), "art": art, "status": status, "verwaltet": True, "angelegt_von_app": name in DB["verwaltet"], "schutzgrund": grund, "ziel": ziel,
            "quellen": {"cloudflare": q_cf, "technitium": q_tn, "npm": q_np}, "zertifikat": zert, "sso": sso, "erreichbar": er, "hinweise": hinweise}


def npm_roh(name):
    h = DB["npm"].get(name)
    if not h: return None
    return {"id": h["id"], "domain_names": [name], "forward_scheme": h["schema"], "forward_host": h["host"], "forward_port": h["port"], "certificate_id": h["cert"] or 0,
            "ssl_forced": h["ssl"], "allow_websocket_upgrade": True, "enabled": h["aktiv"],
            "npmplus_access_list_type": h["typ"], "npmplus_access_list_ids": h["listen"]}


def detail(name):
    e = eintrag(name)
    e["verlauf"] = [{"zeit": p["zeit"], "akteur": p["akteur"], "aktion": f'{p["aktion"]} ({p["system"]})'} for p in DB["protokoll"] if p["name"] == name]
    e["roh"] = {"cloudflare": [r for r in DB["cf"] if r["name"] == name], "technitium": [{"name": name, "typ": "A", "ip": DB["tn"][name]}] if name in DB["tn"] else [], "npm": npm_roh(name)}
    return e


def zertifikate():
    out = []
    for c in DB["certs"].values():
        verw = sorted(n for n, h in DB["npm"].items() if h["cert"] == c["id"])
        tage = max(0, (c["ende"] - JETZT()).days)
        out.append({"id": c["id"], "name": ", ".join(c["domains"]), "anbieter": "letsencrypt", "herausgeber": "Let's Encrypt", "domains": c["domains"], "gueltig_bis": c["ende"].isoformat(), "tage": tage,
                    "verwendet_von": verw, "erneuerung": "certbot/dns-cloudflare" if "*" in "".join(c["domains"]) else "certbot/http", "letzter_versuch": c["versuch"].isoformat()})
    return out


def zugaenge():
    return [{"name": "Cloudflare API-Token", "system": "cloudflare", "rechte": ["DNS Edit", "Zone Read", "Zone Write"], "geltungsbereich": "alle Zonen", "ablauf": None, "zuletzt_geprueft": (JETZT() - timedelta(minutes=4)).isoformat(), "ok": "cloudflare" not in ZUSTAND["adapter_aus"], "tresor": "Passwortmanager", "hinweis": "Ablaufdatum fehlt, Geltungsbereich ist breiter als nötig."},
            {"name": "Technitium ns1", "system": "technitium", "rechte": ["Zonen lesen", "Einträge schreiben"], "geltungsbereich": "Server ns1", "ablauf": None, "zuletzt_geprueft": (JETZT() - timedelta(minutes=4)).isoformat(), "ok": "technitium" not in ZUSTAND["adapter_aus"], "tresor": "Passwortmanager", "hinweis": None},
            {"name": "Technitium ns2", "system": "technitium", "rechte": ["Zonen lesen", "Einträge schreiben"], "geltungsbereich": "Server ns2", "ablauf": None, "zuletzt_geprueft": (JETZT() - timedelta(minutes=4)).isoformat(), "ok": "technitium" not in ZUSTAND["adapter_aus"], "tresor": "Passwortmanager", "hinweis": None},
            {"name": "NPMplus-Benutzer der App", "system": "npm", "rechte": ["Proxy-Hosts", "Zertifikate"], "geltungsbereich": "NPMplus", "ablauf": None, "zuletzt_geprueft": (JETZT() - timedelta(minutes=4)).isoformat(), "ok": "npm" not in ZUSTAND["adapter_aus"], "tresor": "Passwortmanager", "hinweis": "Das Secret liegt noch nicht im Passwortmanager."},
            {"name": "Anmeldung der App (OIDC)", "system": "keycloak", "rechte": ["Anmeldung"], "geltungsbereich": "Realm demo", "ablauf": None, "zuletzt_geprueft": (JETZT() - timedelta(minutes=4)).isoformat(), "ok": True, "tresor": "k8s-Secret dnsmaster-oidc", "hinweis": None}]


def ich():
    ad = []
    for s, m in (("cloudflare", "Zonen lesbar"), ("technitium", "alle Server antworten"), ("npm", "19 Hosts"), ("keycloak", "Anmeldung bereit")):
        aus = s in ZUSTAND["adapter_aus"]
        ad.append({"system": s, "ok": not aus, "meldung": "Zeitüberschreitung" if aus else m, "zuletzt": (JETZT() - timedelta(minutes=1)).isoformat()})
    return {"name": "admin", "modus": ZUSTAND["modus"], "csrf": CSRF, "version": "0.1.0-mock", "titel": "Demo", "adapter": ad}


# ---------- Vorschau / Anwenden ----------
GESCH = lambda n: n in ("example.com", "dns.example.com") or n in MAIL_NAMEN or n.startswith("_acme-challenge")


def vorher_von(name, system):
    e = eintrag(name)
    q = e["quellen"][system]
    if not q["vorhanden"]: return None
    if system == "cloudflare": return {"typ": q["typ"], "inhalt": q["inhalt"], "ttl": 1, "proxied": q["proxied"]}
    if system == "technitium": return {"typ": "A", "ip": q["ip"]}
    z = e["ziel"] or {}
    return {"schema": z.get("schema"), "ziel_host": z.get("host"), "ziel_port": z.get("port"), "zugriff": q["zugriff"], "zertifikat_id": q["zertifikat_id"], "ssl_erzwungen": q["ssl_erzwungen"], "websocket": True}


def baue_vorschau(aenderungen, zusatz=None):
    schritte = []
    geschuetzt = False
    for i, a in enumerate(aenderungen, 1):
        name, system, op = a["name"], a["system"], a["op"]
        v = vorher_von(name, system) if system in ("cloudflare", "technitium", "npm") else None
        n = None if op == "loeschen" else (({**v, **a.get("daten", {})}) if (v and op == "aendern") else a.get("daten", {}))
        if op == "anlegen" and system in ("cloudflare", "technitium"): n = {**{"name": name}, **a.get("daten", {})}
        risiko = "hoch" if op == "loeschen" else "mittel" if (system != "technitium" or op == "aendern") else "niedrig"
        warn = "Geschützt: " + name if GESCH(name) else None
        if system == "npm" and n and n.get("zugriff") == "offen": risiko, warn = "hoch", "Der Dienst ist danach aus dem Internet erreichbar."
        s = {"nr": i, "system": system, "op": op, "vorher": v, "nachher": n, "risiko": risiko, "warnung": warn, "bestaetigung_noetig": GESCH(name) or op == "loeschen", "name": name}
        geschuetzt = geschuetzt or GESCH(name)
        schritte.append(s)
    DB["zaehler"] += 1
    vid = f"v-{DB['zaehler']:04d}"
    noetig = [x for x in schritte if x["bestaetigung_noetig"]]
    vs = {"vorschau_id": vid, "gueltig_bis": (JETZT() + timedelta(minutes=15)).isoformat(), "schritte": schritte, "geschuetzt": geschuetzt, "bestaetigung_text": noetig[0]["name"] if noetig else None}
    DB["vorschauen"][vid] = {"v": vs, "a": aenderungen}
    return vs


def baue_zert_vorschau(b):
    akt = b.get("aktion")
    if akt == "anlegen":
        doms = sorted({d.strip().lower() for d in b.get("domains", []) if d.strip()})
        if not doms: return None, ("daten_fehlen", "Mindestens ein Name nötig", 400)
        if b.get("challenge", "dns") == "http" and any(d.startswith("*.") for d in doms): return None, ("ungueltig", "Wildcard-Zertifikate gehen nur per DNS-Herausforderung", 400)
        if any(sorted(c["domains"]) == doms for c in DB["certs"].values()): return None, ("existiert", "Für diese Namen gibt es schon ein Zertifikat", 409)
        a = {"op": "anlegen", "system": "npm-zertifikat", "name": doms[0], "daten": {"domains": doms, "challenge": b.get("challenge", "dns")}}
        s = {"nr": 1, "system": "npm-zertifikat", "op": "anlegen", "name": doms[0], "vorher": None, "nachher": {"domains": doms, "anbieter": "Let's Encrypt", "challenge": b.get("challenge", "dns"), "laeuft_ab": "nach etwa 90 Tagen"},
             "risiko": "niedrig", "warnung": "Fordert ein echtes Zertifikat bei Let's Encrypt an (Ausstellungsgrenzen beachten)", "bestaetigung_noetig": False}
    else:
        c = DB["certs"].get(int(b.get("id", 0)))
        if not c: return None, ("nicht_gefunden", "Zertifikat nicht gefunden", 404)
        name = c["domains"][0]
        vor = {"id": c["id"], "domains": c["domains"], "gueltig_bis": c["ende"].isoformat()}
        if akt == "erneuern":
            a = {"op": "aendern", "system": "npm-zertifikat", "name": name, "daten": {"id": c["id"]}}
            s = {"nr": 1, "system": "npm-zertifikat", "op": "aendern", "name": name, "vorher": vor, "nachher": {**vor, "aktion": "erneuern"}, "risiko": "niedrig", "warnung": None, "bestaetigung_noetig": False}
        else:
            benutzt = sorted(n for n, h in DB["npm"].items() if h["cert"] == c["id"])
            if benutzt: return None, ("in_benutzung", f"Das Zertifikat wird noch verwendet von: {', '.join(benutzt)}", 409)
            a = {"op": "loeschen", "system": "npm-zertifikat", "name": name, "daten": {"id": c["id"]}}
            s = {"nr": 1, "system": "npm-zertifikat", "op": "loeschen", "name": name, "vorher": vor, "nachher": None, "risiko": "hoch", "warnung": "Nicht rückgängig zu machen: Zertifikat und Schlüssel werden gelöscht (neu beantragen geht)", "bestaetigung_noetig": True}
    DB["zaehler"] += 1
    vid = f"v-{DB['zaehler']:04d}"
    vs = {"vorschau_id": vid, "gueltig_bis": (JETZT() + timedelta(minutes=15)).isoformat(), "schritte": [s], "geschuetzt": s["bestaetigung_noetig"], "bestaetigung_text": s["name"] if s["bestaetigung_noetig"] else None}
    DB["vorschauen"][vid] = {"v": vs, "a": [a]}
    return vs, None


def schreibe(a):
    name, system, op, d = a["name"], a["system"], a["op"], a.get("daten", {})
    if system == "npm-zertifikat":
        if op == "anlegen": DB["certs"][max(list(DB["certs"]) + [0]) + 1] = {"id": max(list(DB["certs"]) + [0]) + 1, "domains": d["domains"], "ende": JETZT() + timedelta(days=90), "versuch": JETZT()}
        elif op == "aendern": DB["certs"][d["id"]]["ende"] = JETZT() + timedelta(days=90); DB["certs"][d["id"]]["versuch"] = JETZT()
        else: DB["certs"].pop(d["id"], None)
        return
    if system == "cloudflare":
        DB["cf"] = [r for r in DB["cf"] if not (r["name"] == name and r["typ"] in ("A", "AAAA", "CNAME", d.get("typ")))]
        if op != "loeschen": DB["cf"].append({"zone": name_zone(name), "name": name, "typ": d.get("typ", "CNAME"), "inhalt": d.get("inhalt", "example.com"), "proxied": bool(d.get("proxied")), "ttl": d.get("ttl", 1)})
    elif system == "technitium":
        if op == "loeschen": DB["tn"].pop(name, None); DB["tn81_fehlt"].discard(name)
        else: DB["tn"][name] = d.get("ip") or d.get("inhalt"); DB["tn81_fehlt"].discard(name)
    elif system == "npm":
        if op == "loeschen": DB["npm"].pop(name, None)
        else:
            alt = DB["npm"].get(name, {"id": max([h["id"] for h in DB["npm"].values()] + [0]) + 1, "name": name, "listen": [], "typ": "public", "cert": None, "ssl": True, "aktiv": True, "schema": "http", "host": "", "port": 80})
            alt.update({"schema": d.get("schema", alt["schema"]), "host": d.get("ziel_host", alt["host"]), "port": d.get("ziel_port", alt["port"]), "cert": d.get("zertifikat_id", alt["cert"]), "ssl": d.get("ssl_erzwungen", alt["ssl"])})
            if "zugriff" in d: alt["listen"], alt["typ"] = ([1], "custom") if d["zugriff"] == "nur-lan" else ([], "public")
            DB["npm"][name] = alt


# ---------- HTTP ----------
class Handler(BaseHTTPRequestHandler):
    server_version = "dnsmaster-mock"

    def log_message(self, fmt, *args):
        if os.environ.get("MOCK_LAUT"): sys.stderr.write("%s\n" % (fmt % args))

    def senden(self, code, body, typ="application/json; charset=utf-8"):
        daten = body if isinstance(body, bytes) else json.dumps(body, ensure_ascii=False).encode()
        self.send_response(code)
        self.send_header("Content-Type", typ); self.send_header("Content-Length", str(len(daten))); self.send_header("Cache-Control", "no-store")
        self.end_headers(); self.wfile.write(daten)

    def fehler(self, code, kuerzel, meldung): self.senden(code, {"fehler": kuerzel, "meldung": meldung})

    def body(self):
        n = int(self.headers.get("Content-Length") or 0)
        return json.loads(self.rfile.read(n) or b"{}") if n else {}

    def do_GET(self): self.behandle("GET")
    def do_POST(self): self.behandle("POST")
    def do_PUT(self): self.behandle("PUT")

    def behandle(self, methode):
        u = urlparse(self.path); pfad = unquote(u.path); q = parse_qs(u.query)
        with SPERRE:
            if pfad.startswith("/dev/"): return self.dev(pfad, q)
            if pfad.startswith("/api/"): return self.api(methode, pfad[4:], q)
            if pfad in ("/anmelden", "/abmelden"):
                ZUSTAND["abgemeldet"] = pfad == "/abmelden"
                ziel = (q.get("danach") or ["/#/"])[0]
                self.send_response(302); self.send_header("Location", ziel if ziel.startswith("/") else "/#/"); self.end_headers(); return
            return self.statisch(pfad)

    def statisch(self, pfad):
        if pfad in ("", "/"): pfad = "/index.html"
        p = os.path.normpath(os.path.join(WEB, pfad.lstrip("/")))
        if not p.startswith(WEB) or not os.path.isfile(p) or "/dev/" in p.replace(WEB, ""): return self.fehler(404, "nicht_gefunden", "Nicht gefunden.")
        typ = {".html": "text/html; charset=utf-8", ".css": "text/css; charset=utf-8", ".js": "text/javascript; charset=utf-8", ".svg": "image/svg+xml", ".ttf": "font/ttf", ".json": "application/json"}.get(os.path.splitext(p)[1], "application/octet-stream")
        self.senden(200, open(p, "rb").read(), typ)

    def dev(self, pfad, q):
        if "reset" in q: zuruecksetzen(); ZUSTAND.update({"modus": "lesen", "adapter_aus": set(), "langsam": 0, "leer": False, "fehler": False, "abgemeldet": False})
        if "modus" in q: ZUSTAND["modus"] = q["modus"][0]
        if "adapter_aus" in q: ZUSTAND["adapter_aus"] = set(x for x in q["adapter_aus"][0].split(",") if x)
        if "langsam" in q: ZUSTAND["langsam"] = int(q["langsam"][0])
        for k in ("leer", "fehler", "abgemeldet"):
            if k in q: ZUSTAND[k] = q[k][0] in ("1", "ja", "true")
        self.senden(200, {"zustand": {k: (sorted(v) if isinstance(v, set) else v) for k, v in ZUSTAND.items()}})

    def api(self, m, pfad, q):
        if ZUSTAND["langsam"]: time.sleep(ZUSTAND["langsam"] / 1000)
        if ZUSTAND["abgemeldet"]: return self.senden(401, {"anmelden": "/anmelden", "fehler": "nicht_angemeldet", "meldung": "Nicht angemeldet."})
        schreibend = m != "GET" and pfad != "/einstellungen"
        if m != "GET" and self.headers.get("X-DM-CSRF") != CSRF: return self.fehler(403, "csrf", "Ungültiger Sicherheitswert.")
        if schreibend and ZUSTAND["modus"] != "schreiben": return self.fehler(403, "schreiben_aus", "Schreiben ist aus.")
        t = [x for x in pfad.split("/") if x]
        try:
            if t == ["ich"] and m == "GET": return self.senden(200, ich())
            if t == ["eintraege"] and m == "GET":
                if ZUSTAND["fehler"]: return self.fehler(500, "intern", "Der Server hat einen Fehler gemeldet.")
                if ZUSTAND["leer"]: return self.senden(200, [])
                return self.senden(200, [eintrag(n) for n in alle_namen()])
            if len(t) == 2 and t[0] == "eintraege" and m == "GET":
                if t[1] not in alle_namen(): return self.fehler(404, "nicht_gefunden", "Diesen Namen gibt es nicht.")
                return self.senden(200, detail(t[1]))
            if len(t) == 3 and t[0] == "eintraege" and t[2] == "verwaltet" and m == "POST":
                (DB["verwaltet"].add if self.body().get("verwaltet") else DB["verwaltet"].discard)(t[1]); return self.senden(200, {"ok": True})
            if t == ["zonen"]:
                zs = {}
                for r in DB["cf"]: zs[("cloudflare", r["zone"])] = zs.get(("cloudflare", r["zone"]), 0) + 1
                out = [{"system": s, "name": n, "typ": "Primary", "eintraege": c, "status": "ok"} for (s, n), c in zs.items()]
                tz = {}
                for n in DB["tn"]: tz[name_zone(n)] = tz.get(name_zone(n), 0) + 1
                for zn, c in sorted(tz.items()):
                    out.append({"system": "technitium", "server": "ns1", "name": zn, "typ": "Primary", "eintraege": c, "serie": 90 if zn == "example.com" else 89, "status": "ok"})
                    out.append({"system": "technitium", "server": "ns2", "name": zn, "typ": "Secondary", "eintraege": c, "serie": 89, "status": "uebertragung" if zn == "example.com" else "ok"})
                return self.senden(200, out)
            if t == ["zertifikate"] and m == "GET": return self.senden(200, zertifikate())
            if len(t) == 3 and t[0] == "zertifikate" and t[2] == "erneuern":
                c = DB["certs"][int(t[1])]; c["ende"] = JETZT() + timedelta(days=90); c["versuch"] = JETZT(); return self.senden(200, {"ok": True})
            if t == ["zugaenge"]: return self.senden(200, zugaenge())
            if t == ["abweichungen"]: return self.senden(200, [{"name": e["name"], "status": e["status"], "satz": (e["hinweise"] or ["—"])[0]} for e in (eintrag(n) for n in alle_namen()) if e["status"] not in ("ok", "geschuetzt")])
            if t == ["protokoll"]: return self.senden(200, sorted(DB["protokoll"], key=lambda x: x["zeit"], reverse=True)[: int((q.get("limit") or ["50"])[0])])
            if t == ["schnappschuesse"]: return self.senden(200, sorted(DB["schnapp"], key=lambda x: x["zeit"], reverse=True))
            if len(t) == 2 and t[0] == "pruefung":
                e = eintrag(t[1]); ok = e["erreichbar"]["http"] is not None
                return self.senden(200, [{"schritt": "dns-intern", "ok": e["quellen"]["technitium"]["vorhanden"], "detail": e["quellen"]["technitium"]["ip"] or "kein Eintrag in Technitium"},
                                         {"schritt": "http", "ok": ok, "detail": f'HTTP {e["erreichbar"]["http"]} in {e["erreichbar"]["ms"]} ms' if ok else "keine Antwort nach 5 s"},
                                         {"schritt": "tls", "ok": bool(e["zertifikat"]) and ok, "detail": f'noch {e["zertifikat"]["tage"]} Tage' if e["zertifikat"] else "kein Zertifikat"}])
            if t == ["vorschau"] and m == "POST": return self.senden(200, baue_vorschau(self.body()["aenderungen"]))
            if t == ["neuer-dienst", "vorschau"] and m == "POST":
                b = self.body(); n = b["name"].lower(); art = b.get("art", "intern")
                if art not in ("intern", "oeffentlich", "beides"): return self.fehler(400, "ungueltig", "art muss intern, oeffentlich oder beides sein")
                e = eintrag(n)["quellen"]; a, uebersprungen = [], []
                if art in ("intern", "beides"):
                    (uebersprungen.append("technitium: gibt es schon") if e["technitium"]["vorhanden"] else a.append({"op": "anlegen", "system": "technitium", "name": n, "daten": {"typ": "A", "ip": "198.51.100.215"}}))
                (uebersprungen.append("npm: gibt es schon") if e["npm"]["vorhanden"] else a.append({"op": "anlegen", "system": "npm", "name": n, "daten": {"schema": b["schema"], "ziel_host": b["ziel_host"], "ziel_port": b["ziel_port"], "zugriff": b["zugriff"], "zertifikat_id": b.get("zertifikat_id"), "ssl_erzwungen": True, "websocket": True}}))
                if art in ("oeffentlich", "beides"):
                    (uebersprungen.append("cloudflare: gibt es schon") if e["cloudflare"]["vorhanden"] else a.append({"op": "anlegen", "system": "cloudflare", "name": n, "daten": {"typ": "CNAME", "inhalt": "example.com", "ttl": 1, "proxied": False}}))
                if not a: return self.fehler(409, "existiert", f"{n} gibt es in allen gewünschten Systemen schon")
                v = baue_vorschau(a); v["uebersprungen"] = uebersprungen
                v["manuell"] = [x for x, an in (("Monitoring-Check anlegen", b.get("zabbix_check")), ("SSO-Client anlegen", b.get("keycloak_client"))) if an]
                return self.senden(200, v)
            if t == ["zertifikate", "vorschau"] and m == "POST":
                v, f = baue_zert_vorschau(self.body())
                return self.fehler(f[2], f[0], f[1]) if f else self.senden(200, v)
            if t == ["anwenden"] and m == "POST":
                b = self.body(); rec = DB["vorschauen"].get(b.get("vorschau_id"))
                if not rec: return self.fehler(404, "vorschau_unbekannt", "Diese Vorschau gibt es nicht mehr.")
                v = rec["v"]
                if any(s["bestaetigung_noetig"] for s in v["schritte"]):
                    soll = next((s["name"] for s in v["schritte"] if s["bestaetigung_noetig"]), "")
                    if b.get("bestaetigung") != soll: return self.fehler(400, "bestaetigung", "Der Name stimmt nicht.")
                snap = JETZT().strftime("s-%Y%m%d-%H%M%S"); DB["schnapp"].append({"id": snap, "zeit": JETZT().isoformat(), "system": v["schritte"][0]["system"], "grund": f'vor Anwenden {v["vorschau_id"]}', "groesse": 4096})
                ergebnis, res = "ok", []
                for s, a in zip(v["schritte"], rec["a"]):
                    if "fehler" in json.dumps(a.get("daten", {})) or a["name"].startswith("fehler"):
                        res.append({"nr": s["nr"], "ok": False, "pruefung": "Prüfung nach dem Schreiben schlug fehl, zurückgerollt"}); ergebnis = "zurueckgerollt"; break
                    res.append({"nr": s["nr"], "ok": True, "pruefung": "Auflösung und Antwort geprüft"})
                if ergebnis == "ok":
                    for a in rec["a"]:
                        schreibe(a)
                        if a["system"] != "npm-zertifikat": (DB["verwaltet"].add(a["name"]) if a["op"] == "anlegen" else DB["verwaltet"].discard(a["name"]) if a["op"] == "loeschen" else None)
                    for a in rec["a"]: DB["protokoll"].append({"id": len(DB["protokoll"]) + 1, "zeit": JETZT().isoformat(), "akteur": "admin", "aktion": {"anlegen": "anlegen", "aendern": "ändern", "loeschen": "löschen"}[a["op"]], "system": a["system"], "name": a["name"], "ergebnis": "ok", "schnappschuss": snap})
                return self.senden(200, {"ergebnis": ergebnis, "schritte": res, "schnappschuss": snap})
            if len(t) == 2 and t[0] == "zurueck" and m == "POST":
                return self.senden(200, baue_vorschau([{"op": "aendern", "system": "npm", "name": "api.example.com", "daten": {"zugriff": "offen"}}]))
            if t == ["export"] and m == "POST":
                snap = JETZT().strftime("s-%Y%m%d-%H%M%S"); DB["schnapp"].append({"id": snap, "zeit": JETZT().isoformat(), "system": "alle", "grund": "Export", "groesse": 49000}); return self.senden(200, {"id": snap})
            if t == ["einstellungen"]:
                if m == "PUT":
                    b = self.body()
                    if isinstance(b.get("schreiben"), bool): ZUSTAND["modus"] = "schreiben" if b["schreiben"] else "lesen"
                    DB["einst"].update({k: v for k, v in b.items() if k != "schreiben"})
                return self.senden(200, {**DB["einst"], "schreiben": ZUSTAND["modus"] == "schreiben"})
        except KeyError as e:
            return self.fehler(400, "eingabe", f"Angabe fehlt: {e}")
        return self.fehler(404, "nicht_gefunden", "Unbekannter Pfad.")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8780); ap.add_argument("--bind", default="127.0.0.1"); ap.add_argument("--modus", choices=("lesen", "schreiben"), default="lesen")
    a = ap.parse_args()
    zuruecksetzen(); ZUSTAND["modus"] = a.modus
    srv = ThreadingHTTPServer((a.bind, a.port), Handler)
    print(f"Mock läuft auf http://{a.bind}:{a.port}/  Modus: {a.modus}", flush=True)
    srv.serve_forever()


if __name__ == "__main__":
    main()
