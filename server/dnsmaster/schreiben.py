"""Schreibpfad: Vorschau → Anwenden (Schnappschuss → Schreiben → Prüfen → bei Fehler zurück). Nie direkt schreiben."""
import datetime as dt
import json
import secrets

from . import db
from .adapters.basis import AdapterFehler

# intern zuerst, dann Zertifikat, dann der Proxy-Host, öffentlich zuletzt
REIHENFOLGE = {"technitium": 1, "npm-zertifikat": 2, "npm": 3, "cloudflare": 4}
TEST_VORSILBE = "dmtest-"


class Fehler(Exception):
    def __init__(self, status, kuerzel, meldung):
        super().__init__(meldung)
        self.status, self.kuerzel, self.meldung = status, kuerzel, meldung


def jetzt():
    return dt.datetime.now(dt.timezone.utc)


def protokoll(con, akteur, aktion, ergebnis, system=None, name=None, details=None, schnappschuss=None):
    con.execute("INSERT INTO protokoll(zeit,akteur,aktion,system,name,ergebnis,details,schnappschuss) VALUES(?,?,?,?,?,?,?,?)",
                (jetzt().isoformat(), akteur, aktion, system, name, ergebnis, json.dumps(details, ensure_ascii=False) if details else None, schnappschuss))
    con.commit()


