import json

import httpx
import pytest

from conftest import cfg, lade
from dnsmaster.adapters.basis import AdapterFehler
from dnsmaster.adapters.cloudflare import Cloudflare
from dnsmaster.adapters.npm import NPM
from dnsmaster.adapters.technitium import Technitium


# ---------------- Cloudflare
class CfFalsch:
    def __init__(self):
        self.rs = [dict(r, id=f"id{i}") for i, r in enumerate(lade("cf.json")["example.com"])]
        self.aufrufe = []

    def __call__(self, request: httpx.Request):
        pfad, m = request.url.path, request.method
        self.aufrufe.append((m, pfad))
        if pfad == "/client/v4/zones":
            return httpx.Response(200, json={"success": True, "result": [{"name": "example.com", "id": "z1"}, {"name": "example.net", "id": "z2"}, {"name": "fremd.de", "id": "z3"}]})
        if pfad.endswith("/dns_records") and m == "GET":
            q = dict(request.url.params)
            rs = [r for r in self.rs if r["name"] == q.get("name", r["name"]) and r["typ"] == q.get("type", r["typ"])] if "z1" in pfad else []
            return httpx.Response(200, json={"success": True, "result": [{"id": r["id"], "name": r["name"], "type": r["typ"], "content": r["inhalt"], "proxied": r["proxied"], "ttl": r["ttl"]} for r in rs]})
        if pfad.endswith("/dns_records") and m == "POST":
            b = json.loads(request.content)
            self.rs.append({"id": "neu", "name": b["name"], "typ": b["type"], "inhalt": b["content"], "proxied": b["proxied"], "ttl": b["ttl"], "zone": "example.com"})
            return httpx.Response(200, json={"success": True, "result": {}})
        if m == "DELETE":
            self.rs = [r for r in self.rs if r["id"] != pfad.rsplit("/", 1)[1]]
            return httpx.Response(200, json={"success": True, "result": {}})
        return httpx.Response(400, json={"success": False, "errors": [{"message": "unerwartet"}]})


def cf_adapter():
    f = CfFalsch()
    return Cloudflare(cfg(), httpx.Client(base_url="https://api.cloudflare.com/client/v4", transport=httpx.MockTransport(f))), f


def test_cf_zonen_nur_konfigurierte():
    a, _ = cf_adapter()
    assert set(a.zonen()) == {"example.com", "example.net"}


def test_cf_anlegen_planen_anwenden_pruefen():
    a, f = cf_adapter()
    s = a.planen("anlegen", "dmtest-1.example.com", {"typ": "CNAME", "inhalt": "example.com", "ttl": 1})[0]
    assert s["vorher"] is None and s["nachher"]["inhalt"] == "example.com" and s["risiko"] == "niedrig" and not s["geschuetzt"]
    a.anwenden(s)
    assert a.pruefen(s)[0]


def test_cf_doppelt_anlegen_verboten():
    a, _ = cf_adapter()
    with pytest.raises(AdapterFehler) as e:
        a.planen("anlegen", "wiki.example.com", {"typ": "CNAME", "inhalt": "example.com"})
    assert e.value.kuerzel == "existiert"


def test_cf_mail_und_apex_sind_geschuetzt():
    a, _ = cf_adapter()
    s = a.planen("loeschen", "example.com", {"typ": "A"})[0]
    assert s["geschuetzt"] and s["risiko"] == "hoch" and s["bestaetigung_noetig"]


def test_cf_fremde_zone_abgelehnt():
    a, _ = cf_adapter()
    with pytest.raises(AdapterFehler):
        a.planen("anlegen", "x.example.org", {"typ": "A", "inhalt": "1.2.3.4"})


def test_cf_loeschen_braucht_bestaetigung():
    a, _ = cf_adapter()
    s = a.planen("loeschen", "play.example.com", {"typ": "CNAME"})[0]
    assert s["bestaetigung_noetig"] and s["risiko"] == "mittel"


