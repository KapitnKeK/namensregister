"""HTTP-Schnittstelle nach API.md. Lesen ist immer erlaubt (mit Anmeldung), Schreiben nur im Modus „schreiben“."""
import datetime as dt
import json
import mimetypes
import os
import threading
import time
from concurrent.futures import ThreadPoolExecutor

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles

from . import VERSION, adapters as adapter_modul, db, modell, pruefung
from .adapters.basis import AdapterFehler
from .auth import COOKIE, Auth
from .config import Config
from .schreiben import Fehler, Schreiber, protokoll

CACHE_SEKUNDEN = 20
mimetypes.add_type("font/ttf", ".ttf")
mimetypes.add_type("font/woff2", ".woff2")
mimetypes.add_type("image/svg+xml", ".svg")


class Zustand:
    """Liest alle Systeme (mit kurzem Zwischenspeicher); ein ausgefallenes System lässt die anderen leben."""

    def __init__(self, cfg, con, adapter):
        self.cfg, self.con, self.adapter = cfg, con, adapter
        self._cache, self._zeit, self._lock = None, 0, threading.Lock()

    def _status(self, system, ok, meldung):
        self.con.execute("INSERT INTO adapter_status(system,ok,meldung,zuletzt) VALUES(?,?,?,?) ON CONFLICT(system) DO UPDATE SET "
                         "ok=excluded.ok, meldung=excluded.meldung, zuletzt=excluded.zuletzt",
                         (system, int(ok), meldung, dt.datetime.now(dt.timezone.utc).isoformat()))
        self.con.commit()

    def holen(self, neu=False):
        with self._lock:
            if self._cache and not neu and time.time() - self._zeit < CACHE_SEKUNDEN:
                return self._cache
            roh = {}
            for system in adapter_modul.ROLLEN:
                if system not in self.adapter:
                    roh[system] = None          # Rolle nicht eingerichtet
                    continue
                try:
                    roh[system] = self.adapter[system].lesen()
                    self._status(system, True, "ok")
                except AdapterFehler as e:
                    roh[system] = None
                    self._status(system, False, e.meldung)
            self._cache, self._zeit = roh, time.time()
            return roh

    def vergessen(self):
        self._cache = None


def pruef_dict(con):
    return {r["name"]: dict(r) for r in con.execute("SELECT * FROM pruefungen")}


def _secure(cfg, request):
    proto = request.headers.get("x-forwarded-proto") or request.url.scheme
    return cfg.sicheres_cookie and proto == "https"


