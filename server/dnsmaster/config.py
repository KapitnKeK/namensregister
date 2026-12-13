"""Konfiguration: eine YAML-Datei (alles Nicht-Geheime) und Umgebungsvariablen (Secrets und Überschreibungen).

Die Datei wird über `DNSMASTER_CONFIG` angegeben (Standard: `config.yaml` im Arbeitsverzeichnis, falls vorhanden).
Siehe `config.example.yaml`. Umgebungsvariablen haben Vorrang vor der Datei. **Secrets gehören nie in die YAML-Datei.**
"""
import os
import re


def env(name, default=""):
    return os.environ.get(name, default)


def _yaml_laden(pfad):
    if not pfad or not os.path.exists(pfad):
        return {}
    import yaml
    with open(pfad, encoding="utf-8") as f:
        d = yaml.safe_load(f) or {}
    if not isinstance(d, dict):
        raise ValueError("Die Konfigurationsdatei muss ein Objekt (Mapping) enthalten")
    return d


def _tief(d, *pfad, default=None):
    for p in pfad:
        if not isinstance(d, dict) or p not in d:
            return default
        d = d[p]
    return d


def _liste(wert):
    if isinstance(wert, str):
        return [x.strip() for x in wert.split(",") if x.strip()]
    return list(wert or [])


def _envname(kennung):
    return re.sub(r"[^A-Za-z0-9]", "_", str(kennung)).upper()


