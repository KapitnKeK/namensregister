"""SSO-Adapter für Keycloak (nur lesend): Clients und Weiterleitungsadressen des Realms. Zugriff über das Dienstkonto des Clients `dnsmaster`
(Rolle realm-management/view-clients, sonst nichts)."""
import time
from urllib.parse import urlparse

import httpx

from .basis import AdapterFehler


class Keycloak:
    system = "keycloak"

    def __init__(self, cfg, client=None):
        self.cfg = cfg
        self.c = client or httpx.Client(timeout=15)
        self._tok = (None, 0)

    def _token(self):
        t, bis = self._tok
        if t and time.time() < bis - 20:
            return t
        if not self.cfg.kc_secret:
            raise AdapterFehler("Kein Keycloak-Client-Secret", "token_fehlt")
        try:
            r = self.c.post(self.cfg.kc_intern + "/protocol/openid-connect/token",
                            data={"grant_type": "client_credentials", "client_id": self.cfg.kc_client,
                                  "client_secret": self.cfg.kc_secret})
        except httpx.HTTPError as e:
            raise AdapterFehler(f"Keycloak nicht erreichbar: {type(e).__name__}", "keycloak_aus")
        if r.status_code != 200:
            raise AdapterFehler("Keycloak: Dienstkonto abgelehnt", "keycloak_login")
        d = r.json()
        self._tok = (d["access_token"], time.time() + d.get("expires_in", 60))
        return self._tok[0]

    def lesen(self):
        admin = self.cfg.kc_intern.replace("/realms/", "/admin/realms/")
        try:
            r = self.c.get(admin + "/clients", params={"max": 200}, headers={"Authorization": "Bearer " + self._token()})
        except httpx.HTTPError as e:
            raise AdapterFehler(f"Keycloak nicht erreichbar: {type(e).__name__}", "keycloak_aus")
        if r.status_code != 200:
            raise AdapterFehler(f"Keycloak: HTTP {r.status_code}", "keycloak_fehler")
        out = []
        for k in r.json():
            hosts = sorted({urlparse(u.replace("*", "x")).hostname for u in k.get("redirectUris", []) if "//" in u} - {None})
            out.append({"client": k["clientId"], "aktiv": k.get("enabled", True), "hosts": hosts, "protokoll": k.get("protocol")})
        return out

    def gesund(self):
        return True, f"{len(self.lesen())} Clients"