# ---------------- Technitium
class TnFalsch:
    """Zwei Server, Zonen-Modell: je Name eine Zone plus Sammelzone example.com."""

    def __init__(self):
        self.s = {k: {} for k in ("ns1", "ns2")}
        for k, rs in lade("tn.json").items():
            for r in rs:
                self.s[k].setdefault(r["zone"], []).append({"name": r["name"], "type": "A", "ttl": 300, "rData": {"ipAddress": r["inhalt"]}})
        self.log = []
        self.tot = None

    def get(self, url, params):
        srv = "ns1" if "ns1" in url else "ns2"
        pfad = url.split("/api/")[1]
        if srv == self.tot:
            raise httpx.ConnectError("aus")
        z = self.s[srv]
        p = params
        self.log.append((srv, pfad, {k: v for k, v in p.items() if k != "token"}))
        if pfad == "zones/list":
            return {"status": "ok", "response": {"zones": [{"name": n, "type": "Primary", "internal": False} for n in z]}}
        if pfad == "zones/records/get":
            return {"status": "ok", "response": {"records": [r for r in z.get(p["zone"], []) if p.get("listZone") or r["name"] == p["domain"]]}}
        if pfad == "zones/records/add":
            lst = z.setdefault(p["zone"], [])
            lst[:] = [r for r in lst if not (r["name"] == p["domain"] and r["type"] == p["type"])] if p.get("overwrite") == "true" else lst
            lst.append({"name": p["domain"], "type": p["type"], "ttl": 300, "rData": {"ipAddress": p.get("ipAddress")}})
            return {"status": "ok", "response": {}}
        if pfad == "zones/records/delete":
            z[p["zone"]] = [r for r in z[p["zone"]] if not (r["name"] == p["domain"] and r["type"] == p["type"])]
            return {"status": "ok", "response": {}}
        if pfad == "zones/delete":
            z.pop(p["zone"])
            return {"status": "ok", "response": {}}
        return {"status": "error", "errorMessage": "?"}


class Client:
    def __init__(self, f):
        self.f = f

    def get(self, url, params=None):
        f = self.f
        d = f.get(url, params or {})

        class R:
            def json(self_):
                return d
        return R()


def tn_adapter():
    f = TnFalsch()
    c = cfg()
    c.tn["ns1"].update(token="t", url="https://ns1.test:1")
    c.tn["ns2"].update(token="t", url="https://ns2.test:1")
    c.tn["ns1"]["url"], c.tn["ns2"]["url"] = "https://ns1.test:1", "https://ns2.test:1"
    return Technitium(c, {"ns1": Client(f), "ns2": Client(f)}), f


def test_tn_neuer_name_geht_in_die_sammelzone():
    a, f = tn_adapter()
    s = a.planen("anlegen", "dmtest-x.example.com", {"typ": "A", "ip": "198.51.100.215"})[0]
    assert s["details"]["zonen"] == {"ns1": "example.com", "ns2": "example.com"} and not s["details"]["einzelzone"]
    a.anwenden(s)
    assert a.pruefen(s)[0]
    assert any(r["name"] == "dmtest-x.example.com" for r in f.s["ns2"]["example.com"])


def test_tn_bestehende_einzelzone_wird_dort_geaendert():
    a, f = tn_adapter()
    s = a.planen("aendern", "sso.example.com", {"typ": "A", "ip": "198.51.100.99"})[0]
    assert s["details"]["einzelzone"] and s["details"]["zonen"]["ns1"] == "sso.example.com"
    a.anwenden(s)
    assert a.pruefen(s)[0]
    assert f.s["ns1"]["sso.example.com"][0]["rData"]["ipAddress"] == "198.51.100.99"


def test_tn_loeschen_einzelzone_warnt():
    a, _ = tn_adapter()
    s = a.planen("loeschen", "matrix.example.com", None)[0]
    assert s["warnung"] and s["bestaetigung_noetig"]


def test_tn_ein_server_aus_gibt_klaren_fehler():
    a, f = tn_adapter()
    f.tot = "ns2"
    with pytest.raises(AdapterFehler) as e:
        a.planen("anlegen", "dmtest-y.example.com", {"typ": "A", "ip": "1.1.1.1"})
    assert "ns2" in e.value.meldung


def test_tn_abweichende_server_werden_erkannt():
    a, f = tn_adapter()
    s = a.planen("anlegen", "dmtest-z.example.com", {"typ": "A", "ip": "198.51.100.215"})[0]
    a.anwenden(s)
    f.s["ns2"]["example.com"][-1]["rData"]["ipAddress"] = "9.9.9.9"
    ok, text = a.pruefen(s)
    assert not ok and "weichen" in text


def test_tn_rueckschritte_stellen_wieder_her():
    a, f = tn_adapter()
    snap = a.exportieren({"sso.example.com"})
    a.anwenden(a.planen("aendern", "sso.example.com", {"typ": "A", "ip": "198.51.100.99"})[0])
    for r in a.rueckschritte(snap):
        a.anwenden(r)
    assert f.s["ns2"]["sso.example.com"][0]["rData"]["ipAddress"] == "198.51.100.215"


