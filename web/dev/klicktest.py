#!/usr/bin/env python3
"""Klick-Tests der Oberfläche gegen den Mock (Chromium headless per DevTools-Protokoll, nur Standardbibliothek + websockets).
Nutzung:  python3 web/dev/klicktest.py [Teilname ...]     (startet den Mock selbst auf Port 8781)

Jeder Test: Mock-Zustand setzen, Seite öffnen, JS-Schritte ausführen, dann eine JS-Prüfung, die true liefern muss.
Die Hilfen w(ms), q(sel), qa(sel), klick(x), tippe(x, text), api(pfad) stehen in der Seite bereit."""
import asyncio, json, os, subprocess, sys, tempfile, time, shutil, urllib.request, base64
import websockets

HIER = os.path.dirname(os.path.abspath(__file__))
PORT_MOCK, PORT_CDP = 8781, 9344
BASIS = f"http://127.0.0.1:{PORT_MOCK}"
SHOTS = os.environ.get("SHOT_AUS", os.path.join(HIER, "..", "..", "docs", "screens"))

HILFEN = r"""
window.w = (ms) => new Promise((r) => setTimeout(r, ms));
window.q = (s) => document.querySelector(s);
window.qa = (s) => [...document.querySelectorAll(s)];
window.klick = (x) => { const e = typeof x === 'string' ? q(x) : x; if (!e) throw new Error('nicht gefunden: ' + x); e.click(); };
window.tippe = (x, t) => { const e = typeof x === 'string' ? q(x) : x; if (!e) throw new Error('nicht gefunden: ' + x); e.value = t; e.dispatchEvent(new Event('input', { bubbles: true })); e.dispatchEvent(new Event('change', { bubbles: true })); };
window.api = async (p, o) => (await fetch('/api' + p, o)).json();
window.menuePunkte = () => qa('.menue [role=menuitem]').map((b) => b.textContent.trim());
window.punkt = (t) => qa('.menue [role=menuitem]').find((b) => b.textContent.includes(t));
window.T = () => document.body.innerText.toLowerCase();
window.zustand = (qs) => fetch('/dev/zustand?' + qs).then((r) => r.json());
"""

TESTS = []
def test(name, **k): TESTS.append(dict(name=name, **k))
W = "reset=1&modus=schreiben"; L = "reset=1&modus=lesen"

# ---------- Menü am Register ----------
test("register-hat-mehr-knopf-je-zeile", zustand=W, hash="#/", pruefe="qa('.zh').length > 10 && qa('.zh .mehr').length === qa('.zh').length && qa('.zh .mehr').every((b) => b.getBoundingClientRect().width >= 44)")
test("mehr-knopf-oeffnet-menue-und-esc-schliesst", zustand=W, hash="#/", schritte=["klick(qa('.zh .mehr')[1])", "await w(200)"],
     pruefe="!!q('.menue[role=menu]') && menuePunkte().some((t) => t.includes('Intern')) && menuePunkte().some((t) => t.includes('Name kopieren')) && q('.menue-titel').textContent.length > 3",
     danach=["document.activeElement.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape', bubbles: true }))", "await w(150)"], pruefe2="!q('.menue') && document.activeElement === qa('.zh .mehr')[1]")
test("rechtsklick-oeffnet-dasselbe-menue", zustand=W, hash="#/", schritte=["qa('.zh')[2].dispatchEvent(new MouseEvent('contextmenu', { bubbles: true, cancelable: true, clientX: 300, clientY: 200 }))", "await w(200)"],
     pruefe="!!q('.menue') && menuePunkte().length > 5 && q('.menue-titel').textContent === qa('.zh .n')[2].textContent")
test("langes-druecken-oeffnet-und-verhindert-navigation", zustand=W, hash="#/", schritte=[
     "const z = qa('.zh')[3]; const r = z.getBoundingClientRect(); const o = { bubbles: true, pointerType: 'touch', clientX: r.left + 40, clientY: r.top + 20, button: 0 }; z.dispatchEvent(new PointerEvent('pointerdown', o)); await w(650)",
     "const z = qa('.zh')[3]; z.dispatchEvent(new PointerEvent('pointerup', { bubbles: true, pointerType: 'touch' })); qa('.zh a.zeile')[3].click(); await w(200)"],
     pruefe="!!q('.menue') && location.hash === '#/'")
