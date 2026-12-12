"""Gemeinsame Bausteine der Adapter.

Schritt (Diff-Einheit):  {"system", "op": anlegen|aendern|loeschen, "name", "vorher", "nachher", "risiko", "warnung", "details"}
Jeder Adapter kann:  gesund() · lesen() · planen(op, name, daten) · anwenden(schritt) · exportieren(namen)
                     · rueckschritte(schnappschuss) -> Schritte, die den Zustand der betroffenen Namen wiederherstellen.
"""
import hashlib
import socket
import ssl
import time


class AdapterFehler(Exception):
    def __init__(self, meldung, kuerzel="adapter_fehler"):
        super().__init__(meldung)
        self.meldung, self.kuerzel = meldung, kuerzel


def fingerabdruck(host, port, timeout=6):
    """SHA-256 des Serverzertifikats (hex). Prüft nichts, liest nur."""
    ctx = ssl.create_default_context()
    ctx.check_hostname = False
    ctx.verify_mode = ssl.CERT_NONE
    with socket.create_connection((host, port), timeout=timeout) as s:
        with ctx.wrap_socket(s, server_hostname=host) as t:
            return hashlib.sha256(t.getpeercert(binary_form=True)).hexdigest()


_pin_cache = {}


def pin_pruefen(url, erwartet, dauer=120):
    """Selbst signierte LAN-Zertifikate nicht blind akzeptieren: Fingerabdruck muss zum hinterlegten passen.
    Ohne hinterlegten Fingerabdruck wird die Verbindung verweigert (kein stilles Vertrauen)."""
    from urllib.parse import urlparse
    u = urlparse(url)
    if not erwartet:
        raise AdapterFehler(f"Kein Zertifikat-Fingerabdruck für {u.hostname} hinterlegt", "pin_fehlt")
    schluessel = (u.hostname, u.port or 443)
    jetzt = time.time()
    gesehen = _pin_cache.get(schluessel)
    if gesehen and gesehen[0] == erwartet and jetzt - gesehen[1] < dauer:
        return
    ist = fingerabdruck(*schluessel)
    if ist != erwartet:
        raise AdapterFehler(f"Zertifikat von {u.hostname} hat sich geändert (Fingerabdruck stimmt nicht)", "pin_falsch")
    _pin_cache[schluessel] = (erwartet, jetzt)


def schritt(system, op, name, vorher, nachher, risiko="niedrig", warnung=None, **details):
    return {"system": system, "op": op, "name": name, "vorher": vorher, "nachher": nachher,
            "risiko": risiko, "warnung": warnung, "bestaetigung_noetig": False, "details": details}
