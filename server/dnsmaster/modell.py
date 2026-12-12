"""Führt öffentlichen DNS, internen DNS, Proxy, SSO und Prüfergebnisse zu „Einträgen“ (Schlüssel = Name) zusammen."""
import datetime as dt
from zoneinfo import ZoneInfo

from .adapters.npm import NPM

ZEITZONE = ZoneInfo("UTC")                         # Standard; mit `zeitzone` in der Konfiguration überschreibbar (NPM liefert Ortszeit)
MAIL_TYPEN = {"MX", "TXT", "NS", "SRV", "CAA"}
TOT = (None, 502, 503, 504)                         # Proxy antwortet nicht oder das Ziel dahinter ist tot


def _zeit(s, zone=None):
    if not s:
        return None
    try:
        return dt.datetime.fromisoformat(s.replace(" ", "T")).replace(tzinfo=zone or ZEITZONE)
    except ValueError:
        return None


def zertifikat_info(z, jetzt=None, zone=None):
    jetzt = jetzt or dt.datetime.now(dt.timezone.utc)
    bis = _zeit(z.get("expires_on"), zone)
    return {"id": z["id"], "name": ", ".join(z.get("domain_names", [])) or z.get("nice_name"),
            "gueltig_bis": bis.isoformat() if bis else None,
            "tage": int((bis - jetzt).total_seconds() // 86400) if bis else None}


def _zone(name, zonen):
    passend = [z for z in zonen if name == z or name.endswith("." + z)]
    return max(passend, key=len) if passend else None


def zusammenfuehren(cf, tn, npm, kc, pruef, verwaltet, cfg, jetzt=None):
    jetzt = jetzt or dt.datetime.now(dt.timezone.utc)
    tzone = ZoneInfo(getattr(cfg, "zeitzone", "UTC"))
    geschuetzte_praefixe = set(getattr(cfg, "geschuetzte_praefixe", ()))   # erste Namensteile, nur anzeigen
    proxy_ziele = set(getattr(cfg, "proxy_cname_ziele", ()))               # CNAME-Ziele, die „über den Proxy“ bedeuten
    server = list((tn or {}).keys()) or list(getattr(cfg, "tn", {}).keys())
    listen = npm["listen"] if npm else []
    certs = {z["id"]: z for z in (npm["zertifikate"] if npm else [])}
    hosts = {}
    for h in (npm["hosts"] if npm else []):
        for n in h["domain_names"]:
            hosts[n.lower()] = h
    weiter = {n.lower(): w for w in (npm["weiterleitungen"] if npm else []) for n in w["domain_names"]}
    cf_by, cf_zonen = {}, list((cf or {}).keys())
    for zone, rs in (cf or {}).items():
        for r in rs:
            cf_by.setdefault(r["name"].lower(), []).append(r)
    tn_by = {srv: {} for srv in server}
    tn_zonen = set()
    for srv, rs in (tn or {}).items():
        for r in rs:
            tn_by.setdefault(srv, {}).setdefault(r["name"].lower(), []).append(r)
            tn_zonen.add(r["zone"])
    sso = {}
    for k in (kc or []):
        for h in k["hosts"]:
            sso.setdefault(h.lower(), k)
    namen = set(cf_by).union(*[set(d) for d in tn_by.values()]) | set(hosts) | set(weiter)
    out = []
    for name in sorted(namen):
        hinweise = []
        c_alle = cf_by.get(name, [])
        c_dns = [r for r in c_alle if r["typ"] in ("A", "AAAA", "CNAME")]
        c_mail = [r for r in c_alle if r["typ"] in MAIL_TYPEN]
        c = c_dns[0] if c_dns else (c_mail[0] if c_mail else None)
        t_srv = {srv: tn_by[srv].get(name, []) for srv in tn_by}
        t_alle, t_irgendein = all(t_srv.values()) and bool(t_srv), any(t_srv.values())
        t = next((v[0] for v in t_srv.values() if v), None)
        h = hosts.get(name)
        w = weiter.get(name)
        erster = name.split(".")[0]
        zone = _zone(name, cf_zonen) or (t["zone"] if t else None) or _zone(name, tn_zonen) or name
        nur_geschuetzt = bool(c_mail) and not c_dns and not t and not h
        apex_mail = bool(c_mail) and bool(c_dns or h)
        geschuetzt = nur_geschuetzt or (c_dns and erster in geschuetzte_praefixe and not h) or name.startswith("_acme-challenge")
        # --- Art
        if geschuetzt:
            art = "geschuetzt"
        elif w:
            art = "weiterleitung"
        elif h:
            lan = NPM.zugriff_von(h, listen) == "nur-lan"
            if c and not lan and t:
                art = "beides"
            elif c and not lan:
                art = "oeffentlich"
            else:
                art = "intern"
        elif c_dns or t:
            art = "nur-dns"
        else:
            art = "unbekannt"
        # --- Status und Hinweise
        status = "ok"
        if geschuetzt:
            status = "geschuetzt"
            hinweise.append("Mail-/Dienst-Eintrag, nur anzeigen")
        else:
            if h and not t_alle:
                status = "unvollstaendig"
                hinweise.append("Intern nicht aufgelöst (Technitium fehlt)" if not t_irgendein
                                else "Nicht auf allen Technitium-Servern vorhanden")
            if h and not c and NPM.zugriff_von(h, listen) != "nur-lan":
                status = "unvollstaendig"
                hinweise.append("Kein öffentlicher DNS-Eintrag (Cloudflare fehlt)")
            if t_alle and len({v[0]["inhalt"] for v in t_srv.values()}) > 1:
                status = "abweichend"
                hinweise.append("Die Technitium-Server liefern Unterschiedliches")
            if t and h and t["typ"] == "A" and t["inhalt"] != cfg.tn_ziel_ip:
                status = "abweichend"
                hinweise.append(f"Intern zeigt der Name auf {t['inhalt']}, der Proxy ist {cfg.tn_ziel_ip}")
            zeigt_auf_proxy = (c and c["typ"] == "CNAME" and c["inhalt"] in proxy_ziele) or (t and t["inhalt"] == cfg.tn_ziel_ip)
            if not h and not w and zeigt_auf_proxy:
                status = "veraltet"
                hinweise.append("Zeigt auf NPMplus, aber es gibt keinen Proxy-Host")
            p = pruef.get(name)
            if h and p and p.get("http") in TOT and status in ("ok", "unvollstaendig"):
                status = "veraltet"
                hinweise.append("Ziel antwortet über den Proxy nicht")
            if h and h.get("enabled") is False:
                hinweise.append("Proxy-Host ist ausgeschaltet")
            if h and c and NPM.zugriff_von(h, listen) == "nur-lan":
                hinweise.append("Öffentlicher Eintrag vorhanden, aber der Host ist nur im LAN erreichbar")
            if apex_mail:
                hinweise.append("Mail-Einträge (MX/TXT) an diesem Namen sind geschützt")
        # --- Zertifikat
        zert = None
        if h and h.get("certificate_id") and h["certificate_id"] in certs:
            zert = zertifikat_info(certs[h["certificate_id"]], jetzt, tzone)
            if zert["tage"] is not None and zert["tage"] < 14:
                hinweise.append(f"Zertifikat läuft in {zert['tage']} Tagen ab")
        p = pruef.get(name)
        out.append({
            "name": name, "zone": zone, "art": art, "status": status, "verwaltet": True,
            "angelegt_von_app": bool(verwaltet.get(name, False)),
            "ziel": {"schema": h["forward_scheme"], "host": h["forward_host"], "port": h["forward_port"]} if h else None,
            "quellen": {
                "cloudflare": {"vorhanden": bool(c), "typ": c["typ"] if c else None, "inhalt": c["inhalt"] if c else None,
                               "proxied": c["proxied"] if c else None, "id": c["id"] if c else None},
                "technitium": {"vorhanden": t_irgendein, "ip": t["inhalt"] if t else None,
                               "server": {srv: bool(v) for srv, v in t_srv.items()}},
                "npm": {"vorhanden": bool(h), "id": h["id"] if h else None,
                        "zugriff": NPM.zugriff_von(h, listen) if h else None,
                        "zertifikat_id": h.get("certificate_id") if h else None,
                        "ssl_erzwungen": h.get("ssl_forced") if h else None, "aktiv": h.get("enabled") if h else None}},
            "zertifikat": zert,
            "sso": {"keycloak_client": sso[name]["client"], "aktiv": sso[name]["aktiv"]} if name in sso else None,
            "erreichbar": {"http": p["http"], "ms": p["ms"], "tls_tage": p["tls_tage"], "geprueft": p["zeit"]} if p else None,
            "hinweise": hinweise,
        })
    return out
