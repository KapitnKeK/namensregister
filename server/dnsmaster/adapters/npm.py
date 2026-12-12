"""NPMplus: Proxy-Hosts, Weiterleitungen, Zugriffslisten, Zertifikate. Anmeldung als App-Benutzer, Token kommt als Cookie.

Zugriffsregeln (nachgeprüft am nginx-Ergebnis):  nur-lan = npmplus_access_list_type "custom" + npmplus_access_list_ids [Liste "Lan Only"]
und access_list_id bleibt 0.  offen = type "public", ids [].
"""
import re

import httpx

from .basis import AdapterFehler, pin_pruefen, schritt

LAN_LISTE = "Lan Only"


class NPM:
    system = "npm"

    def __init__(self, cfg, client=None):
        self.cfg = cfg
        self.c = client
        self._angemeldet = client is not None

    def _client(self):
        if self.c is None:
            pin_pruefen(self.cfg.npm_url, self.cfg.npm_pin)
            self.c = httpx.Client(base_url=self.cfg.npm_url + "/api", verify=False, timeout=30)
        if not self._angemeldet:
            r = self.c.post("/tokens", json={"identity": self.cfg.npm_nutzer, "secret": self.cfg.npm_passwort})
            if r.status_code != 200:
                raise AdapterFehler("NPMplus: Anmeldung abgelehnt", "npm_login")
            self._angemeldet = True
        return self.c

    def _req(self, methode, pfad, **kw):
        for versuch in (0, 1):
            try:
                c = self._client()
                r = c.request(methode, pfad, **kw)
            except httpx.HTTPError as e:
                raise AdapterFehler(f"NPMplus nicht erreichbar: {type(e).__name__}", "npm_aus")
            if r.status_code == 401 and versuch == 0:
                self._angemeldet = False
                continue
            break
        try:
            d = r.json()
        except ValueError:
            d = None
        if r.status_code >= 400:
            msg = (d or {}).get("error", {}).get("message") if isinstance(d, dict) else None
            raise AdapterFehler(f"NPMplus: {msg or 'HTTP ' + str(r.status_code)}", "npm_fehler")
        return d

    def lesen(self):
        return {"hosts": self._req("GET", "/nginx/proxy-hosts"), "weiterleitungen": self._req("GET", "/nginx/redirection-hosts"),
                "listen": self._req("GET", "/nginx/access-lists"), "zertifikate": self._req("GET", "/nginx/certificates")}

    def gesund(self):
        n = len(self._req("GET", "/nginx/proxy-hosts"))
        return True, f"{n} Proxy-Hosts"

    def lan_liste_id(self, listen=None):
        for x in listen or self._req("GET", "/nginx/access-lists"):
            if x["name"] == LAN_LISTE:
                return x["id"]
        raise AdapterFehler(f"Zugriffsliste „{LAN_LISTE}“ fehlt", "liste_fehlt")

    @staticmethod
    def zugriff_von(h, listen):
        if h.get("npmplus_access_list_type") == "custom" and h.get("npmplus_access_list_ids"):
            namen = {x["id"]: x["name"] for x in listen}
            ids = h["npmplus_access_list_ids"]
            if len(ids) == 1 and namen.get(ids[0]) == LAN_LISTE:
                return "nur-lan"
            return "liste:" + ",".join(namen.get(i, str(i)) for i in ids)
        return "offen"

    def _pruefe_daten(self, name, d):
        import re
        if not re.fullmatch(r"[a-z0-9]([a-z0-9-]*[a-z0-9])?(\.[a-z0-9]([a-z0-9-]*[a-z0-9])?)+", name):
            raise AdapterFehler(f"„{name}“ ist kein gültiger Name", "ungueltig")
        if not re.fullmatch(r"[A-Za-z0-9.\-]+", str(d.get("ziel_host", ""))):
            raise AdapterFehler("Ziel-Adresse fehlt oder ist ungültig", "ungueltig")
        try:
            ok = 1 <= int(d["ziel_port"]) <= 65535
        except (KeyError, ValueError, TypeError):
            ok = False
        if not ok:
            raise AdapterFehler("Ziel-Port muss zwischen 1 und 65535 liegen", "ungueltig")
        if d.get("schema", "http") not in ("http", "https"):
            raise AdapterFehler("Schema muss http oder https sein", "ungueltig")
        if d.get("zugriff", "nur-lan") not in ("nur-lan", "offen"):
            raise AdapterFehler("Zugriff muss nur-lan oder offen sein", "ungueltig")
        zid = d.get("zertifikat_id")
        if zid and zid not in {c["id"] for c in self._req("GET", "/nginx/certificates")}:
            raise AdapterFehler(f"Zertifikat {zid} gibt es in NPMplus nicht", "ungueltig")

    def _host(self, name):
        for h in self._req("GET", "/nginx/proxy-hosts"):
            if name in h["domain_names"]:
                return h
        return None

    def _koerper(self, name, d):
        zug = d.get("zugriff", "nur-lan")
        listen = self._req("GET", "/nginx/access-lists")
        lan = zug == "nur-lan"
        return {"domain_names": [name], "forward_scheme": d.get("schema", "http"), "forward_host": d["ziel_host"],
                "forward_port": int(d["ziel_port"]), "certificate_id": d.get("zertifikat_id") or 0,
                "ssl_forced": bool(d.get("ssl_erzwungen", True)), "http2_support": True, "hsts_enabled": False,
                "hsts_subdomains": False, "block_exploits": True, "caching_enabled": False,
                "allow_websocket_upgrade": bool(d.get("websocket", True)),
                "npmplus_access_list_type": "custom" if lan else "public",
                "npmplus_access_list_ids": [self.lan_liste_id(listen)] if lan else [],
                "advanced_config": d.get("erweitert", ""), "meta": {}, "locations": [], "enabled": True}

    def planen(self, op, name, daten):
        daten = daten or {}
        vor = self._host(name)
        if op == "anlegen" and vor:
            raise AdapterFehler(f"{name} hat schon einen Proxy-Host", "existiert")
        if op in ("aendern", "loeschen") and not vor:
            raise AdapterFehler(f"{name} hat keinen Proxy-Host", "nicht_gefunden")
        nach = None
        if op in ("anlegen", "aendern"):
            self._pruefe_daten(name, daten)
            nach = {"ziel_host": daten["ziel_host"], "ziel_port": int(daten["ziel_port"]), "schema": daten.get("schema", "http"),
                    "zugriff": daten.get("zugriff", "nur-lan"), "zertifikat_id": daten.get("zertifikat_id"),
                    "ssl_erzwungen": bool(daten.get("ssl_erzwungen", True)), "websocket": bool(daten.get("websocket", True))}
        vor_n = None
        if vor:
            listen = self._req("GET", "/nginx/access-lists")
            vor_n = {"id": vor["id"], "ziel_host": vor["forward_host"], "ziel_port": vor["forward_port"], "schema": vor["forward_scheme"],
                     "zugriff": self.zugriff_von(vor, listen), "zertifikat_id": vor.get("certificate_id"),
                     "ssl_erzwungen": vor.get("ssl_forced"), "websocket": vor.get("allow_websocket_upgrade")}
        risiko, warn = "niedrig", None
        if op == "loeschen":
            risiko = "mittel"
        if nach and nach["zugriff"] == "offen":
            risiko, warn = "mittel", "Host ist ohne Zugriffsbeschränkung aus dem Internet erreichbar"
        if vor_n and nach and vor_n["zugriff"] == "nur-lan" and nach["zugriff"] == "offen":
            risiko, warn = "hoch", "Öffnet einen bisher nur im LAN erreichbaren Host nach außen"
        s = schritt(self.system, op, name, vor_n, nach, risiko, warn)
        s["bestaetigung_noetig"] = risiko == "hoch" or op == "loeschen"
        return [s]

    def anwenden(self, st):
        n = st["nachher"]
        if st["op"] == "anlegen":
            self._req("POST", "/nginx/proxy-hosts", json=self._koerper(st["name"], n))
        elif st["op"] == "aendern":
            k = self._koerper(st["name"], n)
            self._req("PUT", f"/nginx/proxy-hosts/{st['vorher']['id']}", json=k)
        else:
            self._req("DELETE", f"/nginx/proxy-hosts/{st['vorher']['id']}")

    def pruefen(self, st):
        h = self._host(st["name"])
        if st["op"] == "loeschen":
            return h is None, "Host entfernt" if h is None else "Host noch vorhanden"
        if not h:
            return False, "Host fehlt"
        listen = self._req("GET", "/nginx/access-lists")
        n = st["nachher"]
        ok = (h["forward_host"] == n["ziel_host"] and h["forward_port"] == n["ziel_port"]
              and self.zugriff_von(h, listen) == n["zugriff"])
        return ok, "Host stimmt" if ok else "Host weicht ab"

    def exportieren(self, namen=None):
        alle = self.lesen()
        if namen is None:
            return {"betroffen": None, "daten": alle}
        n = set(namen)
        return {"betroffen": sorted(n), "daten": {"hosts": [h for h in alle["hosts"] if set(h["domain_names"]) & n]}}

    def rueckschritte(self, snap):
        jetzt = {h["domain_names"][0]: h for h in self._req("GET", "/nginx/proxy-hosts")}
        listen = self._req("GET", "/nginx/access-lists")
        gesichert = {h["domain_names"][0]: h for h in snap["daten"].get("hosts", [])}
        namen = set(snap["betroffen"]) if snap["betroffen"] is not None else set(gesichert)
        out = []

        def als(h):
            return {"ziel_host": h["forward_host"], "ziel_port": h["forward_port"], "schema": h["forward_scheme"],
                    "zugriff": self.zugriff_von(h, listen), "zertifikat_id": h.get("certificate_id"),
                    "ssl_erzwungen": h.get("ssl_forced"), "websocket": h.get("allow_websocket_upgrade")}
        for n in namen:
            g, a = gesichert.get(n), jetzt.get(n)
            try:
                if g and not a:
                    out += self.planen("anlegen", n, als(g))
                elif g and a and als(g) != als(a):
                    out += self.planen("aendern", n, als(g))
                elif a and not g:
                    out += self.planen("loeschen", n, None)
            except AdapterFehler:
                continue
        return out

    def passendes_zertifikat(self, name):
        """ID eines vorhandenen Zertifikats, das den Namen abdeckt (genau, sonst Wildcard der Elternzone), sonst None."""
        certs = self._req("GET", "/nginx/certificates")
        eltern = "*." + name.split(".", 1)[1] if "." in name else None
        for ziel in (name, eltern):
            for c in certs:
                if ziel and ziel in [d.lower() for d in c.get("domain_names", [])]:
                    return c["id"]
        return None

    def erneuern(self, zid):
        return self._req("POST", f"/nginx/certificates/{zid}/renew")

    def ich(self):
        return self._req("GET", "/users/me")