test("kurzes-tippen-geht-in-den-bogen", zustand=W, hash="#/", schritte=["const z = qa('.zh')[3]; z.dispatchEvent(new PointerEvent('pointerdown', { bubbles: true, pointerType: 'touch', button: 0, clientX: 5, clientY: 5 })); await w(80); z.dispatchEvent(new PointerEvent('pointerup', { bubbles: true, pointerType: 'touch' })); qa('.zh a.zeile')[3].click(); await w(400)"],
     pruefe="location.hash.startsWith('#/n/') && !q('.menue')")
test("scrollen-beim-druecken-bricht-ab", zustand=W, hash="#/", schritte=["const z = qa('.zh')[3]; z.dispatchEvent(new PointerEvent('pointerdown', { bubbles: true, pointerType: 'touch', button: 0, clientX: 50, clientY: 400 })); z.dispatchEvent(new PointerEvent('pointermove', { bubbles: true, pointerType: 'touch', clientX: 50, clientY: 340 })); await w(650)"], pruefe="!q('.menue')")
test("menue-tastatur-pfeile-und-enter", zustand=W, hash="#/", schritte=["klick(qa('.zh .mehr')[0])", "await w(150)", "const m = q('.menue'); m.dispatchEvent(new KeyboardEvent('keydown', { key: 'ArrowDown', bubbles: true })); await w(60)"],
     pruefe="document.activeElement.getAttribute('role') === 'menuitem' && document.activeElement !== qa('.menue [role=menuitem]')[0]",
     danach=["qa('.menue [role=menuitem]')[0].focus(); klick(qa('.menue [role=menuitem]')[0]); await w(500)"], pruefe2="location.hash.startsWith('#/n/') && !q('.menue')")
test("lesemodus-sperrt-schreibende-menuepunkte", zustand=L, hash="#/", schritte=["klick(qa('.zh .mehr')[1])", "await w(150)"],
     pruefe="punkt('Intern').getAttribute('aria-disabled') === 'true' && punkt('Bogen öffnen').getAttribute('aria-disabled') !== 'true' && punkt('Name kopieren').getAttribute('aria-disabled') !== 'true'")
test("menue-schliesst-bei-aussenklick", zustand=W, hash="#/", schritte=["klick(qa('.zh .mehr')[0])", "await w(120)", "q('.menue-deck').dispatchEvent(new PointerEvent('pointerdown', { bubbles: true, cancelable: true })); await w(120)"], pruefe="!q('.menue')")

# ---------- Löschen, Zugriff, Anlegen ----------
test("ueberall-loeschen-braucht-namen-und-loescht", zustand=W, hash="#/n/wiki.example.com", schritte=[
     "klick(q('.stempelreihe .mehr')); await w(150)", "klick(punkt('Überall löschen')); await w(700)"],
     pruefe="location.hash === '#/bogen' && T().includes('überall löschen') && qa('.schritt').length === 2 && qa('.schritt').some((s) => s.innerText.toLowerCase().includes('löschen'))",
     danach=["const b = qa('button').find((x) => x.textContent.includes('Anwenden')); window.__ok1 = b.disabled; tippe('.unterschrift input', 'falsch'); await w(100); window.__ok2 = qa('button').find((x) => x.textContent.includes('Anwenden')).disabled; tippe('.unterschrift input', 'wiki.example.com'); await w(100); klick(qa('button').find((x) => x.textContent.includes('Anwenden'))); await w(800)"],
     pruefe2="window.__ok1 === true && window.__ok2 === true && T().includes('fertig') && !(await api('/eintraege')).some((e) => e.name === 'wiki.example.com')")
test("loeschen-nur-ein-system", zustand=W, hash="#/", schritte=["const z = qa('.zh').find((x) => x.querySelector('.n').textContent === 'wiki.example.com'); klick(z.querySelector('.mehr')); await w(150)", "klick(punkt('Nur öffentlich')); await w(600)"],
     pruefe="location.hash === '#/bogen' && qa('.schritt').length === 1 && T().includes('cloudflare')")
test("zugriff-umstellen-warnt-bei-offen", zustand=W, hash="#/", schritte=["const z = qa('.zh').find((x) => x.querySelector('.n').textContent === 'budget.example.com'); klick(z.querySelector('.mehr')); await w(150)", "klick(punkt('Zugriff öffnen')); await w(700)"],
     pruefe="location.hash === '#/bogen' && T().includes('aus dem internet erreichbar') && T().includes('risiko hoch')")