class Schreiber:
    def __init__(self, cfg, con, adapter):
        self.cfg, self.con, self.adapter = cfg, con, adapter

    @staticmethod
    def status_von(kuerzel):
        if kuerzel in ("existiert", "nicht_gefunden", "in_benutzung"):
            return 409
        if kuerzel in ("ungueltig", "zone_unbekannt", "daten_fehlen"):
            return 400
        return 502

    def an(self):
        """Schreiben erlaubt? Schalter aus der Oberfläche (Datenbank) vor Umgebungsvariable."""
        return db.schreiben_an(self.cfg, self.con)

    def schutzgrund(self, name):
        """Warum ein Name nur mit Tippbestätigung geändert wird (oder None)."""
        n = (name or "").lower()
        if n in self.cfg.geschuetzte_namen:
            return "Das ist der DNS-Master selbst"
        if n.startswith("_acme-challenge"):
            return "Zertifikats-Challenge"
        if n in set(self.cfg.cf_zonen) | set(getattr(self.cfg, "tn_zonen", ()) or ()):
            return "Hauptname einer Zone (Apex)"
        return None

    def _schuetzen(self, s):
        if s["system"] == "npm-zertifikat":
            return s
        grund = self.schutzgrund(s["name"])
        if grund:
            s["geschuetzt"] = True
            s["bestaetigung_noetig"] = True
            s["risiko"] = "hoch"
            s["warnung"] = f"Geschützt: {grund}" + (f". {s['warnung']}" if s.get("warnung") else "")
        return s

    # ---------- Schnappschüsse
    def schnappschuss(self, system, namen, grund):
        inhalt = self.adapter[system].exportieren(namen)
        sid = f"s-{jetzt():%Y%m%d-%H%M%S}-{system}-{secrets.token_hex(2)}"
        text = json.dumps(inhalt, ensure_ascii=False)
        self.con.execute("INSERT INTO schnappschuesse(id,zeit,system,grund,groesse,inhalt) VALUES(?,?,?,?,?,?)",
                         (sid, jetzt().isoformat(), system, grund, len(text), text))
        self.con.commit()
        return sid

    def export_alle(self, akteur):
        ids = []
        for system in ("cloudflare", "technitium", "npm"):
            ids.append(self.schnappschuss(system, None, "Export (vollständig)"))
        protokoll(self.con, akteur, "export", "ok", details={"schnappschuesse": ids})
        return ids

    # ---------- Vorschau
    def vorschau(self, aenderungen, akteur):
        if not aenderungen:
            raise Fehler(400, "leer", "Keine Änderungen angegeben")
        schritte = []
        for a in aenderungen:
            system, op, name = a.get("system"), a.get("op"), (a.get("name") or "").lower()
            if system not in self.adapter or op not in ("anlegen", "aendern", "loeschen") or not name:
                raise Fehler(400, "ungueltig", f"Ungültige Änderung: {a}")
            try:
                schritte += [self._schuetzen(x) for x in self.adapter[system].planen(op, name, a.get("daten"))]
            except AdapterFehler as e:
                raise Fehler(self.status_von(e.kuerzel), e.kuerzel, e.meldung)
            except KeyError as e:
                raise Fehler(400, "daten_fehlen", f"Feld fehlt: {e}")
        schritte.sort(key=lambda s: REIHENFOLGE.get(s["system"], 9))
        return self._speichern(aenderungen, schritte, akteur)

    def _speichern(self, nutzlast, schritte, akteur, immer_namen=False):
        for i, s in enumerate(schritte, 1):
            s["nr"] = i
            if immer_namen:                       # Zurückspielen: der Name wird immer getippt
                s["bestaetigung_noetig"] = True
        geschuetzt = any(s.get("geschuetzt") for s in schritte)
        noetig = [s for s in schritte if s.get("bestaetigung_noetig")]
        vid = "v-" + secrets.token_hex(4)
        bis = (jetzt() + dt.timedelta(minutes=15)).isoformat()
        self.con.execute("INSERT INTO vorschauen(id,zeit,gueltig_bis,nutzlast,schritte,geschuetzt) VALUES(?,?,?,?,?,?)",
                         (vid, jetzt().isoformat(), bis, json.dumps(nutzlast, ensure_ascii=False),
                          json.dumps(schritte, ensure_ascii=False), int(geschuetzt)))
        self.con.commit()
        protokoll(self.con, akteur, "vorschau", "ok", name=", ".join(sorted({s["name"] for s in schritte})), details={"id": vid})
        return {"vorschau_id": vid, "gueltig_bis": bis, "schritte": schritte, "geschuetzt": geschuetzt,
                "bestaetigung_text": noetig[0]["name"] if noetig else None}

    # ---------- Anwenden
    def anwenden(self, vorschau_id, bestaetigung, akteur):
        if not self.an():
            raise Fehler(403, "schreiben_aus", "Schreiben ist ausgeschaltet (Einstellungen)")
        v = self.con.execute("SELECT * FROM vorschauen WHERE id=?", (vorschau_id,)).fetchone()
        if not v:
            raise Fehler(404, "vorschau_unbekannt", "Vorschau nicht gefunden")
        if v["benutzt"]:
            raise Fehler(409, "vorschau_benutzt", "Diese Vorschau wurde schon angewendet")
        if v["gueltig_bis"] < jetzt().isoformat():
            raise Fehler(410, "vorschau_abgelaufen", "Vorschau abgelaufen, bitte neu erstellen")
        schritte = json.loads(v["schritte"])
        noetig = [s for s in schritte if s.get("bestaetigung_noetig")]
        if noetig and (bestaetigung or "").strip().lower() != noetig[0]["name"].lower():
            raise Fehler(400, "bestaetigung", f"Zur Bestätigung den Namen „{noetig[0]['name']}“ eintippen")
        self.con.execute("UPDATE vorschauen SET benutzt=1 WHERE id=?", (vorschau_id,))
        self.con.commit()
        snaps = {}
        for s in schritte:
            if s["system"] not in snaps:
                namen = {x["name"] for x in schritte if x["system"] == s["system"]}
                snaps[s["system"]] = self.schnappschuss(s["system"], namen, f"vor Anwenden {vorschau_id}")
        erg, angewendet, fehler = [], [], None
        for s in schritte:
            ad = self.adapter[s["system"]]
            try:
                ad.anwenden(s)
                ok, text = ad.pruefen(s)
            except AdapterFehler as e:
                ok, text = False, e.meldung
            erg.append({"nr": s["nr"], "ok": ok, "pruefung": text})
            protokoll(self.con, akteur, s["op"], "ok" if ok else "fehler", s["system"], s["name"], {"pruefung": text}, snaps[s["system"]])
            angewendet.append(s)
            if not ok:
                fehler = s
                break
        ergebnis = "ok"
        if fehler:
            ergebnis = self._zurueckrollen(angewendet, snaps, akteur)
        else:
            for s in schritte:                    # Markierung „angelegt von der App“ (Tabelle verwaltet)
                if s["system"] == "npm-zertifikat":
                    continue
                if s["op"] == "anlegen":
                    self.con.execute("INSERT INTO verwaltet(name,wert) VALUES(?,1) ON CONFLICT(name) DO UPDATE SET wert=1", (s["name"],))
                if s["op"] == "loeschen":
                    self.con.execute("DELETE FROM verwaltet WHERE name=?", (s["name"],))
            self.con.commit()
        return {"ergebnis": ergebnis, "schritte": erg, "schnappschuss": next(iter(snaps.values())), "schnappschuesse": list(snaps.values())}

    def _zurueckrollen(self, angewendet, snaps, akteur):
        ok_alle = True
        for system in {s["system"] for s in angewendet}:
            ad = self.adapter[system]
            try:
                snap = json.loads(self.con.execute("SELECT inhalt FROM schnappschuesse WHERE id=?", (snaps[system],)).fetchone()["inhalt"])
                for r in ad.rueckschritte(snap):
                    ad.anwenden(r)
                protokoll(self.con, akteur, "zurueckrollen", "ok", system, details={"schnappschuss": snaps[system]})
            except AdapterFehler as e:
                ok_alle = False
                protokoll(self.con, akteur, "zurueckrollen", "fehler", system, details={"fehler": e.meldung})
        return "zurueckgerollt" if ok_alle else "fehler"

    # ---------- Zurückspielen eines Schnappschusses (liefert eine Vorschau)
    def zurueck(self, snap_id, akteur):
        r = self.con.execute("SELECT * FROM schnappschuesse WHERE id=?", (snap_id,)).fetchone()
        if not r:
            raise Fehler(404, "schnappschuss_unbekannt", "Schnappschuss nicht gefunden")
        snap = json.loads(r["inhalt"])
        try:
            schritte = self.adapter[r["system"]].rueckschritte(snap)
        except AdapterFehler as e:
            raise Fehler(502, e.kuerzel, e.meldung)
        if not schritte:
            raise Fehler(409, "nichts_zu_tun", "Der aktuelle Zustand entspricht schon dem Schnappschuss")
        return self._speichern([{"zurueck": snap_id}], schritte, akteur, immer_namen=True)

    # ---------- Neuer Dienst: mehrere Systeme in einer Vorschau
    ARTEN = ("intern", "oeffentlich", "beides")

    def neuer_dienst(self, d, akteur):
        """art: intern = Technitium + Proxy (nur LAN); oeffentlich = Cloudflare + Proxy (offen); beides = alle drei.
        Was es in einem System schon gibt, wird übersprungen (steht in `uebersprungen`)."""
        name = d["name"].lower()
        art = d.get("art", "intern")
        if art not in self.ARTEN:
            raise Fehler(400, "ungueltig", "art muss intern, oeffentlich oder beides sein")
        zug = d.get("zugriff") or ("nur-lan" if art == "intern" else "offen")
        zid = d.get("zertifikat_id")
        if not zid and "npm" in self.adapter and hasattr(self.adapter["npm"], "passendes_zertifikat"):
            zid = self.adapter["npm"].passendes_zertifikat(name)
        ziel = {"ziel_host": d["ziel_host"], "ziel_port": d["ziel_port"], "schema": d.get("schema", "http"),
                "zugriff": zug, "zertifikat_id": zid, "ssl_erzwungen": True}
        wunsch = []
        if art in ("intern", "beides"):
            wunsch.append(("technitium", {"typ": "A", "ip": self.cfg.tn_ziel_ip}))
        wunsch.append(("npm", ziel))
        if art in ("oeffentlich", "beides"):
            wunsch.append(("cloudflare", {"typ": "CNAME", "inhalt": d.get("cname_ziel") or self.cfg.cname_oeffentlich or "example.com", "ttl": 1, "proxied": False}))
        a, uebersprungen = [], []
        for system, daten in wunsch:
            if system not in self.adapter:
                uebersprungen.append(f"{system}: Adapter nicht eingerichtet")
                continue
            try:
                self.adapter[system].planen("anlegen", name, daten)
            except AdapterFehler as e:
                if e.kuerzel == "existiert":
                    uebersprungen.append(f"{system}: gibt es schon")
                    continue
                raise Fehler(self.status_von(e.kuerzel), e.kuerzel, e.meldung)
            a.append({"system": system, "op": "anlegen", "name": name, "daten": daten})
        if not a:
            raise Fehler(409, "existiert", f"{name} gibt es in allen gewünschten Systemen schon")
        v = self.vorschau(a, akteur)
        v["uebersprungen"] = uebersprungen
        v["manuell"] = [t for t, an in (("Monitoring-Check anlegen", d.get("zabbix_check")), ("SSO-Client anlegen", d.get("keycloak_client"))) if an]
        return v

    # ---------- Zertifikate: bequeme Eingabe → normale Vorschau
    def zertifikat_vorschau(self, d, akteur):
        aktion = d.get("aktion")
        npm = self.adapter["npm-zertifikat"]
        if aktion == "anlegen":
            doms = [x.strip().lower() for x in d.get("domains", []) if x.strip()]
            if not doms:
                raise Fehler(400, "daten_fehlen", "Mindestens ein Name nötig")
            a = [{"system": "npm-zertifikat", "op": "anlegen", "name": doms[0],
                  "daten": {"domains": doms, "challenge": d.get("challenge", "dns")}}]
        elif aktion in ("erneuern", "loeschen"):
            try:
                name = npm.name_von(int(d["id"]))
            except (KeyError, ValueError, TypeError):
                raise Fehler(400, "daten_fehlen", "Zertifikat-ID fehlt")
            except AdapterFehler as e:
                raise Fehler(404, e.kuerzel, e.meldung)
            a = [{"system": "npm-zertifikat", "op": "aendern" if aktion == "erneuern" else "loeschen", "name": name, "daten": {"id": int(d["id"])}}]
        else:
            raise Fehler(400, "ungueltig", "aktion muss anlegen, erneuern oder loeschen sein")
        return self.vorschau(a, akteur)
