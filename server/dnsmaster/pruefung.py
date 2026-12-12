"""Erreichbarkeits-Prüfung: DNS intern (über den konfigurierten Resolver), HTTP über den Proxy (mit SNI/Host), TLS-Restlaufzeit."""
import datetime as dt
import random
import socket
import ssl
import struct
import time

import httpx
from cryptography import x509


def dns_a(server, name, timeout=3):
    q = struct.pack(">HHHHHH", random.randint(0, 65535), 0x0100, 1, 0, 0, 0)
    for teil in name.rstrip(".").split("."):
        q += bytes([len(teil)]) + teil.encode()
    q += b"\x00" + struct.pack(">HH", 1, 1)
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    s.settimeout(timeout)
    try:
        s.sendto(q, (server, 53))
        d, _ = s.recvfrom(1500)
    except OSError:
        return None
    finally:
        s.close()
    rcode = d[3] & 0x0F
    if rcode != 0:
        return []
    an = struct.unpack(">H", d[6:8])[0]
    i = 12
    while d[i] != 0:
        i += d[i] + 1
    i += 5
    ips = []
    for _ in range(an):
        if d[i] & 0xC0 == 0xC0:
            i += 2
        else:
            while d[i] != 0:
                i += d[i] + 1
            i += 1
        typ, _, _, ln = struct.unpack(">HHIH", d[i:i + 10])
        i += 10
        if typ == 1 and ln == 4:
            ips.append(".".join(str(b) for b in d[i:i + 4]))
        i += ln
    return ips


def tls_tage(ip, name, timeout=6):
    ctx = ssl.create_default_context()
    ctx.check_hostname = False
    ctx.verify_mode = ssl.CERT_NONE
    try:
        with socket.create_connection((ip, 443), timeout=timeout) as s:
            with ctx.wrap_socket(s, server_hostname=name) as t:
                c = x509.load_der_x509_certificate(t.getpeercert(binary_form=True))
    except (OSError, ssl.SSLError, ValueError):
        return None
    bis = c.not_valid_after_utc if hasattr(c, "not_valid_after_utc") else c.not_valid_after.replace(tzinfo=dt.timezone.utc)
    return int((bis - dt.datetime.now(dt.timezone.utc)).total_seconds() // 86400)


def http_ueber_proxy(ip, name, timeout=8):
    t0 = time.time()
    try:
        with httpx.Client(verify=False, timeout=timeout, follow_redirects=False) as c:
            r = c.get(f"https://{ip}/", headers={"Host": name}, extensions={"sni_hostname": name})
        return r.status_code, int((time.time() - t0) * 1000)
    except httpx.HTTPError:
        return None, None


def pruefe(name, dns_server, proxy_ip):
    a = dns_a(dns_server, name)
    code, ms = http_ueber_proxy(proxy_ip, name)
    return {"dns_intern": a, "http": code, "ms": ms, "tls_tage": tls_tage(proxy_ip, name) if code is not None else None}


def schritte(name, erg, ziel_ip):
    dns_ok = bool(erg["dns_intern"])
    return [
        {"schritt": "dns-intern", "ok": dns_ok, "detail": ", ".join(erg["dns_intern"]) if erg["dns_intern"] else "kein Eintrag"},
        {"schritt": "http", "ok": erg["http"] not in (None, 502, 503, 504), "detail": f"{erg['http']} in {erg['ms']} ms" if erg["http"] else "keine Antwort"},
        {"schritt": "tls", "ok": erg["tls_tage"] is not None and erg["tls_tage"] > 0,
         "detail": f"{erg['tls_tage']} Tage" if erg["tls_tage"] is not None else "kein Zertifikat gelesen"},
    ]