test("neuer-eintrag-intern-anlegen", zustand=W, hash="#/neu-eintrag", schritte=["tippe(q('input[type=text]'), 'dmtest-x.example.com'); tippe(qa('input[type=text]')[1], '192.0.2.50'); await w(80)", "klick(qa('button').find((b) => b.textContent.includes('Vorschau')))", "await w(700)"],
     pruefe="location.hash === '#/bogen' && T().includes('dmtest-x.example.com') && T().includes('anlegen')",
     danach=["klick(qa('button').find((x) => x.textContent.includes('Anwenden'))); await w(800)"], pruefe2="T().includes('fertig') && (await api('/eintraege')).some((e) => e.name === 'dmtest-x.example.com' && e.angelegt_von_app === true && e.quellen.technitium.vorhanden)")
test("neuer-eintrag-ungueltiger-name", zustand=W, hash="#/neu-eintrag", schritte=["tippe(q('input[type=text]'), 'kein name'); tippe(qa('input[type=text]')[1], '192.0.2.50'); await w(50)", "klick(qa('button').find((b) => b.textContent.includes('Vorschau')))", "await w(300)"], pruefe="location.hash === '#/neu-eintrag' && T().includes('gültigen namen')")
test("menue-neu-im-register", zustand=W, hash="#/", schritte=["klick(qa('button').find((b) => b.textContent.includes('Neu')))", "await w(150)"], pruefe="['Neuer Dienst', 'Neuer Eintrag', 'Neues Zertifikat'].every((t) => menuePunkte().some((x) => x.includes(t)))")
test("neuer-dienst-art-beides-liefert-drei-schritte", zustand=W, hash="#/neu/2", schritte=["await w(300)"], pruefe="qa('.optionen label').map((l) => l.textContent.trim()).join(',') .includes('Beides')",
     danach=["const r = await fetch('/api/neuer-dienst/vorschau', { method: 'POST', headers: { 'Content-Type': 'application/json', 'X-DM-CSRF': 'dev-csrf' }, body: JSON.stringify({ name: 'dmtest-b.example.com', ziel_host: '10.0.0.5', ziel_port: 80, schema: 'http', art: 'beides', zugriff: 'offen' }) }); window.__v = await r.json()"], pruefe2="window.__v.schritte.map((s) => s.system).join() === 'technitium,npm,cloudflare'")

# ---------- Zertifikate ----------
test("zertifikat-beantragen-und-wieder-loeschen", zustand=W, hash="#/zertifikate", schritte=["klick(qa('a.knopf').find((b) => b.textContent.includes('Neues Zertifikat')))", "await w(300)"],
     pruefe="location.hash === '#/zertifikat-neu'",
     danach=["tippe(q('textarea'), 'dmtest-z.example.com'); await w(60)", "klick(qa('button').find((b) => b.textContent.includes('Vorschau')))", "await w(700)"], pruefe2="location.hash === '#/bogen' && T().includes('zertifikat') && T().includes('let')",
     danach2=["klick(qa('button').find((x) => x.textContent.includes('Anwenden'))); await w(800)"], pruefe3="T().includes('fertig') && (await api('/zertifikate')).some((c) => c.domains.includes('dmtest-z.example.com'))")
test("zertifikat-wildcard-nur-mit-dns", zustand=W, hash="#/zertifikat-neu", schritte=["tippe(q('textarea'), '*.neu.example.com'); klick(q('input[name=chal][value=http]')); await w(60)", "klick(qa('button').find((b) => b.textContent.includes('Vorschau')))", "await w(300)"], pruefe="location.hash === '#/zertifikat-neu' && T().includes('wildcard')")
test("zertifikat-menue-loeschen-gesperrt-wenn-benutzt", zustand=W, hash="#/zertifikate", schritte=["klick(qa('.zert .mehr')[0])", "await w(150)"], pruefe="punkt('Löschen').getAttribute('aria-disabled') === 'true' && punkt('Erneuern').getAttribute('aria-disabled') !== 'true'")
test("zertifikat-erneuern-geht-ueber-vorschau", zustand=W, hash="#/zertifikate", schritte=["klick(qa('.zert .knopf').find((b) => b.textContent.includes('Erneuern')))", "await w(700)"], pruefe="location.hash === '#/bogen' && T().includes('zertifikat') && T().includes('ändern')")
test("zertifikat-zuweisen-fokussiert-feld", zustand=W, hash="#/n/wiki.example.com/npm?fokus=zertifikat_id", schritte=["await w(500)"], pruefe="document.activeElement && document.activeElement.tagName === 'SELECT'")