def create_app(cfg=None, con=None, adapter=None):
    cfg = cfg or Config()
    con = con or db.connect(cfg.db)
    adapter = adapter if adapter is not None else adapter_modul.bauen(cfg)
    if "npm" in adapter:
        adapter.setdefault("npm-zertifikat", adapter_modul.NPMZertifikat(cfg, adapter["npm"]))
    zustand = Zustand(cfg, con, adapter)
    auth = Auth(cfg, con)
    schreiber = Schreiber(cfg, con, adapter)
    app = FastAPI(title="Namensregister", version=VERSION, docs_url=None, redoc_url=None, openapi_url=None)
    app.state.zustand, app.state.schreiber, app.state.cfg, app.state.con = zustand, schreiber, cfg, con

    @app.exception_handler(Fehler)
    def _fehler(_, e: Fehler):
        return JSONResponse({"fehler": e.kuerzel, "meldung": e.meldung}, status_code=e.status)

    @app.exception_handler(AdapterFehler)
    def _adapter(_, e: AdapterFehler):
        return JSONResponse({"fehler": e.kuerzel, "meldung": e.meldung}, status_code=502)

    @app.exception_handler(HTTPException)
    def _http(_, e: HTTPException):
        d = e.detail if isinstance(e.detail, dict) else {"fehler": "http", "meldung": str(e.detail)}
        if e.status_code == 401:                     # API.md: Fehler + Meldung + Anmelde-Hinweis
            d = {"fehler": "nicht_angemeldet", "meldung": "Bitte anmelden", "anmelden": "/anmelden", **d}
        return JSONResponse(d, status_code=e.status_code)

    def lesend(request: Request):
        return auth.pruefen(request, schreibend=False)[0]

    def schreibend(request: Request):
        return auth.pruefen(request, schreibend=True)[0]

    @app.get("/gesund")
    def gesund():
        return {"ok": True, "version": VERSION}

    # ---------- Anmeldung
    @app.get("/anmelden")
    def anmelden(request: Request, danach: str = "/"):
        url, sid = auth.anmelde_url(request, danach if danach.startswith("/") else "/")
        r = RedirectResponse(url, status_code=302)
        r.set_cookie(COOKIE, sid, httponly=True, samesite="lax", secure=_secure(cfg, request), max_age=cfg.sitzung_stunden * 3600)
        return r

    @app.get("/anmelden/rueck")
    def rueck(request: Request, code: str = "", state: str = ""):
        sid, danach = auth.abschliessen(request, code, state)
        r = RedirectResponse(danach, status_code=302)
        r.set_cookie(COOKIE, sid, httponly=True, samesite="lax", secure=_secure(cfg, request), max_age=cfg.sitzung_stunden * 3600)
        return r

    @app.get("/abmelden")
    def abmelden(request: Request):
        auth.abmelden(request.cookies.get(COOKIE))
        r = RedirectResponse("/", status_code=302)
        r.delete_cookie(COOKIE)
        return r

    # ---------- Lesen
    @app.get("/api/ich")
    def ich(request: Request):
        nutzer, csrf = auth.pruefen(request, schreibend=False)
        st = {r["system"]: r for r in con.execute("SELECT * FROM adapter_status")}
        return {"name": nutzer, "modus": "schreiben" if schreiber.an() else "lesen", "csrf": csrf, "version": VERSION, "titel": cfg.titel_zusatz,
                "adapter": [{"system": s, "ok": bool(st[s]["ok"]) if s in st else None,
                             "meldung": st[s]["meldung"] if s in st else "noch nicht geprüft",
                             "zuletzt": st[s]["zuletzt"] if s in st else None} for s in adapter_modul.ROLLEN if s in adapter]}

    def alle_eintraege(neu=False):
        z = zustand.holen(neu)
        verw = {r["name"]: bool(r["wert"]) for r in con.execute("SELECT * FROM verwaltet")}
        liste = modell.zusammenfuehren(z["cloudflare"], z["technitium"], z["npm"], z["keycloak"], pruef_dict(con), verw, cfg)
        for e in liste:
            e["schutzgrund"] = schreiber.schutzgrund(e["name"]) or ("Mail-/Dienst-Eintrag" if e["art"] == "geschuetzt" else None)
        return liste

    @app.get("/api/eintraege")
    def eintraege(art: str = "", status: str = "", suche: str = "", system: str = "", _=Depends(lesend)):
        out = alle_eintraege()
        if art:
            out = [e for e in out if e["art"] == art]
        if status:
            out = [e for e in out if e["status"] == status]
        if suche:
            out = [e for e in out if suche.lower() in e["name"]]
        if system:
            key = {"cloudflare": "cloudflare", "technitium": "technitium", "npm": "npm"}.get(system)
            out = [e for e in out if key and e["quellen"][key]["vorhanden"]]
        return out

    @app.get("/api/eintraege/{name}")
    def eintrag(name: str, _=Depends(lesend)):
        name = name.lower()
        e = next((x for x in alle_eintraege() if x["name"] == name), None)
        if not e:
            raise Fehler(404, "unbekannt", f"Name {name} nicht gefunden")
        z = zustand.holen()
        e["verlauf"] = [{"zeit": r["zeit"], "akteur": r["akteur"], "aktion": f"{r['aktion']} ({r['system'] or '-'}) {r['ergebnis']}"}
                        for r in con.execute("SELECT * FROM protokoll WHERE name LIKE ? ORDER BY id DESC LIMIT 30", (f"%{name}%",))]
        e["roh"] = {"cloudflare": [r for rs in (z["cloudflare"] or {}).values() for r in rs if r["name"].lower() == name],
                    "technitium": {s: [r for r in rs if r["name"].lower() == name] for s, rs in (z["technitium"] or {}).items()},
                    "npm": next(({k: v for k, v in h.items() if k not in ("owner", "access_list", "certificate")}
                                 for h in (z["npm"] or {}).get("hosts", []) if name in h["domain_names"]), None)}
        return e

    @app.get("/api/zonen")
    def zonen(_=Depends(lesend)):
        z = zustand.holen()
        out = []
        for zone, rs in (z["cloudflare"] or {}).items():
            out.append({"system": "cloudflare", "name": zone, "typ": "Primary", "eintraege": len(rs), "status": "ok"})
        for srv, rs in (z["technitium"] or {}).items():
            je = {}
            for r in rs:
                je.setdefault((r["zone"], r["zone_typ"]), 0)
                je[(r["zone"], r["zone_typ"])] += 1
            prim = getattr(cfg, "tn_primaer", "") or next(iter(cfg.tn), "")
            for (zn, typ), n in sorted(je.items()):
                ser = next((r.get("serien") or {} for r in rs if r["zone"] == zn), {})
                lag = ser.get(prim) is not None and ser.get(srv) is not None and srv != prim and ser[srv] < ser[prim]
                out.append({"system": "technitium", "server": srv, "name": zn, "typ": typ, "eintraege": n, "serie": ser.get(srv),
                            "status": "uebertragung" if lag else "ok"})
        return out

    @app.get("/api/zertifikate")
    def zertifikate(_=Depends(lesend)):
        npm = zustand.holen()["npm"]
        if npm is None:
            raise AdapterFehler("NPMplus nicht erreichbar", "npm_aus")
        verw = {}
        for h in npm["hosts"]:
            if h.get("certificate_id"):
                verw.setdefault(h["certificate_id"], []).extend(h["domain_names"])
        out = []
        for c in npm["zertifikate"]:
            info = modell.zertifikat_info(c)
            out.append({"id": c["id"], "name": c.get("nice_name") or info["name"], "anbieter": c.get("provider"),
                        "herausgeber": "Let's Encrypt" if c.get("provider") == "letsencrypt" else c.get("provider"),
                        "domains": c.get("domain_names", []), "gueltig_bis": info["gueltig_bis"], "tage": info["tage"],
                        "verwendet_von": sorted(verw.get(c["id"], [])),
                        "erneuerung": "ACME/DNS-Challenge" if (c.get("meta") or {}).get("dns_challenge") else "ACME",
                        "letzter_versuch": None})
        return out

    @app.get("/api/zugaenge")
    def zugaenge(_=Depends(lesend)):
        """Inventar der API-Zugänge: nur Rechte, Geltungsbereich, Ablauf und ein Verweis, wo das Secret liegt (nie Werte)."""
        out = []
        jetzt_iso = lambda: dt.datetime.now(dt.timezone.utc).isoformat()   # noqa: E731

        def tresor(rolle, standard):
            return cfg.tresor.get(rolle, standard)

        if "cloudflare" in adapter:
            konto = os.environ.get("CF_KONTO_ID", "")
            try:
                info = adapter["cloudflare"].token_info(konto) if konto else {}
                zonen = adapter["cloudflare"].zonen()
                out.append({"name": "Cloudflare API-Token", "system": "cloudflare",
                            "rechte": ["DNS lesen/schreiben", "Zone lesen", "Zone schreiben"] if zonen else [],
                            "geltungsbereich": f"{len(zonen)} Zonen: " + ", ".join(zonen),
                            "ablauf": info.get("expires_on"), "zuletzt_geprueft": jetzt_iso(),
                            "ok": info.get("status", "active" if zonen else "?") == "active",
                            "tresor": tresor("cloudflare", "Umgebungsvariable CF_TOKEN"),
                            "hinweis": None if info.get("expires_on") else "Kein Ablaufdatum gesetzt"})
            except AdapterFehler as e:
                out.append({"name": "Cloudflare API-Token", "system": "cloudflare", "rechte": [], "geltungsbereich": "?", "ablauf": None,
                            "zuletzt_geprueft": None, "ok": False, "tresor": tresor("cloudflare", "Umgebungsvariable CF_TOKEN"), "hinweis": e.meldung})
        if "technitium" in adapter:
            for srv in cfg.tn:
                try:
                    s = adapter["technitium"].sitzung(srv)
                    out.append({"name": f"Technitium {srv} API-Token", "system": "technitium", "rechte": [s.get("username", "?")],
                                "geltungsbereich": f"Server {srv}", "ablauf": None, "ok": True, "zuletzt_geprueft": jetzt_iso(),
                                "tresor": tresor("technitium", "Umgebungsvariable TN_TOKEN_<ID>"),
                                "hinweis": "Kein Ablaufdatum (Technitium-Token laufen nicht ab)"})
                except AdapterFehler as e:
                    out.append({"name": f"Technitium {srv} API-Token", "system": "technitium", "rechte": [], "geltungsbereich": f"Server {srv}",
                                "ablauf": None, "ok": False, "zuletzt_geprueft": None,
                                "tresor": tresor("technitium", "Umgebungsvariable TN_TOKEN_<ID>"), "hinweis": e.meldung})
        if "npm" in adapter:
            try:
                me = adapter["npm"].ich()
                out.append({"name": "NPMplus Benutzer (App)", "system": "npm", "rechte": me.get("roles", []),
                            "geltungsbereich": "alle Hosts", "ablauf": None, "ok": True, "zuletzt_geprueft": jetzt_iso(),
                            "tresor": tresor("npm", "Zugangsdaten des NPM-App-Benutzers in der Umgebung des Dienstes"),
                            "hinweis": "Administrator-Rolle; NPMplus kennt keine feineren Rechte"})
            except AdapterFehler as e:
                out.append({"name": "NPMplus Benutzer (App)", "system": "npm", "rechte": [], "geltungsbereich": "?", "ablauf": None,
                            "ok": False, "zuletzt_geprueft": None, "tresor": tresor("npm", "Zugangsdaten des NPM-App-Benutzers in der Umgebung des Dienstes"),
                            "hinweis": e.meldung})
        if "keycloak" in adapter:
            try:
                adapter["keycloak"].lesen()
                out.append({"name": "SSO-Dienstkonto (Keycloak)", "system": "keycloak", "rechte": ["view-clients"],
                            "geltungsbereich": cfg.kc_intern.rsplit("/realms/", 1)[-1] and "Realm " + cfg.kc_intern.rsplit("/realms/", 1)[-1],
                            "ablauf": None, "ok": True, "zuletzt_geprueft": jetzt_iso(),
                            "tresor": tresor("keycloak", "Umgebungsvariable KC_SECRET"), "hinweis": None})
            except AdapterFehler as e:
                out.append({"name": "SSO-Dienstkonto (Keycloak)", "system": "keycloak", "rechte": [], "geltungsbereich": "?", "ablauf": None,
                            "ok": False, "zuletzt_geprueft": None, "tresor": tresor("keycloak", "Umgebungsvariable KC_SECRET"), "hinweis": e.meldung})
        return out

    @app.get("/api/abweichungen")
    def abweichungen(_=Depends(lesend)):
        return [{"name": e["name"], "status": e["status"], "satz": "; ".join(e["hinweise"]) or e["status"], "hinweise": e["hinweise"]} for e in alle_eintraege()
                if e["status"] not in ("ok", "geschuetzt")]

    @app.get("/api/protokoll")
    def protokoll_lesen(limit: int = 100, name: str = "", _=Depends(lesend)):
        q, p = "SELECT * FROM protokoll", []
        if name:
            q += " WHERE name LIKE ?"
            p.append(f"%{name}%")
        q += " ORDER BY id DESC LIMIT ?"
        p.append(min(max(limit, 1), 500))
        return [{"id": r["id"], "zeit": r["zeit"], "akteur": r["akteur"], "aktion": r["aktion"], "system": r["system"], "name": r["name"],
                 "ergebnis": r["ergebnis"], "schnappschuss": r["schnappschuss"]} for r in con.execute(q, p)]

    @app.get("/api/schnappschuesse")
    def schnappschuesse(_=Depends(lesend)):
        return [{"id": r["id"], "zeit": r["zeit"], "system": r["system"], "grund": r["grund"], "groesse": r["groesse"]}
                for r in con.execute("SELECT id,zeit,system,grund,groesse FROM schnappschuesse ORDER BY zeit DESC LIMIT 200")]

    @app.get("/api/schnappschuesse/{sid}")
    def schnappschuss(sid: str, _=Depends(lesend)):
        r = con.execute("SELECT * FROM schnappschuesse WHERE id=?", (sid,)).fetchone()
        if not r:
            raise Fehler(404, "unbekannt", "Schnappschuss nicht gefunden")
        return {"id": r["id"], "zeit": r["zeit"], "system": r["system"], "grund": r["grund"], "inhalt": json.loads(r["inhalt"])}

    @app.get("/api/pruefung/{name}")
    def pruefen(name: str, _=Depends(lesend)):
        name = name.lower()
        erg = pruefung.pruefe(name, cfg.dns_pruef, cfg.tn_ziel_ip)
        speichere_pruefung(con, name, erg)
        return pruefung.schritte(name, erg, cfg.tn_ziel_ip)

    # ---------- Ändern
    def modus_pruefen():
        if not schreiber.an():
            raise Fehler(403, "schreiben_aus", "Schreiben ist ausgeschaltet (Einstellungen)")

    @app.post("/api/vorschau")
    def vorschau(body: dict, nutzer=Depends(schreibend)):
        modus_pruefen()
        return schreiber.vorschau(body.get("aenderungen", []), nutzer)

    @app.post("/api/neuer-dienst/vorschau")
    def neuer_dienst(body: dict, nutzer=Depends(schreibend)):
        modus_pruefen()
        try:
            return schreiber.neuer_dienst(body, nutzer)
        except KeyError as e:
            raise Fehler(400, "daten_fehlen", f"Feld fehlt: {e}")

    @app.post("/api/anwenden")
    def anwenden(body: dict, nutzer=Depends(schreibend)):
        r = schreiber.anwenden(body.get("vorschau_id", ""), body.get("bestaetigung"), nutzer)
        zustand.vergessen()
        return r

    @app.post("/api/zurueck/{sid}")
    def zurueck(sid: str, nutzer=Depends(schreibend)):
        modus_pruefen()
        return schreiber.zurueck(sid, nutzer)

    @app.post("/api/zertifikate/vorschau")
    def zertifikat_vorschau(body: dict, nutzer=Depends(schreibend)):
        modus_pruefen()
        return schreiber.zertifikat_vorschau(body, nutzer)

    @app.post("/api/zertifikate/{zid}/erneuern")
    def erneuern(zid: int, nutzer=Depends(schreibend)):
        modus_pruefen()
        try:
            adapter["npm"].erneuern(zid)
            protokoll(con, nutzer, "zertifikat-erneuern", "ok", "npm", str(zid))
        except AdapterFehler as e:
            protokoll(con, nutzer, "zertifikat-erneuern", "fehler", "npm", str(zid), {"fehler": e.meldung})
            raise
        zustand.vergessen()
        return {"ergebnis": "angestossen"}

    @app.post("/api/eintraege/{name}/verwaltet")
    def verwaltet(name: str, body: dict, nutzer=Depends(schreibend)):
        """Veraltet: Alle Namen sind bearbeitbar. Bleibt aus Kompatibilitätsgründen, ändert nichts."""
        return {"name": name.lower(), "verwaltet": True}

    @app.post("/api/export")
    def export(nutzer=Depends(schreibend)):
        ids = schreiber.export_alle(nutzer)
        return {"schnappschuesse": [{"id": i, "system": i.split("-")[3]} for i in ids]}

    @app.get("/api/einstellungen")
    def einstellungen(_=Depends(lesend)):
        return {"darstellung": db.einstellung(con, "darstellung", "system"), "pruefintervall_min": db.einstellung(con, "pruefintervall_min", cfg.pruef_min),
                "zertifikat_warnung_tage": db.einstellung(con, "zertifikat_warnung_tage", 14), "schreiben": schreiber.an()}

    @app.put("/api/einstellungen")
    def einstellungen_setzen(body: dict, nutzer=Depends(schreibend)):
        if isinstance(body.get("schreiben"), bool) and body["schreiben"] != schreiber.an():
            db.setze_einstellung(con, "schreiben", body["schreiben"])
            protokoll(con, nutzer, "schreiben-an" if body["schreiben"] else "schreiben-aus", "ok")
        if body.get("darstellung") in ("system", "hell", "dunkel"):
            db.setze_einstellung(con, "darstellung", body["darstellung"])
        for k, lo, hi in (("pruefintervall_min", 1, 1440), ("zertifikat_warnung_tage", 1, 90)):
            if isinstance(body.get(k), int) and lo <= body[k] <= hi:
                db.setze_einstellung(con, k, body[k])
        return einstellungen()

    # ---------- Hintergrund-Prüfung und Oberfläche
    if cfg.hintergrund:
        threading.Thread(target=hintergrund, args=(cfg, con, zustand), daemon=True).start()
    if cfg.web_ordner and os.path.isdir(cfg.web_ordner):
        if not os.path.exists(os.path.join(cfg.web_ordner, "index.html")):
            @app.get("/")
            def platzhalter():
                return JSONResponse({"dienst": "DNS-Master", "hinweis": "Die Oberfläche ist noch nicht eingespielt.", "version": VERSION})
        app.mount("/", StaticFiles(directory=cfg.web_ordner, html=True), name="web")
    return app


