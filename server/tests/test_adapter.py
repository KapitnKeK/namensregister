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


# ---------------- Technitium (Zonenmodell: example.com + lan.example.com, ns1 Primär, ns2 [und ns3] Sekundär)
class TnFalsch:
    """Server mit je zwei Zonen. Geschrieben werden darf NUR auf dem Primärserver ns1, Zonen werden nie angelegt oder gelöscht.
    uebertragung: 'sofort' (Zonenübertragung gleich) · 'haengt' (kommt nicht) · 'per_resync' (erst nach zones/resync)."""

    def __init__(self, uebertragung="sofort", server=("ns1", "ns2")):
        self.server = server
        self.serie = {s: {"example.com": 30, "lan.example.com": 89} for s in server}
        self.z = {s: {} for s in server}
        for r in lade("tn.json")["ns1"]:
            self.z["ns1"].setdefault(r["zone"], []).append({"name": r["name"], "type": r["typ"], "ttl": 300, "rData": {"ipAddress": r["inhalt"]}})
        for zn in self.z["ns1"]:
            self.z["ns1"][zn] += [{"name": zn, "type": "NS", "ttl": 3600, "rData": {"nameServer": "ns1.example.com"}},
                                  {"name": zn, "type": "SOA", "ttl": 900, "rData": {"serial": 30}}]
        for s in server[1:]:
            self.z[s] = {k: [dict(r) for r in v] for k, v in self.z["ns1"].items()}
        self.log, self.tot, self.uebertragung = [], None, uebertragung

    def uebertragen(self):
        for s in self.server[1:]:
            self.z[s] = {k: [dict(r) for r in v] for k, v in self.z["ns1"].items()}
            self.serie[s] = dict(self.serie["ns1"])

    def get(self, url, params):
        srv = next(s for s in self.server if f"//{s}." in url)
        pfad = url.split("/api/")[1]
        if srv == self.tot:
            raise httpx.ConnectError("aus")
        p = params
        self.log.append((srv, pfad, {k: v for k, v in p.items() if k != "token"}))
        z = self.z[srv]
        if pfad in ("zones/delete", "zones/create", "zones/options/set"):
            raise AssertionError("Zonen werden nie angelegt, gelöscht oder umgestellt")
        if pfad in ("zones/records/add", "zones/records/delete") and srv != "ns1":
            raise AssertionError("auf einem Sekundärserver darf nicht geschrieben werden")
        if pfad == "zones/list":
            return {"status": "ok", "response": {"zones": [{"name": n, "type": "Primary" if srv == "ns1" else "Secondary", "internal": False,
                                                          "soaSerial": self.serie[srv][n], "isExpired": None if srv == "ns1" else False,
                                                          "syncFailed": None if srv == "ns1" else False} for n in z]}}
        if pfad == "zones/records/get":
            if p["zone"] not in z:
                return {"status": "error", "errorMessage": "Zone fehlt"}
            return {"status": "ok", "response": {"records": [r for r in z[p["zone"]] if p.get("listZone") or r["name"] == p["domain"]]}}
        if pfad == "zones/records/add":
            lst = z[p["zone"]]
            lst[:] = [r for r in lst if not (r["name"] == p["domain"] and r["type"] == p["type"])] if p.get("overwrite") == "true" else lst
            lst.append({"name": p["domain"], "type": p["type"], "ttl": 300,
                        "rData": {"ipAddress": p.get("ipAddress")} if p["type"] != "CNAME" else {"cname": p.get("cname")}})
            self.serie["ns1"][p["zone"]] += 1
            if self.uebertragung == "sofort":
                self.uebertragen()
            return {"status": "ok", "response": {}}
        if pfad == "zones/records/delete":
            z[p["zone"]] = [r for r in z[p["zone"]] if not (r["name"] == p["domain"] and r["type"] == p["type"])]
            self.serie["ns1"][p["zone"]] += 1
            if self.uebertragung == "sofort":
                self.uebertragen()
            return {"status": "ok", "response": {}}
        if pfad == "zones/resync":
            if self.uebertragung == "per_resync":
                self.uebertragen()
            return {"status": "ok", "response": {}}
        return {"status": "error", "errorMessage": "?"}


class Client:
    def __init__(self, f):
        self.f = f

    def get(self, url, params=None):
        d = self.f.get(url, params or {})

        class R:
            def json(self_):
                return d
        return R()


def tn_adapter(uebertragung="sofort", warten=0, server=("ns1", "ns2"), **cfg_extra):
    f = TnFalsch(uebertragung, server)
    c = cfg(tn_warten=warten, tn_schritt=1, tn_primaer="ns1", **cfg_extra)
    c.tn = {s: {"url": f"https://{s}.test:1", "token": "t", "pin": ""} for s in server}
    return Technitium(c, {s: Client(f) for s in server}, schlafen=lambda s: None), f


