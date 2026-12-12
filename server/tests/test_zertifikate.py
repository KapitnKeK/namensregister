import json

import pytest

from conftest import cfg
from dnsmaster import db
from dnsmaster.adapters.basis import AdapterFehler
from dnsmaster.adapters.npm import NPM, NPMZertifikat
from dnsmaster.schreiben import Fehler, Schreiber

TOKEN = "cf-geheimes-token-1234567890"


class FakeNpm:
    """Mini-NPMplus: Zertifikate und Hosts im Speicher; merkt sich die gesendeten Körper."""

    def __init__(self, fehler_text=None):
        self.certs = [{"id": 2, "provider": "letsencrypt", "domain_names": ["example.com", "*.example.com"], "expires_on": "2027-03-01 10:00:00",
                       "nice_name": "example.com", "meta": {"dns_challenge": True, "dns_provider": "cloudflare"}}]
        self.hosts = [{"id": 1, "domain_names": ["wiki.example.com"], "certificate_id": 2}]
        self.log, self.naechste, self.fehler_text = [], 10, fehler_text
        self.zugriff = None

    def _req(self, m, pfad, **kw):
        self.log.append((m, pfad, kw))
        if self.fehler_text and m in ("POST", "DELETE"):
            raise AdapterFehler("NPMplus: " + self.fehler_text, "npm_fehler")
        if pfad == "/nginx/certificates" and m == "GET":
            return json.loads(json.dumps(self.certs))
        if pfad == "/nginx/proxy-hosts" and m == "GET":
            return self.hosts
        if pfad == "/nginx/redirection-hosts":
            return []
        if pfad == "/nginx/certificates" and m == "POST":
            b = kw["json"]
            self.certs.append({"id": self.naechste, "provider": b["provider"], "domain_names": b["domain_names"],
                               "expires_on": "2027-06-01 10:00:00", "nice_name": b["domain_names"][0], "meta": {"dns_challenge": True, "dns_provider": "cloudflare"}})
            self.naechste += 1
            return {}
        if m == "DELETE":
            zid = int(pfad.rsplit("/", 1)[1])
            self.certs = [c for c in self.certs if c["id"] != zid]
            return {}
        if pfad.endswith("/renew"):
            return {}
        raise AssertionError((m, pfad))


def bauen(**k):
    c = cfg(cf_token=TOKEN, cf_zonen=["example.com"], schreiben=True)
    npm = FakeNpm(**k)
    z = NPMZertifikat(c, npm)
    con = db.connect(":memory:")
    ad = {"npm-zertifikat": z, "npm": npm, "technitium": None, "cloudflare": None}
    return z, npm, Schreiber(c, con, ad), con


def test_anlegen_plan_zeigt_kein_token_und_prueft_eingaben():
    z, npm, _, _ = bauen()
    st = z.planen("anlegen", "x.example.com", {"domains": ["x.example.com", "*.x.example.com"], "challenge": "dns"})[0]
    assert TOKEN not in json.dumps(st) and st["nachher"]["domains"] == ["*.x.example.com", "x.example.com"]
    for bad, msg in ((["x.example.com", "kein name"], "gültig"), ([], "Ein bis zehn"), (["x.fremd.de"], "Cloudflare-Zone")):
        with pytest.raises(AdapterFehler) as e:
            z.planen("anlegen", "x", {"domains": bad, "challenge": "dns"})
        assert msg in e.value.meldung
    with pytest.raises(AdapterFehler) as e:
        z.planen("anlegen", "x", {"domains": ["*.x.example.com"], "challenge": "http"})
    assert "Wildcard" in e.value.meldung
    with pytest.raises(AdapterFehler) as e:
        z.planen("anlegen", "x", {"domains": ["*.example.com", "example.com"]})
    assert e.value.kuerzel == "existiert"


def test_ohne_token_keine_dns_herausforderung():
    z, _, _, _ = bauen()
    z.cfg.cf_token = ""
    with pytest.raises(AdapterFehler) as e:
        z.planen("anlegen", "x", {"domains": ["x.example.com"], "challenge": "dns"})
    assert e.value.kuerzel == "token_fehlt"
    assert z.planen("anlegen", "x", {"domains": ["x.example.com"], "challenge": "http"})        # HTTP braucht es nicht