DOMAIN_RE = re.compile(r"(\*\.)?[a-z0-9]([a-z0-9-]*[a-z0-9])?(\.[a-z0-9]([a-z0-9-]*[a-z0-9])?)+")
SICHERE_META = ("dns_challenge", "dns_provider", "key_type", "reuse_key")


class NPMZertifikat:
    """Let's-Encrypt-Zertifikate in NPMplus: beantragen (DNS-Challenge über Cloudflare oder HTTP), erneuern, löschen.

    Das Cloudflare-Token geht nur im POST an NPMplus (`dns_provider_credentials`, Format
    `dns_cloudflare_api_token=…`); NPMplus legt es für die Erneuerung selbst in einer Datei ab.
    Es steht nie in einer Vorschau, im Protokoll, in Schnappschüssen oder in Fehlermeldungen."""
    system = "npm-zertifikat"

    def __init__(self, cfg, npm):
        self.cfg, self.npm = cfg, npm

    # ---- Hilfen
    def _sauber(self, text):
        t = self.cfg.cf_token
        return text.replace(t, "***") if t and text else text

    def _alle(self):
        return self.npm._req("GET", "/nginx/certificates")

    def _finde(self, zid):
        for c in self._alle():
            if c["id"] == zid:
                return c
        raise AdapterFehler(f"Zertifikat {zid} gibt es nicht", "nicht_gefunden")

    def name_von(self, zid):
        c = self._finde(zid)
        return (c.get("domain_names") or [c.get("nice_name") or str(zid)])[0]

    def _verwendet(self, zid):
        out = []
        for pfad in ("/nginx/proxy-hosts", "/nginx/redirection-hosts"):
            for h in self.npm._req("GET", pfad):
                if h.get("certificate_id") == zid:
                    out += h["domain_names"]
        return sorted(set(out))

    @staticmethod
    def _kurz(c):
        return {"id": c["id"], "domain_names": c.get("domain_names", []), "provider": c.get("provider"),
                "expires_on": c.get("expires_on"), "nice_name": c.get("nice_name"),
                "meta": {k: v for k, v in (c.get("meta") or {}).items() if k in SICHERE_META}}

    def gesund(self):
        return True, f"{len(self._alle())} Zertifikate"

    def lesen(self):
        return [self._kurz(c) for c in self._alle()]

    # ---- Planen
    def planen(self, op, name, daten):
        daten = daten or {}
        if op == "anlegen":
            doms = sorted({d.strip().lower() for d in daten.get("domains", []) if d.strip()})
            if not doms or len(doms) > 10:
                raise AdapterFehler("Ein bis zehn Namen angeben", "ungueltig")
            for d in doms:
                if not DOMAIN_RE.fullmatch(d):
                    raise AdapterFehler(f"„{d}“ ist kein gültiger Name", "ungueltig")
            art = daten.get("challenge", "dns")
            if art not in ("dns", "http"):
                raise AdapterFehler("Herausforderung muss dns oder http sein", "ungueltig")
            if art == "http" and any(d.startswith("*.") for d in doms):
                raise AdapterFehler("Wildcard-Zertifikate gehen nur per DNS-Herausforderung", "ungueltig")
            if art == "dns":
                if not self.cfg.cf_token:
                    raise AdapterFehler("Kein Cloudflare-Token für die DNS-Herausforderung hinterlegt", "token_fehlt")
                for d in doms:
                    basis = d[2:] if d.startswith("*.") else d
                    if not any(basis == z or basis.endswith("." + z) for z in self.cfg.cf_zonen):
                        raise AdapterFehler(f"{d} liegt in keiner Cloudflare-Zone des DNS-Masters", "zone_unbekannt")
            for c in self._alle():
                if sorted(x.lower() for x in c.get("domain_names", [])) == doms:
                    raise AdapterFehler(f"Für {', '.join(doms)} gibt es schon ein Zertifikat (ID {c['id']})", "existiert")
            nach = {"domains": doms, "anbieter": "Let's Encrypt", "challenge": art, "laeuft_ab": "nach etwa 90 Tagen"}
            warn = "Fordert ein echtes Zertifikat bei Let's Encrypt an (Ausstellungsgrenzen beachten)"
            s = schritt(self.system, "anlegen", doms[0], None, nach, "niedrig", warn)
            s["bestaetigung_noetig"] = False
            return [s]
        c = self._finde(int(daten.get("id", 0)))
        if op == "aendern":
            if c.get("provider") != "letsencrypt":
                raise AdapterFehler("Nur Let's-Encrypt-Zertifikate lassen sich erneuern", "ungueltig")
            vor = {"id": c["id"], "domains": c.get("domain_names", []), "gueltig_bis": c.get("expires_on")}
            s = schritt(self.system, "aendern", name, vor, {**vor, "aktion": "erneuern"}, "niedrig", None)
            s["bestaetigung_noetig"] = False
            return [s]
        if op == "loeschen":
            benutzt = self._verwendet(c["id"])
            if benutzt:
                raise AdapterFehler(f"Das Zertifikat wird noch verwendet von: {', '.join(benutzt)}", "in_benutzung")
            vor = {"id": c["id"], "domains": c.get("domain_names", []), "gueltig_bis": c.get("expires_on")}
            s = schritt(self.system, "loeschen", name, vor, None, "hoch",
                        "Nicht rückgängig zu machen: Zertifikat und Schlüssel werden gelöscht (neu beantragen geht)")
            s["bestaetigung_noetig"] = True
            return [s]
        raise AdapterFehler("Unbekannte Aktion", "ungueltig")

    # ---- Anwenden / Prüfen
    def anwenden(self, st):
        try:
            if st["op"] == "anlegen":
                n = st["nachher"]
                meta = {}
                if n["challenge"] == "dns":
                    meta = {"dns_challenge": True, "dns_provider": "cloudflare", "propagation_seconds": 30,
                            "dns_provider_credentials": "dns_cloudflare_api_token=" + self.cfg.cf_token}
                self.npm._req("POST", "/nginx/certificates", json={"provider": "letsencrypt", "domain_names": n["domains"], "meta": meta},
                              timeout=360)
            elif st["op"] == "aendern":
                self.npm._req("POST", f"/nginx/certificates/{st['vorher']['id']}/renew", timeout=360)
            else:
                self.npm._req("DELETE", f"/nginx/certificates/{st['vorher']['id']}")
        except AdapterFehler as e:
            raise AdapterFehler(self._sauber(e.meldung), e.kuerzel)

    def pruefen(self, st):
        alle = self._alle()
        if st["op"] == "loeschen":
            weg = all(c["id"] != st["vorher"]["id"] for c in alle)
            return weg, "Zertifikat entfernt" if weg else "Zertifikat noch vorhanden"
        if st["op"] == "aendern":
            c = next((x for x in alle if x["id"] == st["vorher"]["id"]), None)
            if not c:
                return False, "Zertifikat fehlt"
            neu = c.get("expires_on")
            return True, "Erneuert, neues Ablaufdatum " + str(neu) if neu != st["vorher"]["gueltig_bis"] else "Anfrage ausgeführt, Ablaufdatum unverändert (noch nicht fällig)"
        doms = sorted(st["nachher"]["domains"])
        c = next((x for x in alle if sorted(d.lower() for d in x.get("domain_names", [])) == doms), None)
        if not c:
            return False, "Zertifikat wurde nicht angelegt"
        return True, f"Zertifikat angelegt (ID {c['id']}), gültig bis {c.get('expires_on')}"

    # ---- Schnappschuss und Rückspielen (Schlüssel lassen sich nicht wiederherstellen)
    def exportieren(self, namen=None):
        alle = self.lesen()
        if namen is None:
            return {"betroffen": None, "daten": {"zertifikate": alle}}
        n = set(namen)
        return {"betroffen": sorted(n), "daten": {"zertifikate": [c for c in alle if set(c["domain_names"]) & n]}}

    def rueckschritte(self, snap):
        """Nur Neues wieder entfernen (z. B. nach fehlgeschlagener Anlage). Gelöschte Zertifikate kommen nicht zurück."""
        gesichert = {tuple(sorted(c["domain_names"])) for c in snap["daten"].get("zertifikate", [])}
        namen = set(snap["betroffen"]) if snap["betroffen"] is not None else None
        out = []
        for c in self._alle():
            key = tuple(sorted(c.get("domain_names", [])))
            if key in gesichert or (namen is not None and not (set(key) & namen)):
                continue
            try:
                out += self.planen("loeschen", key[0] if key else str(c["id"]), {"id": c["id"]})
            except AdapterFehler:
                continue
        return out
