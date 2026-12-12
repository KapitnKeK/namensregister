import pytest
from fastapi.testclient import TestClient

from conftest import cfg, lade
from dnsmaster import db
from dnsmaster.api import create_app


class Lese:
    """Liefert die bereinigten Beispieldaten wie die echten Adapter."""

    def __init__(self, system, daten):
        self.system, self.daten = system, daten

    def lesen(self):
        return self.daten

    def gesund(self):
        return True, "ok"

    def zonen(self):
        return {"example.com": "z"}

    def token_info(self, k):
        return {"status": "active", "expires_on": None}

    def sitzung(self, s="ns1"):
        return {"username": "claude"}

    def ich(self):
        return {"roles": ["admin"]}

    def exportieren(self, namen=None):
        return {"betroffen": None, "daten": self.daten}


def app_bauen(schreiben=False):
    c = cfg(schreiben=schreiben)
    con = db.connect(":memory:")
    ad = {"cloudflare": Lese("cloudflare", lade("cf.json")), "technitium": Lese("technitium", lade("tn.json")),
          "npm": Lese("npm", lade("npm.json")), "keycloak": Lese("keycloak", lade("kc.json"))}
    return create_app(c, con, ad), con


@pytest.fixture
def client():
    app, _ = app_bauen()
    return TestClient(app), {"X-DM-Token": "geheim-test"}


def test_ohne_anmeldung_401_mit_hinweis(client):
    c, _ = client
    r = c.get("/api/eintraege")
    assert r.status_code == 401 and r.json()["anmelden"] == "/anmelden"


def test_falsches_token_401(client):
    c, _ = client
    assert c.get("/api/eintraege", headers={"X-DM-Token": "falsch"}).status_code == 401


def test_ich_und_modus(client):
    c, h = client
    d = c.get("/api/ich", headers=h).json()
    assert d["modus"] == "lesen" and d["name"] == "notfall" and len(d["adapter"]) == 4


def test_eintraege_form_und_filter(client):
    c, h = client
    alle = c.get("/api/eintraege", headers=h).json()
    e = next(x for x in alle if x["name"] == "wiki.example.com")
    assert set(e) >= {"name", "zone", "art", "status", "verwaltet", "ziel", "quellen", "zertifikat", "sso", "erreichbar", "hinweise"}
    assert set(e["quellen"]) == {"cloudflare", "technitium", "npm"}
    assert all(x["art"] == "beides" for x in c.get("/api/eintraege?art=beides", headers=h).json())
    assert [x["name"] for x in c.get("/api/eintraege?suche=wiki", headers=h).json()] == ["wiki.example.com"]
    assert all(x["status"] == "veraltet" for x in c.get("/api/eintraege?status=veraltet", headers=h).json())


def test_einzelner_eintrag_mit_verlauf_und_roh(client):
    c, h = client
    d = c.get("/api/eintraege/wiki.example.com", headers=h).json()
    assert "verlauf" in d and d["roh"]["npm"]["id"] == 24
    assert c.get("/api/eintraege/gibtsnicht.example.com", headers=h).status_code == 404


def test_zertifikate_zonen_zugaenge_abweichungen(client):
    c, h = client
    z = c.get("/api/zertifikate", headers=h).json()
    assert z[0]["verwendet_von"] and "tage" in z[0]
    assert any(x["system"] == "technitium" for x in c.get("/api/zonen", headers=h).json())
    zug = c.get("/api/zugaenge", headers=h).json()
    assert all("passwort" not in str(x).lower() and "token\"" not in str(x) for x in zug)
    assert {x["system"] for x in zug} == {"cloudflare", "technitium", "npm", "keycloak"}
    assert all(set(a) >= {"name", "status", "satz", "hinweise"} for a in c.get("/api/abweichungen", headers=h).json())


def test_schreiben_im_lesemodus_gesperrt(client):
    c, h = client
    for pfad, body in (("/api/vorschau", {"aenderungen": [{}]}), ("/api/anwenden", {"vorschau_id": "v-x"}),
                       ("/api/neuer-dienst/vorschau", {"name": "x"}), ("/api/zurueck/s-x", {}), ("/api/zertifikate/2/erneuern", {})):
        r = c.post(pfad, json=body, headers=h)
        assert r.status_code == 403 and r.json()["fehler"] == "schreiben_aus", pfad


def test_alle_namen_bearbeitbar_verwaltet_ist_veraltet(client):
    c, h = client
    e = next(x for x in c.get("/api/eintraege", headers=h).json() if x["name"] == "wiki.example.com")
    assert e["verwaltet"] is True and e["angelegt_von_app"] is False and e["schutzgrund"] is None
    assert c.post("/api/eintraege/wiki.example.com/verwaltet", json={"verwaltet": False}, headers=h).json()["verwaltet"] is True


def test_schutzgrund_fuer_dns_master_und_apex(client):
    c, h = client
    alle = {x["name"]: x for x in c.get("/api/eintraege", headers=h).json()}
    assert alle["dns.example.com"]["schutzgrund"] == "Das ist der DNS-Master selbst"
    assert alle["example.com"]["schutzgrund"]


