"""Vertragstest für Adapter der Rolle „öffentlicher DNS“. Neuer Anbieter: in ANBIETER eintragen, Test muss grün sein.

Der Test prüft nur das Verhalten gegenüber dem Kern (Vorschau, Anwenden, Prüfen, Schnappschuss, Rückrollen),
nicht die Anbieter-API. Für echte Anbieter dort einen Client mit aufgezeichneten Antworten (Fixtures) einsetzen.
"""
import pytest

from conftest import cfg
from dnsmaster.adapters._vorlage import Vorlage
from dnsmaster.adapters.basis import AdapterFehler

ANBIETER = [Vorlage]


@pytest.fixture(params=ANBIETER)
def a(request):
    return request.param(cfg(cf_zonen=["example.com"]))


def vorschau_und_anwenden(a, op, name, daten=None):
    (s,) = a.planen(op, name, daten)
    a.anwenden(s)
    return s, a.pruefen(s)


def test_lesen_hat_zonenform(a):
    d = a.lesen()
    assert isinstance(d, dict) and "example.com" in d and isinstance(d["example.com"], list)
    assert a.gesund()[0] is True


def test_anlegen_aendern_loeschen_mit_pruefung(a):
    s, (ok, _) = vorschau_und_anwenden(a, "anlegen", "t.example.com", {"typ": "CNAME", "inhalt": "example.com"})
    assert ok and s["vorher"] is None and s["nachher"]["inhalt"] == "example.com"
    s, (ok, _) = vorschau_und_anwenden(a, "aendern", "t.example.com", {"typ": "CNAME", "inhalt": "andere.example.com"})
    assert ok and s["vorher"]["inhalt"] == "example.com"
    s, (ok, _) = vorschau_und_anwenden(a, "loeschen", "t.example.com", {"typ": "CNAME"})
    assert ok and s["bestaetigung_noetig"] is True              # Löschen verlangt immer die Namens-Bestätigung


def test_doppeltes_anlegen_meldet_existiert(a):
    vorschau_und_anwenden(a, "anlegen", "d.example.com", {"typ": "A", "inhalt": "192.0.2.1"})
    with pytest.raises(AdapterFehler) as e:
        a.planen("anlegen", "d.example.com", {"typ": "A", "inhalt": "192.0.2.1"})
    assert e.value.kuerzel == "existiert"


def test_aendern_unbekannter_name_meldet_nicht_gefunden(a):
    with pytest.raises(AdapterFehler) as e:
        a.planen("aendern", "nix.example.com", {"typ": "A", "inhalt": "192.0.2.1"})
    assert e.value.kuerzel == "nicht_gefunden"


def test_geschuetzte_typen_und_apex_brauchen_bestaetigung(a):
    (s,) = a.planen("anlegen", "example.com", {"typ": "TXT", "inhalt": "x"})
    assert s["geschuetzt"] and s["bestaetigung_noetig"] and s["risiko"] == "hoch"


def test_schnappschuss_und_rueckschritte_stellen_wieder_her(a):
    vorschau_und_anwenden(a, "anlegen", "r.example.com", {"typ": "A", "inhalt": "192.0.2.1"})
    snap = a.exportieren({"r.example.com"})
    vorschau_und_anwenden(a, "aendern", "r.example.com", {"typ": "A", "inhalt": "192.0.2.99"})
    for r in a.rueckschritte(snap):
        a.anwenden(r)
    assert [x["inhalt"] for x in a.lesen()["example.com"] if x["name"] == "r.example.com"] == ["192.0.2.1"]
    assert a.rueckschritte(snap) == []                           # danach gibt es nichts mehr zurückzuspielen


def test_rueckschritte_loeschen_was_neu_dazukam(a):
    snap = a.exportieren({"neu.example.com"})                    # vorher: Name existiert nicht
    vorschau_und_anwenden(a, "anlegen", "neu.example.com", {"typ": "A", "inhalt": "192.0.2.5"})
    for r in a.rueckschritte(snap):
        a.anwenden(r)
    assert not [x for x in a.lesen()["example.com"] if x["name"] == "neu.example.com"]
