#!/usr/bin/env python3
"""Erzeugt die Szenarien für dev/shot.py (alle Bildschirme, Handy/Desktop, hell/dunkel, besondere Zustände).
Nutzung: python3 web/dev/szenarien.py > /tmp/s.json && python3 web/dev/shot.py /tmp/s.json"""
import json
S = []
def add(**k): S.append(k)
M, W = "reset=1&modus=lesen", "reset=1&modus=schreiben"
SUBMIT = "document.querySelector('form').dispatchEvent(new Event('submit',{cancelable:true}))"
FUELLE = "(()=>{const i=[...document.querySelectorAll('input')];[['kino.example.com'],['198.51.100.173'],['8096']].forEach((v,n)=>{i[n].value=v[0];i[n].dispatchEvent(new Event('input'))})})()"
for sch, tag in (("light", "hell"), ("dark", "dunkel")):
    h = dict(w=390, h=844, dpr=2, schema=sch)
    add(datei=f"handy-register-{tag}", zustand=M, hash="#/", **h)
    add(datei=f"handy-detail-{tag}", zustand=M, hash="#/n/wiki.example.com", voll=True, warte=1300, **h)
    add(datei=f"handy-bearbeiten-{tag}", zustand=W, hash="#/n/wiki.example.com/npm", voll=True, warte=1300, **h)
    add(datei=f"handy-bogen-{tag}", zustand=W, hash="#/n/wiki.example.com/technitium", aktion=SUBMIT, warte=1300, pause=1000, **h)
    add(datei=f"handy-bogen-geschuetzt-{tag}", zustand=W, hash="#/n/dns.example.com/cloudflare", aktion=SUBMIT, warte=1300, pause=1000, **h)
    add(datei=f"handy-neu-1-{tag}", zustand=W, hash="#/neu/1", **h)
    add(datei=f"handy-neu-5-{tag}", zustand=W, hash="#/neu/1", aktion=[FUELLE, "location.hash='#/neu/2'", "location.hash='#/neu/3'", "location.hash='#/neu/4'", "location.hash='#/neu/5'"], warte=900, pause=700, **h)
    add(datei=f"handy-zertifikate-{tag}", zustand=M, hash="#/zertifikate", voll=True, warte=1300, **h)
    add(datei=f"handy-zugaenge-{tag}", zustand=M, hash="#/zugaenge", voll=True, warte=1300, **h)
    add(datei=f"handy-protokoll-{tag}", zustand=W, hash="#/protokoll", voll=True, warte=1300, **h)
    add(datei=f"handy-einstellungen-{tag}", zustand=M, hash="#/einstellungen", voll=True, warte=1300, **h)
    d = dict(w=1280, h=800, dpr=1, schema=sch)
    add(datei=f"desktop-register-detail-{tag}", zustand=M, hash="#/n/wiki.example.com", warte=1500, **d)
    add(datei=f"desktop-zonenserie-{tag}", zustand=M, hash="#/n/video.example.com", warte=1500, **d)
    add(datei=f"desktop-bogen-{tag}", zustand=W, hash="#/n/wiki.example.com/technitium", aktion=SUBMIT, warte=1500, pause=1000, **d)
    add(datei=f"desktop-zertifikate-{tag}", zustand=M, hash="#/zertifikate", warte=1300, **d)
    add(datei=f"desktop-zugaenge-{tag}", zustand=M, hash="#/zugaenge", warte=1300, **d)
    add(datei=f"desktop-protokoll-{tag}", zustand=W, hash="#/protokoll", warte=1300, **d)
    add(datei=f"desktop-einstellungen-{tag}", zustand=M, hash="#/einstellungen", warte=1300, **d)
h = dict(w=390, h=844, dpr=2, schema="light")
add(datei="zustand-fehler", zustand=M + "&fehler=1", hash="#/", **h)
add(datei="zustand-leer", zustand=M + "&leer=1", hash="#/", **h)
add(datei="zustand-abgemeldet", zustand=M + "&abgemeldet=1", hash="#/", warte=1300, **h)
add(datei="zustand-adapter-aus", zustand=M + "&adapter_aus=cloudflare", hash="#/", **h)
add(datei="zustand-keine-treffer", zustand=M, hash="#/?suche=zzz", **h)
add(datei="zustand-bogen-fehler", zustand=W, hash="#/n/fehler.example.com", **h)

# ---- Menü, Zertifikat beantragen, Neuer Eintrag, Schreibschalter, Sitzung ----
OEFFNE = lambda i: f"document.querySelectorAll('.zh .mehr')[{i}].click()"
for sch, tag in (("light", "hell"), ("dark", "dunkel")):
    h = dict(w=390, h=844, dpr=2, schema=sch)
    add(datei=f"handy-menue-{tag}", zustand=W, hash="#/", aktion=OEFFNE(4), warte=900, pause=700, **h)
    add(datei=f"handy-register-schreiben-{tag}", zustand=W, hash="#/", warte=900, **h)
    add(datei=f"handy-detail-menue-{tag}", zustand=W, hash="#/n/wiki.example.com", aktion="document.querySelector('.abschnitt .mehr').click()", voll=False, warte=1300, pause=700, **h)
    add(datei=f"handy-zertifikat-neu-{tag}", zustand=W, hash="#/zertifikat-neu", warte=900, **h)
    add(datei=f"handy-neuer-eintrag-{tag}", zustand=W, hash="#/neu-eintrag", warte=900, voll=True, **h)
    add(datei=f"handy-einstellungen-schreiben-{tag}", zustand=W, hash="#/einstellungen", warte=1300, voll=True, **h)
    add(datei=f"handy-zertifikate-schreiben-{tag}", zustand=W, hash="#/zertifikate", warte=1300, voll=True, **h)
    add(datei=f"handy-bogen-loeschen-{tag}", zustand=W, hash="#/", aktion=[OEFFNE(8), "[...document.querySelectorAll('.menue [role=menuitem]')].find((b) => b.textContent.includes('Überall'))?.click() || [...document.querySelectorAll('.menue [role=menuitem]')].find((b) => b.textContent.includes('Nur'))?.click()"], warte=900, pause=1200, voll=True, **h)
add(datei="handy-sitzung-abgelaufen", zustand=W, hash="#/neu-eintrag", aktion=["fetch('/dev/zustand?abgemeldet=1')", "Object.defineProperty(document,'hidden',{value:false,configurable:true}); document.dispatchEvent(new Event('visibilitychange'))"], warte=900, pause=900, w=390, h=844, dpr=2, schema="light")
for sch, tag in (("light", "hell"), ("dark", "dunkel")):
    d = dict(w=1280, h=800, dpr=1, schema=sch)
    add(datei=f"desktop-register-schreiben-{tag}", zustand=W, hash="#/", warte=1300, **d)
    add(datei=f"desktop-menue-{tag}", zustand=W, hash="#/", aktion="document.querySelectorAll('.zh')[5].dispatchEvent(new MouseEvent('contextmenu',{bubbles:true,cancelable:true,clientX:520,clientY:330}))", warte=1300, pause=700, **d)
    add(datei=f"desktop-zertifikate-schreiben-{tag}", zustand=W, hash="#/zertifikate", warte=1300, **d)
    add(datei=f"desktop-zertifikat-neu-{tag}", zustand=W, hash="#/zertifikat-neu", warte=1200, **d)
    add(datei=f"desktop-einstellungen-schreiben-{tag}", zustand=W, hash="#/einstellungen", warte=1300, **d)

json.dump(S, open("/dev/stdout", "w"), ensure_ascii=False)