class Config:
    def __init__(self, **ueber):
        y = _yaml_laden(env("DNSMASTER_CONFIG", "config.yaml"))
        self.yaml = y
        self.db = env("DNSMASTER_DB", _tief(y, "datenbank", default="dnsmaster.sqlite"))
        self.schreiben = env("DNSMASTER_SCHREIBEN", "ein" if _tief(y, "schreiben", default=False) else "aus").lower() == "ein"
        self.titel_zusatz = env("DNSMASTER_TITEL", _tief(y, "titel", default=""))
        self.zeitzone = env("DNSMASTER_ZEITZONE", _tief(y, "zeitzone", default="UTC"))
        # Wer sich anmelden darf (Anspruch `preferred_username`), kommagetrennt
        self.erlaubter_nutzer = env("DNSMASTER_NUTZER", ",".join(_liste(_tief(y, "nutzer_erlaubt", default=["admin"]))))
        # Namen, die nur mit Tippbestätigung geändert werden (zum Beispiel der DNS-Master selbst)
        self.geschuetzte_namen = {n.lower() for n in _liste(env("DNSMASTER_GESCHUETZT", ",".join(_liste(_tief(y, "geschuetzte_namen", default=[])))))}
        # Erste Namensteile, die nur angezeigt werden (zum Beispiel turn, send)
        self.geschuetzte_praefixe = {n.lower() for n in _liste(_tief(y, "geschuetzte_praefixe", default=[]))}
        self.web_ordner = env("DNSMASTER_WEB", "")
        self.notfall_token = env("DNSMASTER_NOTFALL_TOKEN")
        self.sitzung_stunden = int(env("DNSMASTER_SITZUNG_STUNDEN", str(_tief(y, "sitzung_stunden", default=12))))
        self.sicheres_cookie = env("DNSMASTER_COOKIE_SECURE", "ein") == "ein"
        # Hinweise, wo ein Zugang im Tresor liegt (nur Text für die Zugänge-Seite, nie Werte)
        self.tresor = dict(_tief(y, "tresor", default={}) or {})

        adapter = _tief(y, "adapter", default={}) or {}
        # Welche Anbieter in welcher Rolle laufen. Rollen: cloudflare (öffentlicher DNS), technitium (interner DNS),
        # npm (Reverse-Proxy), keycloak (SSO, nur lesend). Fehlt die Rolle, ist sie aus.
        self.adapter_spez = {slot: (spez if isinstance(spez, dict) else {}) for slot, spez in adapter.items()} if adapter else \
            {"cloudflare": {"typ": "cloudflare"}, "technitium": {"typ": "technitium"}, "npm": {"typ": "npm"}, "keycloak": {"typ": "keycloak"}}

        # öffentlicher DNS (Cloudflare)
        cf = adapter.get("cloudflare") or {}
        self.cf_token = env("CF_TOKEN")
        self.cf_zonen = _liste(env("CF_ZONEN", ",".join(_liste(cf.get("zonen", [])))))
        self.cname_oeffentlich = env("DNSMASTER_CNAME_ZIEL", cf.get("oeffentliches_cname_ziel", ""))
        self.proxy_cname_ziele = set(_liste(cf.get("proxy_cname_ziele", [])) or ([self.cname_oeffentlich] if self.cname_oeffentlich else []))

        # interner DNS (Technitium) im Zonenmodell: ein Primärserver (dort steht die Wahrheit, nur dort wird geschrieben) und beliebig
        # viele Sekundärserver (Zonenübertragung, nur lesen/vergleichen). Je Kennung Adresse, Token (Umgebung) und Zertifikat-Fingerabdruck.
        tn = adapter.get("technitium") or {}
        self.tn = {}
        for srv in tn.get("server", []) or []:
            kennung = str(srv["id"])
            suffix = _envname(kennung)
            self.tn[kennung] = {"url": env(f"TN_URL_{suffix}", srv.get("url", "")), "token": env(f"TN_TOKEN_{suffix}"),
                                "pin": env(f"TN_PIN_{suffix}").lower().replace(":", "")}
        ids = list(self.tn)
        self.tn_primaer = str(env("TN_PRIMAER", tn.get("primaer", ids[0] if ids else "")))
        if ids and self.tn_primaer not in self.tn:
            raise ValueError(f"adapter.technitium.primaer „{self.tn_primaer}“ steht nicht unter server")
        self.tn_sekundaer = [i for i in ids if i != self.tn_primaer]
        # Wartezeit (Sekunden), die Sekundärserver nach einer Änderung für die Zonenübertragung bekommen, und Prüfabstand
        self.tn_warten = float(env("TN_WARTEN", str(tn.get("warten_s", 20))))
        self.tn_schritt = float(env("TN_SCHRITT", str(tn.get("pruefabstand_s", 2))))
        # Zonen, die der Dienst anfasst (leer = alle nicht-internen Zonen des Primärservers). Ihre Hauptnamen (Apex) sind geschützt.
        self.tn_zonen = [z.lower() for z in _liste(env("TN_ZONEN", ",".join(_liste(tn.get("zonen", [])))))]
        # Zonen, deren Namen es nur im Heimnetz gibt (Art „intern“ auch ohne Proxy-Host)
        self.tn_interne_zonen = [z.lower() for z in _liste(tn.get("interne_zonen", []))]
        self.tn_ziel_ip = env("TN_PROXY_IP", tn.get("proxy_ip", ""))      # interne Namen zeigen auf diese Proxy-Adresse

        # Reverse-Proxy (NPMplus)
        npm = adapter.get("npm") or {}
        self.npm_url = env("NPM_URL", npm.get("url", ""))
        self.npm_nutzer = env("NPM_NUTZER")
        self.npm_passwort = env("NPM_PASSWORT")
        self.npm_pin = env("NPM_PIN").lower().replace(":", "")

        # Anmeldung (OpenID Connect). Vorgabe sind die Pfade von Keycloak; für andere Anbieter die URLs einzeln setzen.
        oidc = y.get("oidc") or {}
        self.kc_intern = env("KC_INTERN", oidc.get("issuer_intern", ""))
        self.kc_oeffentlich = env("KC_OEFFENTLICH", oidc.get("issuer_oeffentlich", self.kc_intern))
        self.kc_client = env("KC_CLIENT", oidc.get("client_id", "dnsmaster"))
        self.kc_secret = env("KC_SECRET")
        self.oidc_auth_url = env("OIDC_AUTH_URL", oidc.get("auth_url", self.kc_oeffentlich + "/protocol/openid-connect/auth"))
        self.oidc_token_url = env("OIDC_TOKEN_URL", oidc.get("token_url", self.kc_intern + "/protocol/openid-connect/token"))
        self.oidc_jwks_url = env("OIDC_JWKS_URL", oidc.get("jwks_url", self.kc_intern + "/protocol/openid-connect/certs"))
        self.basis_urls = _liste(env("DNSMASTER_BASIS", ",".join(_liste(oidc.get("basis_urls", [])))))

        # Erreichbarkeit
        pr = y.get("pruefung") or {}
        self.dns_pruef = env("DNS_PRUEF", pr.get("dns_server", ""))
        self.pruef_min = int(env("DNSMASTER_PRUEFINTERVALL_MIN", str(pr.get("intervall_min", 10))))
        self.hintergrund = env("DNSMASTER_HINTERGRUND", "ein" if pr.get("hintergrund", True) else "aus") == "ein"
        for k, v in ueber.items():
            setattr(self, k, v)
