import pytest

from conftest import Falsch, cfg
from dnsmaster.schreiben import Fehler, Schreiber


def aufbau(con, schreiben=True, **kw):
    ad = {"technitium": Falsch("technitium", **kw.get("tn", {})), "npm": Falsch("npm", **kw.get("npm", {})), "cloudflare": Falsch("cloudflare")}
    return Schreiber(cfg(schreiben=schreiben), con, ad), ad


def anlegen(name="dmtest-a.example.com"):
    return [{"system": "technitium", "op": "anlegen", "name": name, "daten": {"ip": "1.1.1.1"}},
            {"system": "npm", "op": "anlegen", "name": name, "daten": {"ziel": "x"}}]


def test_vorschau_schreibt_nichts_und_sortiert_intern_zuerst(con):
    s, ad = aufbau(con)
    v = s.vorschau(list(reversed(anlegen())), "t")
    assert [x["system"] for x in v["schritte"]] == ["technitium", "npm"]
    assert ad["technitium"].daten == {} and ad["npm"].daten == {}
    assert v["vorschau_id"].startswith("v-")


def test_anwenden_schreibt_prueft_protokolliert_und_macht_verwaltet(con):
    s, ad = aufbau(con)
    v = s.vorschau(anlegen(), "t")
    r = s.anwenden(v["vorschau_id"], None, "t")
    assert r["ergebnis"] == "ok" and all(x["ok"] for x in r["schritte"])
    assert "dmtest-a.example.com" in ad["npm"].daten
    assert con.execute("SELECT COUNT(*) c FROM protokoll WHERE ergebnis='ok' AND aktion='anlegen'").fetchone()["c"] == 2
    assert con.execute("SELECT COUNT(*) c FROM schnappschuesse").fetchone()["c"] == 2          # je System vorher gesichert
    assert con.execute("SELECT wert FROM verwaltet WHERE name='dmtest-a.example.com'").fetchone()["wert"] == 1


def test_lesemodus_verweigert_anwenden(con):
    s, ad = aufbau(con, schreiben=False)
    v = s.vorschau(anlegen(), "t")
    with pytest.raises(Fehler) as e:
        s.anwenden(v["vorschau_id"], None, "t")
    assert e.value.status == 403 and e.value.kuerzel == "schreiben_aus"
    assert ad["npm"].daten == {}


def test_pruefung_schlaegt_fehl_dann_wird_zurueckgerollt(con):
    s, ad = aufbau(con, npm={"fehler_beim_pruefen": True})
    v = s.vorschau(anlegen(), "t")
    r = s.anwenden(v["vorschau_id"], None, "t")
    assert r["ergebnis"] == "zurueckgerollt"
    assert ad["technitium"].daten == {} and ad["npm"].daten == {}             # beides wieder weg
    assert any(x["ok"] is False for x in r["schritte"])


def test_fehler_beim_anwenden_wird_auch_zurueckgerollt(con):
    s, ad = aufbau(con, npm={"fehler_beim_anwenden": True})
    v = s.vorschau(anlegen(), "t")
    r = s.anwenden(v["vorschau_id"], None, "t")
    assert r["ergebnis"] in ("zurueckgerollt", "fehler") and ad["technitium"].daten == {}


def test_vorschau_nur_einmal_nutzbar(con):
    s, _ = aufbau(con)
    v = s.vorschau(anlegen(), "t")
    s.anwenden(v["vorschau_id"], None, "t")
    with pytest.raises(Fehler) as e:
        s.anwenden(v["vorschau_id"], None, "t")
    assert e.value.kuerzel == "vorschau_benutzt"


def test_abgelaufene_vorschau(con):
    s, _ = aufbau(con)
    v = s.vorschau(anlegen(), "t")
    con.execute("UPDATE vorschauen SET gueltig_bis='2000-01-01T00:00:00+00:00'")
    with pytest.raises(Fehler) as e:
        s.anwenden(v["vorschau_id"], None, "t")
    assert e.value.status == 410