def test_schreibschalter_ueber_einstellungen_und_neustart():
    app, con = app_bauen(schreiben=False)
    c = TestClient(app)
    h = {"X-DM-Token": "geheim-test"}
    assert c.get("/api/ich", headers=h).json()["modus"] == "lesen"
    assert c.get("/api/einstellungen", headers=h).json()["schreiben"] is False
    assert c.put("/api/einstellungen", json={"schreiben": True}, headers=h).json()["schreiben"] is True
    assert c.get("/api/ich", headers=h).json()["modus"] == "schreiben"
    assert c.get("/api/protokoll", headers=h).json()[0]["aktion"] == "schreiben-an"
    # Neustart: neue App-Instanz, gleiche Datenbank, Umgebungsvariable sagt „aus“ — der Schalter gewinnt
    ad = {k: v for k, v in app.state.schreiber.adapter.items()}
    c2 = TestClient(create_app(cfg(schreiben=False), con, ad))
    assert c2.get("/api/ich", headers=h).json()["modus"] == "schreiben"
    assert c2.put("/api/einstellungen", json={"schreiben": False}, headers=h).json()["schreiben"] is False
    assert c2.get("/api/ich", headers=h).json()["modus"] == "lesen"


def test_zertifikat_vorschau_im_lesemodus_gesperrt(client):
    c, h = client
    r = c.post("/api/zertifikate/vorschau", json={"aktion": "anlegen", "domains": ["x.example.com"]}, headers=h)
    assert r.status_code == 403 and r.json()["fehler"] == "schreiben_aus"


def test_einstellungen(client):
    c, h = client
    assert c.put("/api/einstellungen", json={"darstellung": "dunkel", "pruefintervall_min": 5}, headers=h).json()["darstellung"] == "dunkel"
    assert c.put("/api/einstellungen", json={"darstellung": "neon"}, headers=h).json()["darstellung"] == "dunkel"


def test_csrf_bei_sitzung_noetig():
    app, con = app_bauen()
    con.execute("INSERT INTO sitzungen(id,zeit,ablauf,nutzer,csrf) VALUES('s1','x','2999-01-01T00:00:00+00:00','admin','tok')")
    con.commit()
    c = TestClient(app, cookies={"dm_sitzung": "s1"})
    assert c.get("/api/ich").json()["csrf"] == "tok"
    assert c.put("/api/einstellungen", json={"darstellung": "hell"}).status_code == 403
    assert c.put("/api/einstellungen", json={"darstellung": "hell"}, headers={"X-DM-CSRF": "tok"}).status_code == 200


def test_abgelaufene_sitzung():
    app, con = app_bauen()
    con.execute("INSERT INTO sitzungen(id,zeit,ablauf,nutzer,csrf) VALUES('s2','x','2000-01-01T00:00:00+00:00','admin','tok')")
    con.commit()
    assert TestClient(app, cookies={"dm_sitzung": "s2"}).get("/api/ich").status_code == 401


def test_ausgefallener_adapter_laesst_den_rest_leben():
    app, _ = app_bauen()
    class Kaputt(Lese):
        def lesen(self):
            from dnsmaster.adapters.basis import AdapterFehler
            raise AdapterFehler("weg", "cloudflare_aus")
    app.state.zustand.adapter["cloudflare"] = Kaputt("cloudflare", {})
    c = TestClient(app)
    h = {"X-DM-Token": "geheim-test"}
    assert len(c.get("/api/eintraege", headers=h).json()) > 20
    ad = {a["system"]: a for a in c.get("/api/ich", headers=h).json()["adapter"]}
    assert ad["cloudflare"]["ok"] is False and ad["npm"]["ok"] is True


def test_anmeldung_leitet_zu_keycloak():
    app, _ = app_bauen()
    c = TestClient(app, follow_redirects=False)
    r = c.get("/anmelden", headers={"host": "dns.example.com", "x-forwarded-proto": "https"})
    assert r.status_code == 302 and "/protocol/openid-connect/auth" in r.headers["location"]
    assert "client_id=dnsmaster" in r.headers["location"] and "state=" in r.headers["location"]
    assert "dm_sitzung" in r.headers["set-cookie"] and "HttpOnly" in r.headers["set-cookie"]


def test_anmeldung_ohne_passenden_zustand_scheitert():
    app, _ = app_bauen()
    c = TestClient(app, follow_redirects=False)
    assert c.get("/anmelden/rueck?code=x&state=y").status_code == 400


def test_401_vollstaendig_nach_vertrag(client):
    c, _ = client
    d = c.get("/api/ich").json()
    assert d == {"fehler": "nicht_angemeldet", "meldung": "Bitte anmelden", "anmelden": "/anmelden"}


def test_schriften_mit_richtigem_typ(tmp_path):
    (tmp_path / "f.ttf").write_bytes(b"x")
    (tmp_path / "i.svg").write_text("<svg/>")
    (tmp_path / "index.html").write_text("<title>t</title>")
    c = cfg(web_ordner=str(tmp_path))
    app = create_app(c, db.connect(":memory:"), {k: Lese(k, {}) for k in ("cloudflare", "technitium", "npm", "keycloak")})
    t = TestClient(app)
    assert t.get("/f.ttf").headers["content-type"].startswith("font/ttf")
    assert t.get("/i.svg").headers["content-type"].startswith("image/svg+xml")