def speichere_pruefung(con, name, erg):
    con.execute("INSERT INTO pruefungen(name,zeit,http,ms,tls_tage,dns_intern,detail) VALUES(?,?,?,?,?,?,?) ON CONFLICT(name) DO UPDATE SET "
                "zeit=excluded.zeit,http=excluded.http,ms=excluded.ms,tls_tage=excluded.tls_tage,dns_intern=excluded.dns_intern,detail=excluded.detail",
                (name, dt.datetime.now(dt.timezone.utc).isoformat(), erg["http"], erg["ms"], erg["tls_tage"],
                 ",".join(erg["dns_intern"] or []), None))
    con.commit()


def hintergrund(cfg, con, zustand):
    time.sleep(8)
    while True:
        try:
            npm = zustand.holen()["npm"]
            namen = sorted({n for h in (npm or {}).get("hosts", []) for n in h["domain_names"]})
            with ThreadPoolExecutor(max_workers=6) as ex:
                for name, erg in zip(namen, ex.map(lambda n: pruefung.pruefe(n, cfg.dns_pruef, cfg.tn_ziel_ip), namen)):
                    speichere_pruefung(con, name, erg)
        except Exception:      # Hintergrund darf nie sterben
            pass
        time.sleep(max(1, db.einstellung(con, "pruefintervall_min", cfg.pruef_min)) * 60)