# ---------- Einstellungen, Kopf, Sitzung ----------
test("schreibschalter-aus-und-wieder-an", zustand=W, hash="#/einstellungen", schritte=["await w(300)", "klick(q('.schalter input')); await w(500)"],
     pruefe="q('#kopf .modus').textContent.includes('Nur lesen') && !q('#kopf').classList.contains('schreibt')",
     danach=["klick(q('.schalter input')); await w(500)"], pruefe2="q('#kopf .modus').textContent.includes('Schreiben an') && q('#kopf').classList.contains('schreibt')")
test("kopf-zeigt-geprueft-und-dezent-schreiben-an", zustand=W, hash="#/", schritte=["await w(400)"], pruefe="/geprüft \\d\\d:\\d\\d/.test(q('#kopf .geprueft').textContent) && q('#kopf').classList.contains('schreibt') && getComputedStyle(q('#kopf .modus')).backgroundColor === 'rgba(0, 0, 0, 0)'")
test("sitzung-abgelaufen-zettel-und-entwurf", zustand=W, hash="#/neu-eintrag", schritte=[
     "tippe(q('input[type=text]'), 'entwurf.example.com'); await w(80)", "await zustand('abgemeldet=1')", "window.__t = Date.now(); Object.defineProperty(document, 'hidden', { value: false, configurable: true }); document.dispatchEvent(new Event('visibilitychange')); await w(600)"],
     pruefe="!!q('#sitzung') && q('#sitzung').innerText.toLowerCase().includes('sitzung abgelaufen') && q('input[type=text]').value === 'entwurf.example.com' && q('#kopf .geprueft').textContent.includes('abgelaufen')",
     danach=["window.__href = q('#sitzung a').href; klick(q('#sitzung a')); await w(1500)"], pruefe2="q('input[type=text]') && q('input[type=text]').value === 'entwurf.example.com' && !q('#sitzung')")
test("pruefung-hoechstens-alle-30-sekunden", zustand=W, hash="#/", schritte=["await w(300)", "window.__n = 0; const f = window.fetch; window.fetch = (...a) => { if (String(a[0]).endsWith('/api/ich')) window.__n++; return f(...a); }", "for (let i = 0; i < 6; i++) { document.dispatchEvent(new Event('visibilitychange')); window.dispatchEvent(new Event('focus')); await w(60); }"], pruefe="window.__n <= 1")
test("adapter-aus-punkt-rot", zustand=W + "&adapter_aus=cloudflare", hash="#/", schritte=["await w(400)"], pruefe="!!q('#kopf .adapter .a.aus')")
test("zonenmodell-uebertragung-laeuft-zeigt-serien", zustand=W, hash="#/n/video.example.com", schritte=["await w(700)"],
     pruefe="T().includes('zonenserie') && T().includes('ns1 = 90') && T().includes('ns2 = 89') && T().includes('übertragung läuft') && T().includes('primär') && T().includes('sekundär')")
test("zonenmodell-echte-abweichung-bei-gleicher-serie", zustand=W, hash="#/n/watch.lan.example.com", schritte=["await w(700)"],
     pruefe="T().includes('übertragung prüfen') && !T().includes('übertragung läuft')")