def test_anlegen_sendet_token_nur_an_npm_und_prueft():
    z, npm, s, con = bauen()
    v = s.zertifikat_vorschau({"aktion": "anlegen", "domains": ["dmtest-c.example.com"]}, "t")
    assert TOKEN not in json.dumps(v) and v["schritte"][0]["system"] == "npm-zertifikat"
    r = s.anwenden(v["vorschau_id"], None, "t")
    assert r["ergebnis"] == "ok" and "dmtest-c.example.com" in r["schritte"][0]["pruefung"] or "angelegt" in r["schritte"][0]["pruefung"]
    post = next(kw for m, p, kw in npm.log if m == "POST")["json"]
    assert post["meta"]["dns_provider_credentials"] == "dns_cloudflare_api_token=" + TOKEN and post["meta"]["dns_provider"] == "cloudflare"
    # nichts davon im Protokoll, in Vorschauen oder Schnappschüssen
    for tabelle in ("protokoll", "vorschauen", "schnappschuesse"):
        assert TOKEN not in json.dumps([dict(x) for x in con.execute(f"SELECT * FROM {tabelle}")])


def test_npm_fehler_mit_token_wird_geschwaerzt():
    z, _, s, _ = bauen(fehler_text="certbot: bad credentials " + TOKEN)
    v = s.zertifikat_vorschau({"aktion": "anlegen", "domains": ["dmtest-d.example.com"]}, "t")
    r = s.anwenden(v["vorschau_id"], None, "t")
    assert r["ergebnis"] in ("zurueckgerollt", "fehler")
    assert TOKEN not in json.dumps(r)


def test_fehlgeschlagene_anlage_wird_zurueckgerollt_neues_zertifikat_verschwindet(monkeypatch):
    z, npm, s, _ = bauen()
    monkeypatch.setattr(z, "pruefen", lambda st: (False, "Prüfung fehlgeschlagen"))
    v = s.zertifikat_vorschau({"aktion": "anlegen", "domains": ["dmtest-e.example.com"]}, "t")
    r = s.anwenden(v["vorschau_id"], None, "t")
    assert r["ergebnis"] == "zurueckgerollt"
    assert [c["id"] for c in npm.certs] == [2]


def test_loeschen_nur_ungenutzt_und_mit_namen():
    z, npm, s, _ = bauen()
    with pytest.raises(Fehler) as e:
        s.zertifikat_vorschau({"aktion": "loeschen", "id": 2}, "t")          # wird von wiki.example.com benutzt
    assert e.value.kuerzel == "in_benutzung" and e.value.status == 409
    npm.certs.append({"id": 7, "provider": "letsencrypt", "domain_names": ["frei.example.com"], "expires_on": "2027-01-01 00:00:00", "meta": {}})
    v = s.zertifikat_vorschau({"aktion": "loeschen", "id": 7}, "t")
    assert v["bestaetigung_text"] == "frei.example.com" and v["schritte"][0]["risiko"] == "hoch"
    with pytest.raises(Fehler):
        s.anwenden(v["vorschau_id"], None, "t")
    assert s.anwenden(v["vorschau_id"], "frei.example.com", "t")["ergebnis"] == "ok"
    assert [c["id"] for c in npm.certs] == [2]


def test_erneuern_und_unbekannte_aktion():
    z, npm, s, _ = bauen()
    v = s.zertifikat_vorschau({"aktion": "erneuern", "id": 2}, "t")
    assert v["schritte"][0]["op"] == "aendern" and v["bestaetigung_text"] is None
    assert s.anwenden(v["vorschau_id"], None, "t")["ergebnis"] == "ok"
    assert any(p.endswith("/2/renew") for m, p, kw in npm.log)
    with pytest.raises(Fehler):
        s.zertifikat_vorschau({"aktion": "zaubern"}, "t")
    with pytest.raises(Fehler) as e:
        s.zertifikat_vorschau({"aktion": "erneuern", "id": 99}, "t")
    assert e.value.status == 404


def test_exportieren_hat_keine_geheimnisse():
    z, npm, _, _ = bauen()
    npm.certs[0]["meta"]["dns_provider_credentials"] = "dns_cloudflare_api_token=" + TOKEN
    assert TOKEN not in json.dumps(z.exportieren(None))


def test_passendes_zertifikat_findet_wildcard():
    npm = FakeNpm()
    n = NPM(cfg(), client=None)
    n._req = npm._req
    assert n.passendes_zertifikat("foo.example.com") == 2 and n.passendes_zertifikat("foo.fremd.de") is None
    assert n.passendes_zertifikat("example.com") == 2