def test_tn_ohne_pin_wird_verweigert():
    c = cfg()
    c.tn["ns1"].update(token="t", pin="")
    with pytest.raises(AdapterFehler) as e:
        Technitium(c)._call("ns1", "zones/list")
    assert e.value.kuerzel == "pin_fehlt"


# ---------------- NPM
class NpmFalsch:
    def __init__(self):
        n = lade("npm.json")
        self.hosts, self.listen = n["hosts"], n["listen"]
        self.angelegt = []

    def __call__(self, request: httpx.Request):
        p, m = request.url.path, request.method
        if p.endswith("/tokens"):
            return httpx.Response(200, json={"expires": "x"})
        if p.endswith("/nginx/proxy-hosts") and m == "GET":
            return httpx.Response(200, json=self.hosts)
        if p.endswith("/nginx/access-lists"):
            return httpx.Response(200, json=self.listen)
        if p.endswith("/nginx/certificates"):
            return httpx.Response(200, json=[{"id": 2}, {"id": 3}])
        if p.endswith("/nginx/proxy-hosts") and m == "POST":
            b = json.loads(request.content)
            self.angelegt.append(b)
            self.hosts.append({"id": 99, "domain_names": b["domain_names"], "forward_scheme": b["forward_scheme"], "forward_host": b["forward_host"],
                               "forward_port": b["forward_port"], "certificate_id": b["certificate_id"], "ssl_forced": b["ssl_forced"], "enabled": True,
                               "access_list_id": 0, "npmplus_access_list_type": b["npmplus_access_list_type"],
                               "npmplus_access_list_ids": b["npmplus_access_list_ids"], "allow_websocket_upgrade": True})
            return httpx.Response(201, json={})
        if m == "DELETE":
            self.hosts = [h for h in self.hosts if h["id"] != int(p.rsplit("/", 1)[1])]
            return httpx.Response(200, json=True)
        return httpx.Response(404, json={"error": {"message": "?"}})


def npm_adapter():
    f = NpmFalsch()
    return NPM(cfg(), httpx.Client(base_url="https://n/api", transport=httpx.MockTransport(f))), f


def test_npm_zugriff_lesen_wie_in_nginx():
    a, f = npm_adapter()
    listen = f.listen
    h = {x["domain_names"][0]: x for x in f.hosts}
    assert NPM.zugriff_von(h["budget.example.com"], listen) == "nur-lan"
    assert NPM.zugriff_von(h["wiki.example.com"], listen) == "offen"


def test_npm_anlegen_nur_lan_setzt_custom_und_liste():
    a, f = npm_adapter()
    s = a.planen("anlegen", "dmtest-n.example.com", {"ziel_host": "198.51.100.111", "ziel_port": 8780, "zugriff": "nur-lan", "zertifikat_id": 2})[0]
    a.anwenden(s)
    b = f.angelegt[0]
    assert b["npmplus_access_list_type"] == "custom" and b["npmplus_access_list_ids"] == [1] and "access_list_id" not in b
    assert a.pruefen(s)[0]


def test_npm_oeffnen_eines_lan_hosts_ist_hohes_risiko():
    a, _ = npm_adapter()
    s = a.planen("aendern", "budget.example.com", {"ziel_host": "198.51.100.191", "ziel_port": 5006, "zugriff": "offen"})[0]
    assert s["risiko"] == "hoch" and s["bestaetigung_noetig"]


def test_npm_loeschen():
    a, f = npm_adapter()
    s = a.planen("loeschen", "video.example.com", None)[0]
    assert s["bestaetigung_noetig"]
    a.anwenden(s)
    assert a.pruefen(s)[0]


@pytest.mark.parametrize("daten", [{"ziel_host": "h", "ziel_port": 70000}, {"ziel_host": "h", "ziel_port": "x"}, {"ziel_host": "bad host!", "ziel_port": 80},
                                   {"ziel_host": "h", "ziel_port": 80, "zertifikat_id": 9999}, {"ziel_host": "h", "ziel_port": 80, "zugriff": "irgendwie"},
                                   {"ziel_host": "h", "ziel_port": 80, "schema": "ftp"}, {"ziel_port": 80}])
def test_npm_ungueltige_daten_werden_vor_dem_schreiben_abgelehnt(daten):
    a, f = npm_adapter()
    with pytest.raises(AdapterFehler) as e:
        a.planen("anlegen", "dmtest-q.example.com", daten)
    assert e.value.kuerzel == "ungueltig" and not f.angelegt


def test_npm_ungueltiger_name():
    a, _ = npm_adapter()
    with pytest.raises(AdapterFehler):
        a.planen("anlegen", "Böse Name!", {"ziel_host": "h", "ziel_port": 80})
