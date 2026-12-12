"""Cloudflare (API v4): Zonen und DNS-Einträge. Token aus CF_TOKEN."""
import httpx

from .basis import AdapterFehler, schritt

GESCHUETZT_TYPEN = {"MX", "TXT", "NS", "SRV", "CAA"}


class Cloudflare:
    system = "cloudflare"

    def __init__(self, cfg, client=None):
        self.cfg = cfg
        self.c = client or httpx.Client(base_url="https://api.cloudflare.com/client/v4", timeout=20,
                                        headers={"Authorization": "Bearer " + cfg.cf_token})
        self._zonen = None

    def _req(self, methode, pfad, **kw):
        try:
            r = self.c.request(methode, pfad, **kw)
            d = r.json()
        except (httpx.HTTPError, ValueError) as e:
            raise AdapterFehler(f"Cloudflare nicht erreichbar: {type(e).__name__}", "cloudflare_aus")
        if not d.get("success"):
            msg = "; ".join(x.get("message", "?") for x in d.get("errors", [])) or f"HTTP {r.status_code}"
            raise AdapterFehler(f"Cloudflare: {msg}", "cloudflare_fehler")
        return d

    def zonen(self):
        if self._zonen is None:
            d = self._req("GET", "/zones", params={"per_page": 50})
            self._zonen = {z["name"]: z["id"] for z in d["result"] if z["name"] in self.cfg.cf_zonen}
        return self._zonen

    def zone_von(self, name):
        for z in sorted(self.zonen(), key=len, reverse=True):
            if name == z or name.endswith("." + z):
                return z
        raise AdapterFehler(f"Keine Cloudflare-Zone für {name}", "zone_unbekannt")

    @staticmethod
    def _norm(r, zone):
        return {"id": r["id"], "zone": zone, "name": r["name"], "typ": r["type"], "inhalt": r["content"],
                "proxied": bool(r.get("proxied")), "ttl": r.get("ttl")}

    def lesen(self):
        out = {}
        for zone, zid in self.zonen().items():
            d = self._req("GET", f"/zones/{zid}/dns_records", params={"per_page": 500})
            out[zone] = [self._norm(r, zone) for r in d["result"]]
        return out

    def gesund(self):
        self.zonen()
        return True, f"{len(self.zonen())} Zonen"

    def _finde(self, name, typ=None):
        zone = self.zone_von(name)
        d = self._req("GET", f"/zones/{self.zonen()[zone]}/dns_records",
                      params={"name": name, **({"type": typ} if typ else {}), "per_page": 100})
        return zone, [self._norm(r, zone) for r in d["result"]]

    def planen(self, op, name, daten):
        zone, vorhanden = self._finde(name, (daten or {}).get("typ"))
        daten = daten or {}
        vor = vorhanden[0] if vorhanden else None
        geschuetzt = (daten.get("typ") or (vor or {}).get("typ")) in GESCHUETZT_TYPEN or name == zone
        nach = None
        if op in ("anlegen", "aendern"):
            nach = {"typ": daten["typ"], "name": name, "inhalt": daten["inhalt"], "ttl": daten.get("ttl", 1),
                    "proxied": bool(daten.get("proxied", False))}
        if op == "anlegen" and vor:
            raise AdapterFehler(f"{name} ({daten['typ']}) gibt es in Cloudflare schon", "existiert")
        if op in ("aendern", "loeschen") and not vor:
            raise AdapterFehler(f"{name} gibt es in Cloudflare nicht", "nicht_gefunden")
        risiko = "hoch" if geschuetzt else ("mittel" if op == "loeschen" else "niedrig")
        s = schritt(self.system, op, name, vor, nach, risiko, "Geschützter Eintrag" if geschuetzt else None, zone=zone)
        s["bestaetigung_noetig"] = bool(geschuetzt or op == "loeschen")
        s["geschuetzt"] = bool(geschuetzt)
        return [s]

    def anwenden(self, s):
        zid = self.zonen()[s["details"]["zone"]]
        n = s["nachher"]
        if s["op"] == "anlegen":
            self._req("POST", f"/zones/{zid}/dns_records", json={"type": n["typ"], "name": n["name"], "content": n["inhalt"],
                                                                  "ttl": n["ttl"], "proxied": n["proxied"]})
        elif s["op"] == "aendern":
            self._req("PATCH", f"/zones/{zid}/dns_records/{s['vorher']['id']}",
                      json={"content": n["inhalt"], "ttl": n["ttl"], "proxied": n["proxied"]})
        elif s["op"] == "loeschen":
            self._req("DELETE", f"/zones/{zid}/dns_records/{s['vorher']['id']}")

    def pruefen(self, s):
        zone, vorhanden = self._finde(s["name"])
        if s["op"] == "loeschen":
            return not [r for r in vorhanden if r["typ"] == s["vorher"]["typ"]], "Eintrag entfernt"
        n = s["nachher"]
        ok = any(r["typ"] == n["typ"] and r["inhalt"] == n["inhalt"] for r in vorhanden)
        return ok, "Eintrag stimmt" if ok else "Eintrag weicht ab"

    def exportieren(self, namen=None):
        alle = self.lesen()
        if namen is None:
            return {"betroffen": None, "daten": alle}
        return {"betroffen": sorted(namen),
                "daten": {z: [r for r in rs if r["name"] in namen] for z, rs in alle.items()}}

    def rueckschritte(self, snap):
        """Schritte, die die im Schnappschuss gesicherten Namen wiederherstellen (nur diese Namen)."""
        jetzt = self.lesen()
        out = []
        gesichert = {(r["name"], r["typ"]): r for rs in snap["daten"].values() for r in rs}
        namen = snap["betroffen"] if snap["betroffen"] is not None else {n for n, _ in gesichert}
        aktuell = {(r["name"], r["typ"]): r for rs in jetzt.values() for r in rs if r["name"] in set(namen)}
        for k, r in gesichert.items():
            a = aktuell.get(k)
            if a is None:
                out.append(schritt(self.system, "anlegen", r["name"], None, {k2: r[k2] for k2 in ("typ", "name", "inhalt", "ttl", "proxied")},
                                   "mittel", zone=r["zone"]))
            elif (a["inhalt"], a["proxied"]) != (r["inhalt"], r["proxied"]):
                out.append(schritt(self.system, "aendern", r["name"], a, {k2: r[k2] for k2 in ("typ", "name", "inhalt", "ttl", "proxied")},
                                   "mittel", zone=r["zone"]))
        for k, a in aktuell.items():
            if k not in gesichert:
                out.append(schritt(self.system, "loeschen", a["name"], a, None, "mittel", zone=a["zone"]))
        return out

    def token_info(self, konto_id):
        d = self._req("GET", f"/accounts/{konto_id}/tokens/verify")
        return d["result"]
