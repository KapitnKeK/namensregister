"""Vorlage für einen neuen Anbieter in der Rolle „öffentlicher DNS“ (zum Beispiel GoDaddy, Hetzner DNS, Route 53).

Diese Klasse arbeitet **im Speicher** und besteht daher sofort den Vertragstest (`tests/test_adapter_vertrag.py`).
Zum Anpassen: die mit `# ERSETZEN` markierten Stellen durch Aufrufe der API deines Anbieters ersetzen, Fehler als
`AdapterFehler` melden, und die Klasse in der Konfiguration eintragen:

    adapter:
      cloudflare:                                   # die Rolle „öffentlicher DNS“ heißt aus historischen Gründen so
        typ: "mein_paket.meinanbieter:MeinAnbieter"

Vertrag (siehe docs/ADAPTER.md): `lesen() -> {zone: [eintrag]}`, `gesund()`, `planen(op, name, daten) -> [schritt]`,
`anwenden(schritt)`, `pruefen(schritt) -> (ok, text)`, `exportieren(namen) -> schnappschuss`, `rueckschritte(schnappschuss) -> [schritt]`.
Ein Eintrag ist `{"id", "zone", "name", "typ", "inhalt", "proxied", "ttl"}`.
"""
import itertools

from .basis import AdapterFehler, schritt

GESCHUETZT_TYPEN = {"MX", "TXT", "NS", "SRV", "CAA"}


class Vorlage:
    system = "cloudflare"          # Rolle im Kern; nicht ändern, solange die Rollen so heißen

    _ids = itertools.count(1)

    def __init__(self, cfg, client=None):
        self.cfg = cfg
        # ERSETZEN: hier den HTTP-Client des Anbieters anlegen (Token aus der Umgebung, nie aus der YAML-Datei).
        self.zonen_daten = {z: [] for z in (getattr(cfg, "cf_zonen", None) or ["example.com"])}

    # ---------- Lesen
    def zonen(self):
        return list(self.zonen_daten)                    # ERSETZEN: Zonen des Kontos abfragen, auf die konfigurierten begrenzen

    def lesen(self):
        return {z: [dict(r) for r in rs] for z, rs in self.zonen_daten.items()}     # ERSETZEN: Einträge je Zone laden

    def gesund(self):
        return True, f"{len(self.zonen_daten)} Zonen"

    def _zone_von(self, name):
        passend = [z for z in self.zonen_daten if name == z or name.endswith("." + z)]
        if not passend:
            raise AdapterFehler(f"Keine Zone für {name}", "zone_unbekannt")
        return max(passend, key=len)

    def _finde(self, name, typ=None):
        zone = self._zone_von(name)
        return zone, [dict(r) for r in self.zonen_daten[zone] if r["name"] == name and (typ is None or r["typ"] == typ)]

    # ---------- Planen (verändert nichts, liefert die Vorschau)
    def planen(self, op, name, daten):
        daten = daten or {}
        zone, vorhanden = self._finde(name, daten.get("typ"))
        vor = vorhanden[0] if vorhanden else None
        if op == "anlegen" and vor:
            raise AdapterFehler(f"{name} gibt es schon", "existiert")                 # Kürzel „existiert“: „Neuer Dienst“ überspringt es
        if op in ("aendern", "loeschen") and not vor:
            raise AdapterFehler(f"{name} gibt es nicht", "nicht_gefunden")
        nach = None
        if op in ("anlegen", "aendern"):
            nach = {"typ": daten["typ"], "name": name, "inhalt": daten["inhalt"], "ttl": daten.get("ttl", 300), "proxied": False}
        geschuetzt = (daten.get("typ") or (vor or {}).get("typ")) in GESCHUETZT_TYPEN or name == zone
        s = schritt(self.system, op, name, vor, nach, "hoch" if geschuetzt else ("mittel" if op == "loeschen" else "niedrig"),
                    "Geschützter Eintrag" if geschuetzt else None, zone=zone)
        s["bestaetigung_noetig"] = bool(geschuetzt or op == "loeschen")
        s["geschuetzt"] = bool(geschuetzt)
        return [s]

    # ---------- Anwenden (schreibt wirklich) und Prüfen (liest zurück)
    def anwenden(self, s):
        zone, n = s["details"]["zone"], s["nachher"]
        rs = self.zonen_daten[zone]                                                   # ERSETZEN: API-Aufrufe anlegen/ändern/löschen
        if s["op"] == "anlegen":
            rs.append({"id": f"v{next(self._ids)}", "zone": zone, **n})
        elif s["op"] == "aendern":
            for r in rs:
                if r["id"] == s["vorher"]["id"]:
                    r.update(inhalt=n["inhalt"], ttl=n["ttl"])
        elif s["op"] == "loeschen":
            self.zonen_daten[zone] = [r for r in rs if r["id"] != s["vorher"]["id"]]

    def pruefen(self, s):
        _, vorhanden = self._finde(s["name"])
        if s["op"] == "loeschen":
            return not [r for r in vorhanden if r["typ"] == s["vorher"]["typ"]], "Eintrag entfernt"
        n = s["nachher"]
        ok = any(r["typ"] == n["typ"] and r["inhalt"] == n["inhalt"] for r in vorhanden)
        return ok, "Eintrag stimmt" if ok else "Eintrag weicht ab"

    # ---------- Schnappschuss und Rückspielen
    def exportieren(self, namen=None):
        alle = self.lesen()
        if namen is None:
            return {"betroffen": None, "daten": alle}
        return {"betroffen": sorted(namen), "daten": {z: [r for r in rs if r["name"] in namen] for z, rs in alle.items()}}

    def rueckschritte(self, snap):
        jetzt = self.lesen()
        gesichert = {(r["name"], r["typ"]): r for rs in snap["daten"].values() for r in rs}
        namen = set(snap["betroffen"]) if snap["betroffen"] is not None else {n for n, _ in gesichert}
        aktuell = {(r["name"], r["typ"]): r for rs in jetzt.values() for r in rs if r["name"] in namen}
        out = []
        for k, r in gesichert.items():
            a = aktuell.get(k)
            nach = {x: r[x] for x in ("typ", "name", "inhalt", "ttl", "proxied")}
            if a is None:
                out.append(schritt(self.system, "anlegen", r["name"], None, nach, "mittel", zone=r["zone"]))
            elif a["inhalt"] != r["inhalt"]:
                out.append(schritt(self.system, "aendern", r["name"], a, nach, "mittel", zone=r["zone"]))
        for k, a in aktuell.items():
            if k not in gesichert:
                out.append(schritt(self.system, "loeschen", a["name"], a, None, "mittel", zone=a["zone"]))
        return out
