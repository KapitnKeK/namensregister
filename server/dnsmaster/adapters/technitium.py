"""Technitium DNS im Zonenmodell (ein Primärserver, beliebig viele Sekundärserver).

- **Der Primärserver ist die Wahrheit.** Geschrieben wird nur dort: ein Name ist ein Eintrag (A, AAAA, CNAME) in seiner Zone,
  Anlegen, Ändern und Löschen heißt Eintrag hinzufügen, ersetzen oder entfernen.
- **Sekundärserver** holen die Zonen per Zonenübertragung (der Primärserver benachrichtigt sie). Sie werden nur gelesen und
  verglichen. Die Zonen-Seriennummern (SOA) unterscheiden „Übertragung läuft noch“ (Serie Sekundär < Serie Primär) von
  „weicht wirklich ab“ (gleiche Serie, anderer Inhalt). Ein Schreibzugriff auf einen Sekundärserver wird technisch verweigert.
- Es werden **nie** Zonen angelegt oder gelöscht. Ein Name ohne passende Zone auf dem Primärserver wird abgelehnt.
- Welche Zonen angefasst werden, steht in der Konfiguration (`zonen`); ohne Angabe alle nicht-internen Zonen des Primärservers.

Einrichtung der Zonenübertragung (einmalig, in Technitium): Zone auf dem Primärserver mit `zoneTransfer=UseSpecifiedNetworkACL` und
`notify=SpecifiedNameServers` auf die Sekundäradressen einstellen, auf dem Sekundärserver eine Zone vom Typ „Secondary“ mit dem Primär
als Quelle anlegen. Siehe docs/ADAPTER.md.
"""
import ipaddress
import re
import time

import httpx

from .basis import AdapterFehler, pin_pruefen, schritt

UNTERSTUETZT = {"A", "AAAA", "CNAME"}
NAME_RE = re.compile(r"[a-z0-9]([a-z0-9-]*[a-z0-9])?(\.[a-z0-9]([a-z0-9-]*[a-z0-9])?)+")
# Aufrufe, die Zoneninhalt oder Zonen verändern: nur auf dem Primärserver erlaubt (zones/resync stößt nur die Übertragung an)
SCHREIBEND = ("zones/records/add", "zones/records/delete", "zones/records/update", "zones/create", "zones/delete", "zones/options/set")


