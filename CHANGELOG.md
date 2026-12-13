# Changelog

## 0.2.0

**English**
- **Internal DNS (Technitium) in the zone model.** One *primary* server is the source of truth and the only one that is written; any number of *secondaries* follow by zone transfer and are only read and compared. Records live inside their zone; the app never creates or deletes zones.
- Zone serials (SOA) tell "zone transfer still running" (secondary serial < primary serial) from "really differs" (same serial, different content). The register and the detail sheet show roles and serials.
- After a write the adapter checks the primary immediately and gives the secondaries `warten_s` seconds (default 20) to catch up, triggering one `zones/resync` after half of that time. A secondary that is still behind is reported, **not** rolled back.
- Writing to a secondary is refused in code (`technitium_sekundaer`); only `zones/resync` is allowed there.
- New config keys under `adapter.technitium`: `primaer`, `zonen`, `interne_zonen`, `warten_s`, `pruefabstand_s`. Protected apex names now include the listed `zonen`.
- **Breaking:** before, *all* configured Technitium servers were written and had to be identical. Now only the first server (or `primaer:`) is written; all others are treated as secondaries and must be set up for zone transfer (see docs/ADAPTER.md). The old "delete the whole single-name zone" behaviour is gone.
- API: `quellen.technitium` gains `primaer`, `serien`, `uebertragung_laeuft`; `/api/zonen` gains `server`, `serie`, status `uebertragung`. See API.md.
- Tests: transfer fake with *immediate / stuck / after resync*, proof that nothing is ever written to a secondary, several secondaries, zone list. Demo data and screenshots use the zone model.

**Deutsch**
- **Interner DNS (Technitium) im Zonenmodell.** Ein *Primärserver* ist die Wahrheit und der einzige, auf dem geschrieben wird; beliebig viele *Sekundärserver* folgen per Zonenübertragung und werden nur gelesen und verglichen. Datensätze liegen in ihrer Zone; die App legt nie Zonen an oder löscht sie.
- Die Zonenserien (SOA) unterscheiden „Übertragung läuft“ von „weicht wirklich ab“. Register und Detailbogen zeigen Rollen und Serien.
- Nach dem Schreiben prüft der Adapter den Primärserver sofort und gibt den Sekundärservern `warten_s` Sekunden (Vorgabe 20); nach der halben Zeit wird einmal `zones/resync` angestoßen. Ein Sekundärserver, der noch hinterherhinkt, wird gemeldet, **nicht** zurückgerollt.
- Schreiben auf einen Sekundärserver wird im Code verweigert; erlaubt ist dort nur `zones/resync`.
- Neue Konfiguration unter `adapter.technitium`: `primaer`, `zonen`, `interne_zonen`, `warten_s`, `pruefabstand_s`.
- **Bruch:** Früher wurden *alle* Technitium-Server beschrieben und mussten gleich bleiben. Jetzt wird nur der erste Server (oder `primaer:`) beschrieben, alle anderen gelten als Sekundärserver und brauchen eine eingerichtete Zonenübertragung (docs/ADAPTER.md). Das Löschen ganzer Einzelzonen entfällt.

## 0.1.0
First public release.