async def lauf(filter_):
    prof = tempfile.mkdtemp(prefix="dm-test-")
    mock = subprocess.Popen([sys.executable, os.path.join(HIER, "mock_server.py"), "--port", str(PORT_MOCK), "--modus", "schreiben"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    chrom = subprocess.Popen(["chromium", "--headless=new", "--no-sandbox", "--disable-gpu", "--hide-scrollbars", f"--remote-debugging-port={PORT_CDP}", f"--user-data-dir={prof}", "about:blank"],
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    ergebnisse = []
    try:
        for _ in range(60):
            try: ziele = json.load(urllib.request.urlopen(f"http://127.0.0.1:{PORT_CDP}/json", timeout=1)); urllib.request.urlopen(BASIS + "/dev/zustand", timeout=1); break
            except Exception: time.sleep(0.25)
        ws_url = next(z["webSocketDebuggerUrl"] for z in ziele if z["type"] == "page")
        async with websockets.connect(ws_url, max_size=64 * 1024 * 1024) as ws:
            nr = 0; fehler = []
            async def cmd(m, **p):
                nonlocal nr; nr += 1; i = nr
                await ws.send(json.dumps({"id": i, "method": m, "params": p}))
                while True:
                    msg = json.loads(await ws.recv())
                    if msg.get("id") == i: return msg.get("result", {}) if "error" not in msg else {"fehler": msg["error"]}
                    ev(msg)
            def ev(m):
                if m.get("method") == "Runtime.exceptionThrown":
                    d = m["params"]["exceptionDetails"]; fehler.append("AUSNAHME " + (d.get("exception", {}).get("description") or d.get("text", ""))[:240])
                elif m.get("method") == "Runtime.consoleAPICalled" and m["params"]["type"] == "error":
                    fehler.append("KONSOLE " + " ".join(str(a.get("value", a.get("description", ""))) for a in m["params"]["args"])[:240])
            for d in ("Page", "Runtime", "Log"): await cmd(d + ".enable")
            await cmd("Page.addScriptToEvaluateOnNewDocument", source=HILFEN)
            await cmd("Emulation.setDeviceMetricsOverride", width=390, height=844, deviceScaleFactor=2, mobile=True)
            async def js(ausdruck, erwartet_wert=True):
                # Schritte laufen als async-Funktion; die Prüfung liefert einen Wert
                src = "(async () => { " + ausdruck + " })()" if not erwartet_wert else "(async () => (" + ausdruck + "))()"
                r = await cmd("Runtime.evaluate", expression=src, awaitPromise=True, returnByValue=True)
                if r.get("exceptionDetails"): return ("AUSNAHME", str(r["exceptionDetails"].get("exception", {}).get("description", r["exceptionDetails"].get("text", "")))[:260])
                return ("ok", r.get("result", {}).get("value"))
            for t in TESTS:
                if filter_ and not any(f in t["name"] for f in filter_): continue
                fehler.clear()
                await cmd("Page.navigate", url="about:blank")
                await cmd("Runtime.evaluate", expression="try { sessionStorage.clear(); localStorage.clear(); } catch (e) {}")
                urllib.request.urlopen(f"{BASIS}/dev/zustand?{t['zustand']}", timeout=5).read()
                await cmd("Page.navigate", url=f"{BASIS}/{t['hash']}")
                await asyncio.sleep(1.2)
                ok, grund = True, ""
                for sk, pk in (("schritte", "pruefe"), ("danach", "pruefe2"), ("danach2", "pruefe3")):
                    for st in t.get(sk, []):
                        r = await js(st, erwartet_wert=False)
                        if r[0] != "ok": ok, grund = False, f"{sk}: {r[1]}"; break
                        await asyncio.sleep(0.15)
                    if not ok: break
                    if t.get(pk):
                        r = await js(t[pk])
                        if r[0] != "ok" or r[1] is not True:
                            ok, grund = False, f"{pk} → {r[1]}  [{t[pk][:110]}]"; break
                if not ok and os.environ.get("DEBUG"):
                    r = await js("({ h: location.hash, t: document.body.innerText.replace(/\\s+/g, ' ').slice(0, 520), schritte: qa('.schritt').length })")
                    grund += "\n         DEBUG " + json.dumps(r[1], ensure_ascii=False)
                if fehler: ok, grund = False, (grund + " | " if grund else "") + "; ".join(fehler[:3])
                ergebnisse.append((t["name"], ok, grund))
                print(("ok     " if ok else "FEHLER ") + t["name"] + ("" if ok else "\n         " + grund), flush=True)
                if t.get("bild"):
                    img = await cmd("Page.captureScreenshot", format="png"); os.makedirs(SHOTS, exist_ok=True)
                    open(os.path.join(SHOTS, t["bild"] + ".png"), "wb").write(base64.b64decode(img["data"]))
    finally:
        chrom.terminate(); mock.terminate(); shutil.rmtree(prof, ignore_errors=True)
    bad = [e for e in ergebnisse if not e[1]]
    print(f"\n{len(ergebnisse) - len(bad)} von {len(ergebnisse)} Klick-Tests bestanden")
    return 1 if bad else 0

if __name__ == "__main__":
    sys.exit(asyncio.run(lauf(sys.argv[1:])))