class Technitium:
    system = "technitium"

    def __init__(self, cfg, clients=None, schlafen=time.sleep):
        self.cfg = cfg
        self.clients = clients or {}
        self.schlafen = schlafen
        ids = list(cfg.tn)
        wunsch = getattr(cfg, "tn_primaer", "")
        self.primaer = wunsch if wunsch in cfg.tn else (ids[0] if ids else "")
        self.sekundaer = tuple(i for i in ids if i != self.primaer)
        self.server = (self.primaer,) + self.sekundaer                  # Primär zuerst
        self.zonen_erlaubt = {z.lower() for z in (getattr(cfg, "tn_zonen", None) or [])}

    def _call(self, srv, pfad, **params):
        if pfad in SCHREIBEND and srv != self.primaer:
            raise AdapterFehler(f"Schreiben auf dem Sekundärserver {srv} ist nicht erlaubt", "technitium_sekundaer")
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
    def _sichtbar(self, z):
        return not z.get("internal") and (not self.zonen_erlaubt or z["name"].lower() in self.zonen_erlaubt)

    def zonen(self, srv=None):
        srv = srv or self.primaer
        return [{"name": z["name"], "typ": z.get("type"), "intern": not self._sichtbar(z), "aus": z.get("disabled", False),
                 "serie": z.get("soaSerial"), "abgelaufen": z.get("isExpired"), "sync_fehler": z.get("syncFailed")}
                for z in self._call(srv, "zones/list")["zones"]]

    def serien(self):
        """{server: {zone: serie}} — damit „Übertragung läuft“ von „weicht ab“ unterscheidbar ist."""
        return {s: {z["name"]: z["serie"] for z in self.zonen(s) if not z["intern"]} for s in self.server}

    @staticmethod
    def _norm(r, zone, zone_typ, serien=None, server=()):
        rd = r.get("rData", {})
        inhalt = rd.get("ipAddress") or rd.get("cname") or rd.get("text") or str(rd)
        out = {"name": r["name"], "typ": r["type"], "inhalt": inhalt, "ttl": r.get("ttl"), "zone": zone, "zone_typ": zone_typ}
        if serien is not None:
            out["serien"] = {s: serien.get(s, {}).get(zone) for s in server}
        return out

    def lesen_server(self, srv, serien=None):
        out = []
        for z in self.zonen(srv):
            if z["intern"]:
                continue
            d = self._call(srv, "zones/records/get", domain=z["name"], zone=z["name"], listZone="true")
            for r in d.get("records", []):
                if r["type"] in UNTERSTUETZT:
                    out.append(self._norm(r, z["name"], z["typ"], serien, self.server))
        return out

    def lesen(self):
        serien = self.serien()
        return {s: self.lesen_server(s, serien) for s in self.server}

    def hinterher(self, serien=None):
        """{server: [zonen]}: Sekundärserver, deren Zonenserie kleiner ist als die des Primärservers (Übertragung läuft noch)."""
        sr = serien or self.serien()
        out = {}
        for s in self.sekundaer:
            z = [n for n, ser in sr[self.primaer].items() if sr[s].get(n) is not None and ser is not None and sr[s][n] < ser]
            if z:
                out[s] = z
        return out

    def gesund(self):
        sr = self.serien()
        txt = "alle Server antworten"
        h = self.hinterher(sr)
        if h:
            txt += "; Zonenübertragung läuft noch (" + ", ".join(f"{s}: {', '.join(z)}" for s, z in h.items()) + ")"
        return True, txt

    def _zone_fuer(self, name, srv=None):
        """Längste passende Zone auf dem Server. Ohne passende Zone wird abgelehnt (es werden keine Zonen angelegt)."""
        srv = srv or self.primaer
        zs = {z["name"]: z for z in self.zonen(srv) if not z["intern"]}
        passend = [z for z in zs if name == z or name.endswith("." + z)]
        if not passend:
            raise AdapterFehler(f"Für {name} gibt es auf {srv} keine Zone (angelegt wird keine)", "zone_unbekannt")
        zone = max(passend, key=len)
        if srv == self.primaer and zs[zone]["typ"] != "Primary":
            raise AdapterFehler(f"Die Zone {zone} ist auf {srv} nicht Primär", "technitium_fehler")
        return zone

    def _eintrag(self, srv, name, typ=None, zone=None):
        zone = zone or self._zone_fuer(name, srv)
        d = self._call(srv, "zones/records/get", domain=name, zone=zone)
        rs = [self._norm(r, zone, None) for r in d.get("records", []) if r["name"].lower() == name.lower() and r["type"] in UNTERSTUETZT]
        if typ:
            rs = [r for r in rs if r["typ"] == typ]
        return zone, rs

    @staticmethod
    def _pruefe_daten(name, nach):
        if not NAME_RE.fullmatch(name):
            raise AdapterFehler(f"„{name}“ ist kein gültiger Name", "ungueltig")
        if nach["typ"] not in UNTERSTUETZT:
            raise AdapterFehler("Typ muss A, AAAA oder CNAME sein", "ungueltig")
        wert = str(nach["inhalt"] or "")
        try:
            if nach["typ"] == "A":
                ipaddress.IPv4Address(wert)
            elif nach["typ"] == "AAAA":
                ipaddress.IPv6Address(wert)
            elif not NAME_RE.fullmatch(wert.rstrip(".").lower()):
                raise ValueError
        except ValueError:
            raise AdapterFehler(f"„{wert}“ passt nicht zum Typ {nach['typ']}", "ungueltig")
        if not isinstance(nach["ttl"], int) or not 1 <= nach["ttl"] <= 86400:
            raise AdapterFehler("TTL muss zwischen 1 und 86400 Sekunden liegen", "ungueltig")

    # ---- Planen (nur gegen den Primärserver; die Sekundärserver folgen per Zonenübertragung)
    def planen(self, op, name, daten):
        daten = daten or {}
        name = name.lower()
        typ = daten.get("typ", "A")
        zone = self._zone_fuer(name)
        _, vorh = self._eintrag(self.primaer, name, typ if op == "anlegen" else None, zone)
        vor = vorh[0] if vorh else None
        if op == "anlegen" and vor:
            raise AdapterFehler(f"{name} gibt es in Technitium schon", "existiert")
        if op in ("aendern", "loeschen") and not vor:
            raise AdapterFehler(f"{name} gibt es auf dem Primärserver {self.primaer} nicht", "nicht_gefunden")
        nach = None
        if op in ("anlegen", "aendern"):
            nach = {"typ": typ, "name": name, "inhalt": daten.get("ip") or daten.get("inhalt"), "ttl": daten.get("ttl", 300)}
            self._pruefe_daten(name, nach)
        s = schritt(self.system, op, name, vor, nach, "mittel" if op == "loeschen" else "niedrig", None, zone=zone, server=self.primaer)
        s["bestaetigung_noetig"] = op == "loeschen"
        return [s]

    # ---- Anwenden: nur auf dem Primärserver
    def anwenden(self, st):
        n, op, zone = st["nachher"], st["op"], st["details"]["zone"]
        if op in ("anlegen", "aendern"):
            p = {"domain": st["name"], "zone": zone, "type": n["typ"], "ttl": n["ttl"], "overwrite": "true"}
            p["cname" if n["typ"] == "CNAME" else "ipAddress"] = n["inhalt"]
            self._call(self.primaer, "zones/records/add", **p)
        else:
            v = st["vorher"]
            p = {"domain": st["name"], "zone": zone, "type": v["typ"]}
            p["cname" if v["typ"] == "CNAME" else "ipAddress"] = v["inhalt"]
            self._call(self.primaer, "zones/records/delete", **p)

    def _passt(self, srv, st):
        try:
            _, rs = self._eintrag(srv, st["name"], zone=st["details"]["zone"])
        except AdapterFehler:
            rs = []
        if st["op"] == "loeschen":
            return not [r for r in rs if r["typ"] == st["vorher"]["typ"]]
        n = st["nachher"]
        return any(r["typ"] == n["typ"] and r["inhalt"] == n["inhalt"] for r in rs)

    def pruefen(self, st):
        """Der Primärserver muss sofort stimmen. Die Sekundärserver bekommen die Änderung per Zonenübertragung: kurz warten und
        wiederholen, nach der Hälfte der Zeit einmal die Übertragung anstoßen (`zones/resync`). Kommt ein Sekundärserver nicht
        rechtzeitig mit, bleibt die Änderung (sie ist auf dem Primärserver richtig) und es wird gemeldet, nicht zurückgerollt."""
        if not self._passt(self.primaer, st):
            return False, f"Eintrag auf {self.primaer} fehlt oder weicht ab"
        warten, schritt_s = getattr(self.cfg, "tn_warten", 20), max(getattr(self.cfg, "tn_schritt", 2), 0.1)
        offen, verbraucht, angestossen = set(self.sekundaer), 0.0, False
        while offen:
            offen = {s for s in offen if not self._passt(s, st)}
            if not offen or verbraucht >= warten:
                break
            if not angestossen and verbraucht >= warten / 2:
                angestossen = True
                for s in offen:
                    try:
                        self._call(s, "zones/resync", zone=st["details"]["zone"])
                    except AdapterFehler:
                        pass
            self.schlafen(schritt_s)
            verbraucht += schritt_s
        if not offen:
            return True, "Alle Server liefern dasselbe" if st["op"] != "loeschen" else "Eintrag auf allen Servern entfernt"
        z = st["details"]["zone"]
        try:
            sr = self.serien()
            serie = ", ".join(f"Serie {s} = {sr[s].get(z)}" for s in self.server)
        except AdapterFehler:
            serie = "ein Sekundärserver antwortet nicht"
        return True, f"Auf {self.primaer} gespeichert; {', '.join(sorted(offen))} übernimmt noch (Zonenübertragung, {serie})"

    # ---- Schnappschuss und Rückspielen (Einträge der betroffenen Namen vom Primärserver; Gesamtexport zusätzlich mit allen Zonen roh)
    def exportieren(self, namen=None):
        alle = self.lesen()
        serien = self.serien()
        if namen is None:
            roh = {}
            for z in self.zonen(self.primaer):
                if not z["intern"]:
                    roh[z["name"]] = self._call(self.primaer, "zones/records/get", domain=z["name"], zone=z["name"], listZone="true").get("records", [])
            return {"betroffen": None, "daten": alle, "serien": serien, "zonen_roh": roh}
        n = set(namen)
        return {"betroffen": sorted(n), "daten": {s: [r for r in rs if r["name"] in n] for s, rs in alle.items()}, "serien": serien}

    def rueckschritte(self, snap):
        jetzt = self.lesen_server(self.primaer)
        gesichert = {(r["name"], r["typ"]): r for r in snap["daten"].get(self.primaer, [])}
        namen = set(snap["betroffen"]) if snap["betroffen"] is not None else {k[0] for k in gesichert}
        aktuell = {(r["name"], r["typ"]): r for r in jetzt if r["name"] in namen}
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
        return self._call(srv or self.primaer, "user/session/get")
