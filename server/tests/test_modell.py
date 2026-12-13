import datetime as dt

from conftest import cfg, lade
from dnsmaster import modell

JETZT = dt.datetime(2026, 12, 12, 12, 0, tzinfo=dt.timezone.utc)


def bauen(pruef=None, verw=None):
    return {e["name"]: e for e in modell.zusammenfuehren(lade("cf.json"), lade("tn.json"), lade("npm.json"), lade("kc.json"),
                                                         pruef or {}, verw or {}, cfg(), JETZT)}


def test_anzahl_und_arten():
    e = bauen()
    assert e["wiki.example.com"]["art"] == "oeffentlich"
    assert e["sso.example.com"]["art"] == "beides"
    assert e["budget.example.com"]["art"] == "intern"          # NPM „Lan Only“, kein öffentlicher Eintrag
    assert e["monitor.example.com"]["art"] == "nur-dns"


def test_intern_fehlt_wird_unvollstaendig():
    e = bauen()
    for n in ("wiki.example.com", "app.example.com", "api.example.com", "home.example.com"):
        assert e[n]["status"] == "unvollstaendig", n
        assert any("Intern nicht aufgelöst" in h for h in e[n]["hinweise"])


def test_ohne_proxy_host_ist_veraltet():
    e = bauen()
    for n in ("matrix.example.com", "play.example.com"):
        assert e[n]["status"] == "veraltet", n


def test_mail_und_dienste_sind_geschuetzt():
    e = bauen()
    for n in ("turn.example.com", "send.example.com", "rsend.example.com", "cf2024-1._domainkey.example.com"):
        assert e[n]["art"] == "geschuetzt" and e[n]["status"] == "geschuetzt", n
    assert any("Mail-Einträge" in h for h in e["example.com"]["hinweise"])


def test_tote_ziele_werden_veraltet():
    e = bauen({"games.example.com": {"http": None, "ms": None, "tls_tage": None, "zeit": "x"}})
    assert e["games.example.com"]["status"] == "veraltet"
    assert e["games.example.com"]["erreichbar"]["http"] is None


def test_sso_und_zertifikat():
    e = bauen()
    assert e["wiki.example.com"]["sso"] == {"keycloak_client": "xwiki", "aktiv": True}
    z = e["wiki.example.com"]["zertifikat"]
    assert z["id"] == 2 and z["tage"] == 5
    assert any("Zertifikat läuft in 5 Tagen ab" in h for h in e["wiki.example.com"]["hinweise"])


def test_server_abweichung():
    tn = lade("tn.json")
    for r in tn["ns2"]:
        if r["name"] == "sso.example.com":
            r["inhalt"] = "10.0.0.9"
    e = {x["name"]: x for x in modell.zusammenfuehren(lade("cf.json"), tn, lade("npm.json"), None, {}, {}, cfg(), JETZT)}
    assert e["sso.example.com"]["status"] == "abweichend"


def test_angelegt_von_app_markierung():
    assert bauen(verw={"wiki.example.com": True})["wiki.example.com"]["angelegt_von_app"] is True
    e = bauen()["wiki.example.com"]
    assert e["angelegt_von_app"] is False and e["verwaltet"] is True


def test_ausgefallenes_system_bricht_nichts():
    e = modell.zusammenfuehren(None, lade("tn.json"), lade("npm.json"), None, {}, {}, cfg(), JETZT)
    assert len(e) > 20


def test_proxy_502_heisst_ziel_tot():
    e = bauen({"games.example.com": {"http": 502, "ms": 3000, "tls_tage": 5, "zeit": "x"}})
    assert e["games.example.com"]["status"] == "veraltet"
    ok = bauen({"games.example.com": {"http": 401, "ms": 10, "tls_tage": 5, "zeit": "x"}})
    assert ok["games.example.com"]["status"] == "ok"            # 401/403 heißt: erreichbar, nur geschützt


# ---- Zonenmodell: Primärserver ist die Wahrheit, Sekundärserver folgen per Zonenübertragung
def modell_mit(aendere, **cfg_extra):
    tn = lade("tn.json")
    aendere(tn)
    return {x["name"]: x for x in modell.zusammenfuehren(lade("cf.json"), tn, lade("npm.json"), None, {}, {}, cfg(**cfg_extra), JETZT)}


def test_namen_interner_zonen_sind_intern_und_haben_ihre_zone():
    e = modell_mit(lambda tn: None, tn_interne_zonen=["lan.example.com"])
    namen = [n for n in e if n.endswith(".lan.example.com")]
    assert namen
    for n in namen:
        assert e[n]["art"] == "intern" and e[n]["zone"] == "lan.example.com", n
    assert e["sso.example.com"]["zone"] == "example.com"


def test_uebertragung_laeuft_ist_kein_abweichend():
    def hinken(tn):                                          # ns2 hat den Namen noch nicht, Serie ns2 < ns1
        tn["ns2"] = [r for r in tn["ns2"] if r["name"] != "sso.example.com"]
        for srv in tn:
            for r in tn[srv]:
                if r["zone"] == "example.com":
                    r["serien"] = {"ns1": 31, "ns2": 30}
    e = modell_mit(hinken)["sso.example.com"]
    assert e["status"] != "abweichend" and e["quellen"]["technitium"]["uebertragung_laeuft"] is True
    assert any("Zonenübertragung läuft" in h for h in e["hinweise"])
    assert e["quellen"]["technitium"]["serien"] == {"ns1": 31, "ns2": 30}


def test_fehlt_auf_dem_sekundaer_bei_gleicher_serie_ist_abweichend():
    e = modell_mit(lambda tn: tn.__setitem__("ns2", [r for r in tn["ns2"] if r["name"] != "sso.example.com"]))["sso.example.com"]
    assert e["status"] == "abweichend" and any("Übertragung prüfen" in h for h in e["hinweise"])


def test_anderer_wert_auf_dem_sekundaer_gleiche_serie_abweichend_aber_bei_nachlauf_nicht():
    def andere(tn):
        for r in tn["ns2"]:
            if r["name"] == "sso.example.com":
                r["inhalt"] = "10.0.0.9"
    assert modell_mit(andere)["sso.example.com"]["status"] == "abweichend"

    def andere_mit_nachlauf(tn):
        andere(tn)
        for srv in tn:
            for r in tn[srv]:
                if r["zone"] == "example.com":
                    r["serien"] = {"ns1": 31, "ns2": 30}
    e = modell_mit(andere_mit_nachlauf)["sso.example.com"]
    assert e["status"] != "abweichend" and any("alten Wert" in h for h in e["hinweise"])


def test_nur_auf_dem_sekundaer_ist_abweichend():
    e = modell_mit(lambda tn: tn.__setitem__("ns1", [r for r in tn["ns1"] if r["name"] != "sso.example.com"]))["sso.example.com"]
    assert e["status"] == "abweichend" and any("die Wahrheit" in h for h in e["hinweise"])