def test_aendern_ist_ohne_verwaltet_erlaubt(con):
    s, ad = aufbau(con)
    ad["npm"].daten["echt.example.com"] = {"x": 1}
    v = s.vorschau([{"system": "npm", "op": "aendern", "name": "echt.example.com", "daten": {"x": 2}}], "t")
    assert v["schritte"][0]["vorher"] == {"x": 1} and v["geschuetzt"] is False
    assert s.anwenden(v["vorschau_id"], None, "t")["ergebnis"] == "ok"
    assert ad["npm"].daten["echt.example.com"] == {"x": 2}


def test_dns_master_selbst_und_apex_sind_geschuetzt(con):
    s, ad = aufbau(con)
    for n in ("dns.example.com", "example.com", "_acme-challenge.x.example.com"):
        ad["npm"].daten[n] = {"x": 1}
        v = s.vorschau([{"system": "npm", "op": "aendern", "name": n, "daten": {"x": 2}}], "t")
        st = v["schritte"][0]
        assert v["geschuetzt"] and st["risiko"] == "hoch" and st["bestaetigung_noetig"] and st["warnung"].startswith("Geschützt")
        with pytest.raises(Fehler) as e:
            s.anwenden(v["vorschau_id"], "falsch", "t")
        assert e.value.kuerzel == "bestaetigung"
        assert s.anwenden(v["vorschau_id"], n, "t")["ergebnis"] == "ok"


def test_schreibschalter_aus_dann_kein_anwenden_auch_bei_env_ein(con):
    s, ad = aufbau(con, schreiben=True)
    from dnsmaster import db
    db.setze_einstellung(con, "schreiben", False)            # Schalter in der Oberfläche gewinnt
    v = s.vorschau(anlegen(), "t")
    with pytest.raises(Fehler) as e:
        s.anwenden(v["vorschau_id"], None, "t")
    assert e.value.kuerzel == "schreiben_aus" and ad["npm"].daten == {}


def test_neuer_dienst_arten_und_ueberspringen(con):
    s, ad = aufbau(con)
    d = {"name": "dmtest-n.example.com", "ziel_host": "10.0.0.5", "ziel_port": 8080}
    v = s.neuer_dienst({**d, "art": "intern"}, "t")
    assert [x["system"] for x in v["schritte"]] == ["technitium", "npm"]
    assert v["schritte"][0]["nachher"]["ip"] == "198.51.100.215" and v["uebersprungen"] == []
    assert [x["system"] for x in s.neuer_dienst({**d, "art": "oeffentlich"}, "t")["schritte"]] == ["npm", "cloudflare"]
    assert [x["system"] for x in s.neuer_dienst({**d, "art": "beides"}, "t")["schritte"]] == ["technitium", "npm", "cloudflare"]
    ad["technitium"].daten["dmtest-n.example.com"] = {"ip": "x"}                  # gibt es schon → wird übersprungen
    v = s.neuer_dienst({**d, "art": "beides"}, "t")
    assert [x["system"] for x in v["schritte"]] == ["npm", "cloudflare"] and v["uebersprungen"] == ["technitium: gibt es schon"]
    with pytest.raises(Fehler):
        s.neuer_dienst({**d, "art": "geheim"}, "t")


def test_neuer_dienst_komplett_anwenden_und_rueckrollen_bei_fehler(con):
    s, ad = aufbau(con, npm={"fehler_beim_pruefen": True})
    v = s.neuer_dienst({"name": "dmtest-z.example.com", "ziel_host": "h", "ziel_port": 1, "art": "beides"}, "t")
    r = s.anwenden(v["vorschau_id"], None, "t")
    assert r["ergebnis"] == "zurueckgerollt"
    assert ad["technitium"].daten == {} and ad["npm"].daten == {} and ad["cloudflare"].daten == {}


