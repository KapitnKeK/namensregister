"""Adapter-Registrierung.

Der Kern kennt vier **Rollen** (Schlüssel in der Konfiguration unter `adapter:`):
  cloudflare  öffentlicher DNS     technitium  interner DNS     npm  Reverse-Proxy     keycloak  SSO (nur lesend)
(Die Rollennamen stammen aus der ersten Fassung; welcher Anbieter dahinter steckt, bestimmt `typ:`.)
Eigene Anbieter: Klasse nach `docs/ADAPTER.md` schreiben und in der Konfiguration als `typ: "paket.modul:Klasse"` eintragen.
"""
import importlib

from .cloudflare import Cloudflare
from .keycloak import Keycloak
from .npm import NPM, NPMZertifikat
from .technitium import Technitium

TYPEN = {"cloudflare": Cloudflare, "technitium": Technitium, "npm": NPM, "keycloak": Keycloak}
ROLLEN = ("cloudflare", "technitium", "npm", "keycloak")


def klasse(typ):
    if typ in TYPEN:
        return TYPEN[typ]
    if ":" in typ:
        modul, name = typ.split(":", 1)
        return getattr(importlib.import_module(modul), name)
    raise ValueError(f"Unbekannter Adapter-Typ: {typ}")


def bauen(cfg):
    """Erzeugt die Adapter laut Konfiguration. Eine Rolle ohne Eintrag bleibt aus (die Oberfläche zeigt sie als „aus“)."""
    out = {}
    for rolle in ROLLEN:
        spez = cfg.adapter_spez.get(rolle)
        if spez is None:
            continue
        if rolle == "technitium" and not cfg.tn:
            continue
        out[rolle] = klasse(spez.get("typ", rolle))(cfg)
    if "npm" in out and hasattr(out["npm"], "zertifikate_adapter"):
        out["npm-zertifikat"] = out["npm"].zertifikate_adapter()
    elif "npm" in out and isinstance(out["npm"], NPM):
        out["npm-zertifikat"] = NPMZertifikat(cfg, out["npm"])
    return out
