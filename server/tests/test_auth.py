import datetime as dt

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi import HTTPException

from conftest import cfg
from dnsmaster import db
from dnsmaster.auth import Auth

KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)


class Req:
    def __init__(self, sid):
        self.cookies, self.headers = {"dm_sitzung": sid}, {"host": "dns.example.com", "x-forwarded-proto": "https"}

        class U:
            scheme = "https"
        self.url = U()


class Antwort:
    status_code = 200

    def __init__(self, t):
        self.t = t

    def json(self):
        return {"id_token": self.t}


class Http:
    def __init__(self, token):
        self.token = token

    def post(self, *a, **k):
        return Antwort(self.token)


class JWK:
    def get_signing_key_from_jwt(self, t):
        class K:
            key = KEY.public_key()
        return K()


def token(nutzer="admin", nonce="n1", aud="dnsmaster", iss="https://sso.test/realms/test", key=KEY):
    return jwt.encode({"preferred_username": nutzer, "nonce": nonce, "aud": aud, "iss": iss,
                       "exp": dt.datetime.now(dt.timezone.utc) + dt.timedelta(minutes=5)}, key, algorithm="RS256")


def auth_mit_sitzung():
    con = db.connect(":memory:")
    a = Auth(cfg(), con)
    a._jwk = JWK()
    con.execute("INSERT INTO sitzungen(id,zeit,ablauf,nutzer,csrf,state,nonce,danach) VALUES('s1','x','2999-01-01T00:00:00+00:00',NULL,'c','st','n1','/')")
    con.commit()
    return a, con


def test_richtiger_nutzer_kommt_rein():
    a, con = auth_mit_sitzung()
    sid, danach = a.abschliessen(Req("s1"), "code", "st", Http(token()))
    assert sid == "s1" and con.execute("SELECT nutzer FROM sitzungen WHERE id='s1'").fetchone()["nutzer"] == "admin"


@pytest.mark.parametrize("kw,status", [({"nutzer": "mallory"}, 403), ({"nonce": "falsch"}, 401), ({"aud": "andere-app"}, 401),
                                       ({"iss": "https://boese.example/realms/x"}, 401)])
def test_falsche_tokens_werden_abgelehnt(kw, status):
    a, _ = auth_mit_sitzung()
    with pytest.raises(HTTPException) as e:
        a.abschliessen(Req("s1"), "code", "st", Http(token(**kw)))
    assert e.value.status_code == status


def test_fremd_signiertes_token_abgelehnt():
    a, _ = auth_mit_sitzung()
    fremd = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    with pytest.raises(HTTPException) as e:
        a.abschliessen(Req("s1"), "code", "st", Http(token(key=fremd)))
    assert e.value.status_code == 401


def test_state_ohne_passendes_cookie_geht_nicht():
    a, _ = auth_mit_sitzung()
    with pytest.raises(HTTPException) as e:
        a.abschliessen(Req("anderes-cookie"), "code", "st", Http(token()))
    assert e.value.status_code == 400
