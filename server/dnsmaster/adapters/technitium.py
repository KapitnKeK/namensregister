"""Technitium DNS (ein oder mehrere Server, Rolle „interner DNS“).

Lesen kennt beides: Sammelzonen (ein Eintrag je Name in einer Zone `example.com`) und Einzelzonen (eine Zone je Name).
Neue Namen werden als Eintrag in der **längsten passenden vorhandenen Zone** angelegt, bestehende Einzelzonen werden
an Ort und Stelle geändert. Geschrieben wird auf **allen konfigurierten Servern**, danach wird verglichen.
Solange keine Zonenübertragung eingerichtet ist, sind alle Server Primär und müssen identisch bleiben.
"""
import httpx

from .basis import AdapterFehler, pin_pruefen, schritt

UNTERSTUETZT = {"A", "AAAA", "CNAME"}


class Technitium:
    system = "technitium"

    def __init__(self, cfg, clients=None):
        self.cfg = cfg
        self.clients = clients or {}
        self.server = tuple(cfg.tn)               # Reihenfolge wie in der Konfiguration; der erste ist der „führende“

    def _call(self, srv, pfad, **params):
        c = self.cfg.tn[srv]
        if not c["token"]:
            raise AdapterFehler(f"Kein Token für Technitium-Server {srv}", "token_fehlt")
        if srv not in self.clients:
            pin_pruefen(c["url"], c["pin"])
        cl = self.clients.get(srv) or httpx.Client(verify=False, timeout=20)
        try:
            r = cl.get(c["url"] + "/api/" + pfad, params={"token": c["token"], **params})
            d = r.json()
        except (httpx.HTTPError, ValueError) as e:
            raise AdapterFehler(f"Technitium-Server {srv} nicht erreichbar: {type(e).__name__}", "technitium_aus")
        if d.get("status") != "ok":
            raise AdapterFehler(f"Technitium-Server {srv}: {d.get('errorMessage') or d.get('status')}", "technitium_fehler")
        return d.get("response", {})

    # ---- Lesen
    def zonen(self, srv=None):
        srv = srv or self.server[0]
        return [{"name": z["name"], "typ": z.get("type"), "intern": z.get("internal", False), "aus": z.get("disabled", False)}
                for z in self._call(srv, "zones/list")["zones"]]

    @staticmethod
    def _norm(r, zone, zone_typ):
        rd = r.get("rData", {})
        inhalt = rd.get("ipAddress") or rd.get("cname") or rd.get("text") or str(rd)
        return {"name": r["name"], "typ": r["type"], "inhalt": inhalt, "ttl": r.get("ttl"), "zone": zone, "zone_typ": zone_typ}

    def lesen_server(self, srv):
        out = []
        for z in self.zonen(srv):
            if z["intern"]:
                continue
            d = self._call(srv, "zones/records/get", domain=z["name"], zone=z["name"], listZone="true")
            for r in d.get("records", []):
                if r["type"] in UNTERSTUETZT:
                    out.append(self._norm(r, z["name"], z["typ"]))
        return out

    def lesen(self):
        return {s: self.lesen_server(s) for s in self.server}

    def gesund(self):
        for s in self.server:
            self.zonen(s)
        return True, "alle Server antworten"

    def _zone_fuer(self, srv, name):
        namen = [z["name"] for z in self.zonen(srv) if not z["intern"]]
        passend = [z for z in namen if name == z or name.endswith("." + z)]
        if not passend:
            raise AdapterFehler(f"Keine Zone für {name} auf Server {srv}", "zone_unbekannt")
        return max(passend, key=len)

    def _eintrag(self, srv, name, typ=None):
        zone = self._zone_fuer(srv, name)
        d = self._call(srv, "zones/records/get", domain=name, zone=zone)
        rs = [self._norm(r, zone, None) for r in d.get("records", []) if r["name"].lower() == name.lower() and r["type"] in UNTERSTUETZT]
        if typ:
            rs = [r for r in rs if r["typ"] == typ]
        return zone, rs

    # ---- Planen
    def planen(self, op, name, daten):
        daten = daten or {}
        typ = daten.get("typ", "A")
        stand = {}
        for s in self.server:
            zone, rs = self._eintrag(s, name, typ if op == "anlegen" else None)
            stand[s] = (zone, rs[0] if rs else None)
        vor = {s: stand[s][1] for s in self.server}
        fuehrend = self.server[0]
        if op == "anlegen" and any(vor.values()):
            raise AdapterFehler(f"{name} gibt es in Technitium schon", "existiert")
        if op in ("aendern", "loeschen") and not all(vor.values()):
            raise AdapterFehler(f"{name} fehlt auf mindestens einem Technitium-Server", "nicht_gefunden")
        nach = None
        if op in ("anlegen", "aendern"):
            nach = {"typ": typ, "name": name, "inhalt": daten.get("ip") or daten.get("inhalt"), "ttl": daten.get("ttl", 300)}
        einzelzone = stand[fuehrend][0] == name
        risiko = "mittel" if op == "loeschen" else "niedrig"
        warn = "Löscht die ganze Einzelzone" if (op == "loeschen" and einzelzone) else None
        s = schritt(self.system, op, name, vor[fuehrend], nach, risiko, warn,
                    zonen={k: stand[k][0] for k in self.server}, einzelzone=einzelzone,
                    unterschied=len({(v or {}).get("inhalt") for v in vor.values()}) > 1)
        s["bestaetigung_noetig"] = op == "loeschen"
        return [s]

    # ---- Anwenden
    def anwenden(self, st):
        n, op = st["nachher"], st["op"]
        for srv in self.server:
            zone = st["details"]["zonen"][srv]
            if op in ("anlegen", "aendern"):
                p = {"domain": st["name"], "zone": zone, "type": n["typ"], "ttl": n["ttl"], "overwrite": "true"}
                if n["typ"] == "CNAME":
                    p["cname"] = n["inhalt"]
                else:
                    p["ipAddress"] = n["inhalt"]
                self._call(srv, "zones/records/add", **p)
            else:
                v = st["vorher"]
                if st["details"]["einzelzone"]:
                    self._call(srv, "zones/delete", zone=zone)
                else:
                    p = {"domain": st["name"], "zone": zone, "type": v["typ"]}
                    p["cname" if v["typ"] == "CNAME" else "ipAddress"] = v["inhalt"]
                    self._call(srv, "zones/records/delete", **p)

    def pruefen(self, st):
        n = st["nachher"]
        sicht = {}
        for srv in self.server:
            try:
                _, rs = self._eintrag(srv, st["name"])
            except AdapterFehler:
                rs = []
            sicht[srv] = [(r["typ"], r["inhalt"]) for r in rs]
        if st["op"] == "loeschen":
            ok = not any(sicht.values())
            return ok, "Eintrag auf allen Servern entfernt" if ok else "Eintrag noch vorhanden"
        f = sicht[self.server[0]]
        gleich = all(v == f for v in sicht.values())
        ok = gleich and (n["typ"], n["inhalt"]) in f
        return ok, "Alle Server liefern dasselbe" if ok else "Server weichen ab oder Wert fehlt"

    # ---- Schnappschuss und Rückspielen
    def exportieren(self, namen=None):
        alle = self.lesen()
        if namen is None:
            return {"betroffen": None, "daten": alle}
        n = set(namen)
        return {"betroffen": sorted(n), "daten": {s: [r for r in rs if r["name"] in n] for s, rs in alle.items()}}

    def rueckschritte(self, snap):
        jetzt = self.lesen()
        gesichert = {(r["name"], r["typ"]): r for r in snap["daten"].get(self.server[0], [])}
        namen = set(snap["betroffen"]) if snap["betroffen"] is not None else {k[0] for k in gesichert}
        aktuell = {(r["name"], r["typ"]): r for r in jetzt[self.server[0]] if r["name"] in namen}
        out = []
        for k, r in gesichert.items():
            a = aktuell.get(k)
            nach = {"typ": r["typ"], "name": r["name"], "inhalt": r["inhalt"], "ttl": r["ttl"] or 300}
            try:
                if a is None:
                    out += self.planen("anlegen", r["name"], nach)
                elif a["inhalt"] != r["inhalt"]:
                    out += self.planen("aendern", r["name"], nach)
            except AdapterFehler:
                continue
        for k, a in aktuell.items():
            if k not in gesichert:
                try:
                    out += self.planen("loeschen", a["name"], None)
                except AdapterFehler:
                    continue
        return out

    def sitzung(self, srv=None):
        srv = srv or self.server[0]
        return self._call(srv, "user/session/get")