def schreibt(f, srv="ns2"):
    return [x for x in f.log if x[0] == srv and x[1] in ("zones/records/add", "zones/records/delete")]


def test_tn_neue_namen_gehen_in_ihre_zone_und_nur_auf_den_primaer():
    a, f = tn_adapter()
    for name, zone in (("dmtest-x.example.com", "example.com"), ("dmtest-y.lan.example.com", "lan.example.com")):
        s = a.planen("anlegen", name, {"typ": "A", "ip": "198.51.100.215"})[0]
        assert s["details"]["zone"] == zone and s["details"]["server"] == "ns1"
        a.anwenden(s)
        ok, text = a.pruefen(s)
        assert ok and "Alle Server" in text
        assert any(r["name"] == name for r in f.z["ns2"][zone])          # per Zonenübertragung angekommen
    assert not schreibt(f, "ns2") and len(schreibt(f, "ns1")) == 2


def test_tn_keine_neue_zone_fuer_fremde_namen():
    a, f = tn_adapter()
    with pytest.raises(AdapterFehler) as e:
        a.planen("anlegen", "dmtest-q.fremd.de", {"typ": "A", "ip": "198.51.100.1"})
    assert e.value.kuerzel == "zone_unbekannt"
    assert not any(x[1] in ("zones/create", "zones/delete") for x in f.log)


def test_tn_aendern_im_eintrag_der_zone():
    a, f = tn_adapter()
    s = a.planen("aendern", "sso.example.com", {"typ": "A", "ip": "198.51.100.99"})[0]
    assert s["details"]["zone"] == "example.com" and s["vorher"]["inhalt"]
    a.anwenden(s)
    assert a.pruefen(s)[0]
    assert [r for r in f.z["ns2"]["example.com"] if r["name"] == "sso.example.com" and r["type"] == "A"][0]["rData"]["ipAddress"] == "198.51.100.99"


def test_tn_loeschen_entfernt_nur_den_eintrag_nie_die_zone():
    a, f = tn_adapter()
    s = a.planen("loeschen", "matrix.example.com", None)[0]
    assert s["bestaetigung_noetig"] and s["risiko"] == "mittel" and not s["warnung"]
    a.anwenden(s)
    ok, text = a.pruefen(s)
    assert ok and "entfernt" in text
    assert "example.com" in f.z["ns1"] and not any(r["name"] == "matrix.example.com" for r in f.z["ns2"]["example.com"])
    assert not any(x[1] == "zones/delete" for x in f.log)


def test_tn_planen_braucht_den_eintrag_auf_dem_primaer_nicht_auf_dem_sekundaer():
    a, f = tn_adapter()
    f.z["ns2"]["example.com"] = [r for r in f.z["ns2"]["example.com"] if r["name"] != "sso.example.com"]     # ns2 hinkt hinterher
    s = a.planen("aendern", "sso.example.com", {"typ": "A", "ip": "198.51.100.99"})[0]
    assert s["vorher"]["inhalt"]


def test_tn_haengt_der_sekundaer_wird_gemeldet_aber_nicht_zurueckgerollt():
    a, f = tn_adapter(uebertragung="haengt", warten=4)
    s = a.planen("anlegen", "dmtest-h.example.com", {"typ": "A", "ip": "198.51.100.215"})[0]
    a.anwenden(s)
    ok, text = a.pruefen(s)
    assert ok and "übernimmt noch" in text and "Serie" in text                           # richtig auf ns1, ns2 folgt noch
    assert any(r["name"] == "dmtest-h.example.com" for r in f.z["ns1"]["example.com"])
    assert sum(1 for x in f.log if x[1] == "zones/resync") == 1                           # Übertragung wurde einmal angestoßen


def test_tn_resync_stoesst_uebertragung_an():
    a, f = tn_adapter(uebertragung="per_resync", warten=4)
    s = a.planen("anlegen", "dmtest-r.lan.example.com", {"typ": "A", "ip": "198.51.100.50"})[0]
    a.anwenden(s)
    ok, text = a.pruefen(s)
    assert ok and "Alle Server" in text and any(x[1] == "zones/resync" for x in f.log)
    assert not schreibt(f, "ns2")


def test_tn_fehler_auf_dem_primaer_wird_nicht_schoengeredet():
    a, f = tn_adapter()
    s = a.planen("anlegen", "dmtest-f.example.com", {"typ": "A", "ip": "198.51.100.215"})[0]
    ok, text = a.pruefen(s)                                                              # nichts geschrieben
    assert not ok and "ns1" in text


def test_tn_sekundaer_aus_beim_pruefen_haelt_die_aenderung():
    a, f = tn_adapter(uebertragung="haengt", warten=2)
    s = a.planen("anlegen", "dmtest-a.example.com", {"typ": "A", "ip": "198.51.100.215"})[0]
    a.anwenden(s)
    f.tot = "ns2"
    ok, text = a.pruefen(s)
    assert ok and "übernimmt noch" in text


