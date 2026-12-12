import json
import os
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from dnsmaster import db  # noqa: E402
from dnsmaster.adapters.basis import AdapterFehler  # noqa: E402
from dnsmaster.config import Config  # noqa: E402

FIX = os.path.join(os.path.dirname(__file__), "fixtures")


def lade(n):
    return json.load(open(os.path.join(FIX, n)))


def cfg(**k):
    c = Config(db=":memory:", schreiben=False, notfall_token="geheim-test", sicheres_cookie=False, hintergrund=False,
               tn_ziel_ip="198.51.100.215", cf_zonen=["example.com", "example.net"], erlaubter_nutzer="admin", cname_oeffentlich="example.com",
               proxy_cname_ziele={"example.com", "example.net"}, geschuetzte_praefixe={"turn", "send", "rsend"},
               geschuetzte_namen={"dns.example.com"}, zeitzone="Europe/Berlin",
               tn={"ns1": {"url": "https://ns1.test:53443", "token": "", "pin": ""},
                   "ns2": {"url": "https://ns2.test:53443", "token": "", "pin": ""}},
               adapter_spez={r: {"typ": r} for r in ("cloudflare", "technitium", "npm", "keycloak")},
               kc_intern="https://sso.test/realms/test", kc_oeffentlich="https://sso.test/realms/test",
               oidc_auth_url="https://sso.test/realms/test/protocol/openid-connect/auth",
               oidc_token_url="https://sso.test/realms/test/protocol/openid-connect/token",
               oidc_jwks_url="https://sso.test/realms/test/protocol/openid-connect/certs")
    for a, b in k.items():
        setattr(c, a, b)
    return c


class Falsch:
    """Kleines In-Memory-System zum Testen des Schreibpfads (kein Netz)."""

    def __init__(self, system, fehler_beim_pruefen=False, fehler_beim_anwenden=False):
        self.system, self.daten, self.log = system, {}, []
        self.fehler_beim_pruefen, self.fehler_beim_anwenden = fehler_beim_pruefen, fehler_beim_anwenden

    def lesen(self):
        return dict(self.daten)

    def gesund(self):
        return True, "ok"

    def planen(self, op, name, daten):
        vor = self.daten.get(name)
        if op == "anlegen" and vor:
            raise AdapterFehler("gibt es schon", "existiert")
        if op != "anlegen" and not vor:
            raise AdapterFehler("fehlt", "nicht_gefunden")
        s = {"system": self.system, "op": op, "name": name, "vorher": vor, "nachher": daten if op != "loeschen" else None,
             "risiko": "niedrig", "warnung": None, "bestaetigung_noetig": op == "loeschen" or name.startswith("_acme"), "details": {}}
        if name.startswith("_acme"):
            s["geschuetzt"] = True
        return [s]

    def anwenden(self, s):
        self.log.append((s["op"], s["name"]))
        if self.fehler_beim_anwenden:
            raise AdapterFehler("kaputt", "adapter_fehler")
        if s["op"] == "loeschen":
            self.daten.pop(s["name"], None)
        else:
            self.daten[s["name"]] = s["nachher"]

    def pruefen(self, s):
        if self.fehler_beim_pruefen:
            return False, "Prüfung fehlgeschlagen"
        return True, "ok"

    def exportieren(self, namen=None):
        return {"betroffen": None if namen is None else sorted(namen),
                "daten": {n: v for n, v in self.daten.items() if namen is None or n in namen}}

    def rueckschritte(self, snap):
        out = []
        namen = snap["betroffen"] if snap["betroffen"] is not None else list(snap["daten"])
        for n in namen:
            g, a = snap["daten"].get(n), self.daten.get(n)
            if g is not None and a is None:
                out.append({"system": self.system, "op": "anlegen", "name": n, "vorher": None, "nachher": g, "risiko": "niedrig",
                            "warnung": None, "bestaetigung_noetig": False, "details": {}})
            elif g is not None and a != g:
                out.append({"system": self.system, "op": "aendern", "name": n, "vorher": a, "nachher": g, "risiko": "niedrig",
                            "warnung": None, "bestaetigung_noetig": False, "details": {}})
            elif g is None and a is not None:
                out.append({"system": self.system, "op": "loeschen", "name": n, "vorher": a, "nachher": None, "risiko": "niedrig",
                            "warnung": None, "bestaetigung_noetig": False, "details": {}})
        return out


@pytest.fixture
def con():
    return db.connect(":memory:")