def test_loeschen_braucht_namen_als_bestaetigung(con):
    s, ad = aufbau(con)
    ad["npm"].daten["dmtest-l.example.com"] = {"x": 1}
    v = s.vorschau([{"system": "npm", "op": "loeschen", "name": "dmtest-l.example.com"}], "t")
    assert v["bestaetigung_text"] == "dmtest-l.example.com"
    with pytest.raises(Fehler) as e:
        s.anwenden(v["vorschau_id"], "falsch", "t")
    assert e.value.kuerzel == "bestaetigung"
    assert "dmtest-l.example.com" in ad["npm"].daten
    # nach dem fehlgeschlagenen Versuch ist die Vorschau noch nutzbar
    assert s.anwenden(v["vorschau_id"], "DMTEST-L.example.com", "t")["ergebnis"] == "ok"


def test_geschuetzter_eintrag(con):
    s, ad = aufbau(con)
    ad["cloudflare"].daten["_acme-challenge.example.com"] = {"x": 1}
    con.execute("INSERT INTO verwaltet VALUES('_acme-challenge.example.com',1)")
    v = s.vorschau([{"system": "cloudflare", "op": "aendern", "name": "_acme-challenge.example.com", "daten": {"x": 2}}], "t")
    assert v["geschuetzt"] is True
    with pytest.raises(Fehler):
        s.anwenden(v["vorschau_id"], None, "t")


def test_schnappschuss_zurueckspielen(con):
    s, ad = aufbau(con)
    ad["npm"].daten["dmtest-b.example.com"] = {"v": 1}
    sid = s.schnappschuss("npm", {"dmtest-b.example.com"}, "test")
    ad["npm"].daten["dmtest-b.example.com"] = {"v": 2}
    v = s.zurueck(sid, "t")
    assert v["schritte"][0]["op"] == "aendern" and v["schritte"][0]["nachher"] == {"v": 1}
    s.anwenden(v["vorschau_id"], "dmtest-b.example.com", "t")
    assert ad["npm"].daten["dmtest-b.example.com"] == {"v": 1}


def test_zurueck_ohne_unterschied_meldet_nichts_zu_tun(con):
    s, ad = aufbau(con)
    ad["npm"].daten["dmtest-c.example.com"] = {"v": 1}
    sid = s.schnappschuss("npm", {"dmtest-c.example.com"}, "test")
    with pytest.raises(Fehler) as e:
        s.zurueck(sid, "t")
    assert e.value.kuerzel == "nichts_zu_tun"


def test_export_sichert_alle_systeme(con):
    s, _ = aufbau(con)
    assert len(s.export_alle("t")) == 3


def test_zurueckspielen_verlangt_namen(con):
    s, ad = aufbau(con)
    ad["npm"].daten["dmtest-d.example.com"] = {"v": 1}
    sid = s.schnappschuss("npm", {"dmtest-d.example.com"}, "test")
    ad["npm"].daten["dmtest-d.example.com"] = {"v": 2}
    v = s.zurueck(sid, "t")
    assert v["bestaetigung_text"] == "dmtest-d.example.com"
    with pytest.raises(Fehler) as e:
        s.anwenden(v["vorschau_id"], None, "t")
    assert e.value.kuerzel == "bestaetigung"
    assert s.anwenden(v["vorschau_id"], "dmtest-d.example.com", "t")["ergebnis"] == "ok"


def test_hauptnamen_der_technitium_zonen_sind_geschuetzt(con):
    s, ad = aufbau(con)
    s.cfg.tn_zonen = ["lan.example.com"]
    ad["npm"].daten["lan.example.com"] = {"x": 1}
    v = s.vorschau([{"system": "npm", "op": "aendern", "name": "lan.example.com", "daten": {"x": 2}}], "t")
    assert v["geschuetzt"] and v["schritte"][0]["warnung"].startswith("Geschützt")
