#!/usr/bin/env python3
"""Entwicklungswerkzeug: steuert Chromium (headless) per DevTools-Protokoll, macht Screenshots und sammelt Konsolenfehler.
Nutzung (Mock muss laufen):  python3 web/dev/shot.py szenarien.json   (siehe Szenarienformat unten)

Szenario: {"datei":"register-handy-hell","w":390,"h":844,"dpr":2,"schema":"light|dark","zustand":"modus=schreiben&reset=1",
           "hash":"#/","aktion":"JS-Ausdruck (wird im Seitenkontext ausgeführt)","warte":900,"voll":true}"""
import asyncio, json, os, subprocess, sys, time, urllib.request, shutil, tempfile
import websockets

BASIS = os.environ.get("MOCK", "http://127.0.0.1:8780")
AUS = os.environ.get("SHOT_AUS", os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "docs", "screens"))
PORT = 9333

async def main(pfad):
    szen = json.load(open(pfad))
    prof = tempfile.mkdtemp(prefix="dm-chrome-")
    proc = subprocess.Popen(["chromium", "--headless=new", "--no-sandbox", "--disable-gpu", "--hide-scrollbars", f"--remote-debugging-port={PORT}", f"--user-data-dir={prof}",
                             "--force-device-scale-factor=1", "about:blank"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        for _ in range(60):
            try: ziele = json.load(urllib.request.urlopen(f"http://127.0.0.1:{PORT}/json", timeout=1)); break
            except Exception: time.sleep(0.25)
        ws_url = next(z["webSocketDebuggerUrl"] for z in ziele if z["type"] == "page")
        async with websockets.connect(ws_url, max_size=64 * 1024 * 1024) as ws:
            nr = 0; fehler = []
            async def cmd(methode, **p):
                nonlocal nr; nr += 1; i = nr
                await ws.send(json.dumps({"id": i, "method": methode, "params": p}))
                while True:
                    m = json.loads(await ws.recv())
                    if m.get("id") == i: return m.get("result", {}) if "error" not in m else {"fehler": m["error"]}
                    ereignis(m)
            def ereignis(m):
                if m.get("method") == "Runtime.exceptionThrown":
                    d = m["params"]["exceptionDetails"]; fehler.append("AUSNAHME " + (d.get("exception", {}).get("description") or d.get("text", ""))[:300])
                elif m.get("method") == "Runtime.consoleAPICalled" and m["params"]["type"] in ("error", "warning"):
                    fehler.append(m["params"]["type"].upper() + " " + " ".join(str(a.get("value", a.get("description", ""))) for a in m["params"]["args"])[:300])
                elif m.get("method") == "Log.entryAdded" and m["params"]["entry"]["level"] in ("error",):
                    fehler.append("LOG " + m["params"]["entry"]["text"][:200] + " " + m["params"]["entry"].get("url", ""))
            for d in ("Page", "Runtime", "Log", "Network"): await cmd(d + ".enable")
            for s in szen:
                fehler.clear()
                w, h, dpr = s.get("w", 390), s.get("h", 844), s.get("dpr", 2)
                await cmd("Emulation.setDeviceMetricsOverride", width=w, height=h, deviceScaleFactor=dpr, mobile=w < 700)
                await cmd("Emulation.setEmulatedMedia", features=[{"name": "prefers-color-scheme", "value": "dark" if s.get("schema") == "dark" else "light"}])
                if s.get("zustand"): urllib.request.urlopen(f"{BASIS}/dev/zustand?{s['zustand']}", timeout=5).read()
                await cmd("Page.navigate", url="about:blank"); 
                await cmd("Page.navigate", url=f"{BASIS}/{s.get('hash', '#/')}")
                await asyncio.sleep(s.get("warte", 900) / 1000)
                if s.get("hash2"):
                    await cmd("Runtime.evaluate", expression=f"location.hash={json.dumps(s['hash2'])}"); await asyncio.sleep(s.get("warte", 900) / 1000)
                for a in ([s["aktion"]] if isinstance(s.get("aktion"), str) else s.get("aktion", [])):
                    r = await cmd("Runtime.evaluate", expression=a, awaitPromise=True, returnByValue=True)
                    if r.get("exceptionDetails"): fehler.append("AKTION " + str(r["exceptionDetails"].get("exception", {}).get("description", ""))[:200])
                    await asyncio.sleep(s.get("pause", 500) / 1000)
                if s.get("auswerten"):
                    r = await cmd("Runtime.evaluate", expression=s["auswerten"], returnByValue=True, awaitPromise=True)
                    print("  >", s["datei"], json.dumps(r.get("result", {}).get("value"), ensure_ascii=False)[:600])
                clip = {}
                if s.get("voll"):
                    hhh = (await cmd("Runtime.evaluate", expression="Math.max(document.documentElement.scrollHeight, document.body.scrollHeight)", returnByValue=True))["result"]["value"]
                    clip = {"captureBeyondViewport": True, "clip": {"x": 0, "y": 0, "width": w, "height": min(hhh, s.get("max_h", 2600)), "scale": 1}}
                img = await cmd("Page.captureScreenshot", format="png", **clip)
                os.makedirs(AUS, exist_ok=True)
                import base64
                open(os.path.join(AUS, s["datei"] + ".png"), "wb").write(base64.b64decode(img["data"]))
                print(("FEHLER " if fehler else "ok     ") + s["datei"], *(["\n   " + f for f in fehler[:6]]))
    finally:
        proc.terminate(); shutil.rmtree(prof, ignore_errors=True)

asyncio.run(main(sys.argv[1]))