def test_tn_lesen_mit_sekundaer_aus_gibt_klaren_fehler():
    a, f = tn_adapter()
    f.tot = "ns2"
    with pytest.raises(AdapterFehler) as e:
        a.lesen()
    assert "ns2" in e.value.meldung


def test_tn_lesen_haengt_serien_an():
    a, _ = tn_adapter()
    r = a.lesen()
    assert {x["zone"] for x in r["ns1"]} == {"example.com", "lan.example.com"} and {x["zone_typ"] for x in r["ns2"]} == {"Secondary"}
    assert all(x["serien"] == {"ns1": 30, "ns2": 30} for x in r["ns1"] if x["zone"] == "example.com")


def test_tn_hinterher_erkennt_laufende_uebertragung():
    a, f = tn_adapter()
    assert a.hinterher() == {}
    f.serie["ns1"]["example.com"] = 31                                                   # Primär ist weiter als Sekundär
    assert a.hinterher() == {"ns2": ["example.com"]}
    assert "Zonenübertragung läuft" in a.gesund()[1]


def test_tn_schreiben_auf_sekundaer_ist_technisch_verboten():
    a, f = tn_adapter()
    for pfad in ("zones/records/add", "zones/records/delete", "zones/create", "zones/delete", "zones/options/set"):
        with pytest.raises(AdapterFehler) as e:
            a._call("ns2", pfad, zone="example.com")
        assert e.value.kuerzel == "technitium_sekundaer"
    assert not schreibt(f, "ns2")
    assert a._call("ns2", "zones/resync", zone="example.com") == {}                      # nur die Übertragung anstoßen ist erlaubt


def test_tn_mehrere_sekundaerserver_und_andere_primaerkennung():
    a, f = tn_adapter(server=("ns1", "ns2", "ns3"))
    assert a.primaer == "ns1" and a.sekundaer == ("ns2", "ns3")
    s = a.planen("anlegen", "dmtest-m.example.com", {"typ": "A", "ip": "198.51.100.215"})[0]
    a.anwenden(s)
    assert a.pruefen(s)[0] and not schreibt(f, "ns2") and not schreibt(f, "ns3")
    assert all(any(r["name"] == "dmtest-m.example.com" for r in f.z[x]["example.com"]) for x in ("ns2", "ns3"))
    c = cfg(tn_primaer="ns2")
    c.tn = {s: {"url": "u", "token": "t", "pin": ""} for s in ("ns1", "ns2")}
    assert Technitium(c).primaer == "ns2" and Technitium(c).sekundaer == ("ns1",)


def test_tn_zonenliste_begrenzt_was_angefasst_wird():
    a, f = tn_adapter(tn_zonen=["lan.example.com"])
    with pytest.raises(AdapterFehler) as e:                              # example.com ist nicht freigegeben
        a.planen("anlegen", "dmtest-z.example.com", {"typ": "A", "ip": "198.51.100.1"})
    assert e.value.kuerzel == "zone_unbekannt"
    assert {x["zone"] for x in a.lesen()["ns1"]} == {"lan.example.com"}
    assert a.planen("anlegen", "dmtest-z.lan.example.com", {"typ": "A", "ip": "198.51.100.1"})[0]["details"]["zone"] == "lan.example.com"


def test_tn_ungueltige_daten_werden_abgelehnt():
    a, _ = tn_adapter()
    for name, d in (("dmtest-b.example.com", {"typ": "A", "ip": "999.1.1.1"}), ("kein name", {"typ": "A", "ip": "1.1.1.1"}),
                    ("dmtest-c.example.com", {"typ": "TXT", "inhalt": "x"}), ("dmtest-d.example.com", {"typ": "A", "ip": "1.1.1.1", "ttl": 0})):
        with pytest.raises(AdapterFehler) as e:
            a.planen("anlegen", name, d)
        assert e.value.kuerzel in ("ungueltig", "zone_unbekannt"), name


def test_tn_rueckschritte_stellen_wieder_her():
    a, f = tn_adapter()
    snap = a.exportieren({"sso.example.com"})
    alt = snap["daten"]["ns1"][0]["inhalt"]
    a.anwenden(a.planen("aendern", "sso.example.com", {"typ": "A", "ip": "198.51.100.99"})[0])
    for r in a.rueckschritte(snap):
        a.anwenden(r)
    assert [r for r in f.z["ns2"]["example.com"] if r["name"] == "sso.example.com" and r["type"] == "A"][0]["rData"]["ipAddress"] == alt


def test_tn_gesamtexport_enthaelt_zonen_roh_und_serien():
    a, _ = tn_adapter()
    ex = a.exportieren()
    assert set(ex["zonen_roh"]) == {"example.com", "lan.example.com"} and ex["serien"]["ns1"]["example.com"] == 30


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
