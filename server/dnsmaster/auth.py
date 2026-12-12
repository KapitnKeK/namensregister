"""Anmeldung: Keycloak (OIDC, Code-Ablauf) mit Sitzung in SQLite; nur der erlaubte Nutzer. Dazu ein Notfall-Token (Header X-DM-Token)."""
import datetime as dt
import hmac
import secrets
from urllib.parse import urlencode

import httpx
import jwt
from fastapi import HTTPException, Request

COOKIE = "dm_sitzung"


def _jetzt():
    return dt.datetime.now(dt.timezone.utc)


class Auth:
    def __init__(self, cfg, con):
        self.cfg, self.con = cfg, con
        self._jwk = None

    def basis(self, request: Request):
        host = request.headers.get("x-forwarded-host") or request.headers.get("host") or ""
        proto = request.headers.get("x-forwarded-proto") or request.url.scheme
        ich = f"{proto}://{host}"
        for b in self.cfg.basis_urls:
            if b.rstrip("/") == ich:
                return ich
        return self.cfg.basis_urls[0].rstrip("/") if self.cfg.basis_urls else ich

    def anmelde_url(self, request, danach="/"):
        sid, state, nonce = secrets.token_urlsafe(24), secrets.token_urlsafe(16), secrets.token_urlsafe(16)
        ablauf = (_jetzt() + dt.timedelta(minutes=10)).isoformat()
        self.con.execute("INSERT INTO sitzungen(id,zeit,ablauf,nutzer,csrf,state,nonce,danach) VALUES(?,?,?,?,?,?,?,?)",
                         (sid, _jetzt().isoformat(), ablauf, None, secrets.token_urlsafe(24), state, nonce, danach))
        self.con.commit()
        q = urlencode({"client_id": self.cfg.kc_client, "response_type": "code", "scope": "openid",
                       "redirect_uri": self.basis(request) + "/anmelden/rueck", "state": state, "nonce": nonce})
        return self.cfg.oidc_auth_url + "?" + q, sid

    def abschliessen(self, request, code, state, http=None):
        s = self.con.execute("SELECT * FROM sitzungen WHERE state=? AND id=? AND nutzer IS NULL", (state, request.cookies.get(COOKIE) or "")).fetchone()
        if not s or s["ablauf"] < _jetzt().isoformat():
            raise HTTPException(400, "Anmeldung abgelaufen, bitte neu beginnen")
        cl = http or httpx.Client(timeout=15)
        r = cl.post(self.cfg.oidc_token_url,
                    data={"grant_type": "authorization_code", "code": code, "client_id": self.cfg.kc_client,
                          "client_secret": self.cfg.kc_secret, "redirect_uri": self.basis(request) + "/anmelden/rueck"})
        if r.status_code != 200:
            raise HTTPException(401, "Keycloak hat die Anmeldung abgelehnt")
        idt = r.json()["id_token"]
        if self._jwk is None:
            self._jwk = jwt.PyJWKClient(self.cfg.oidc_jwks_url)
        try:
            claims = jwt.decode(idt, self._jwk.get_signing_key_from_jwt(idt).key, algorithms=["RS256"], audience=self.cfg.kc_client,
                                issuer=[u for u in {self.cfg.kc_intern, self.cfg.kc_oeffentlich} if u], options={"require": ["exp", "iss", "aud"]})
        except jwt.PyJWTError:
            raise HTTPException(401, "Ungültiges Anmelde-Token")
        if claims.get("nonce") != s["nonce"]:
            raise HTTPException(401, "Anmeldung passt nicht zum Aufruf")
        erlaubt = {n.strip().lower() for n in self.cfg.erlaubter_nutzer.split(",") if n.strip()}
        if (claims.get("preferred_username") or "").lower() not in erlaubt:
            self.con.execute("DELETE FROM sitzungen WHERE id=?", (s["id"],))
            self.con.commit()
            raise HTTPException(403, "Dieser Benutzer darf den DNS-Master nicht benutzen")
        self.con.execute("UPDATE sitzungen SET nutzer=?, ablauf=?, state=NULL, nonce=NULL WHERE id=?",
                         (claims["preferred_username"], (_jetzt() + dt.timedelta(hours=self.cfg.sitzung_stunden)).isoformat(), s["id"]))
        self.con.commit()
        return s["id"], s["danach"] or "/"

    def pruefen(self, request: Request, schreibend: bool):
        """Liefert (nutzer, csrf). Wirft 401/403."""
        tok = request.headers.get("x-dm-token")
        if tok:
            if self.cfg.notfall_token and hmac.compare_digest(tok.encode(), self.cfg.notfall_token.encode()):
                return "notfall", "notfall"
            raise HTTPException(401, {"anmelden": "/anmelden"})
        sid = request.cookies.get(COOKIE)
        s = self.con.execute("SELECT * FROM sitzungen WHERE id=? AND nutzer IS NOT NULL", (sid or "",)).fetchone()
        if not s or s["ablauf"] < _jetzt().isoformat():
            raise HTTPException(401, {"anmelden": "/anmelden"})
        if schreibend and not hmac.compare_digest((request.headers.get("x-dm-csrf") or "").encode(), s["csrf"].encode()):
            raise HTTPException(403, {"fehler": "csrf", "meldung": "Sicherheitsprüfung fehlgeschlagen, Seite neu laden"})
        return s["nutzer"], s["csrf"]

    def abmelden(self, sid):
        self.con.execute("DELETE FROM sitzungen WHERE id=?", (sid or "",))
        self.con.commit()
