"""SQLite: Protokoll, Schnappschüsse, Vorschauen, Prüfergebnisse, Sitzungen. Eine Verbindung je Thread, WAL."""
import json
import sqlite3
import threading

SCHEMA = """
CREATE TABLE IF NOT EXISTS protokoll (
  id INTEGER PRIMARY KEY, zeit TEXT NOT NULL, akteur TEXT NOT NULL, aktion TEXT NOT NULL,
  system TEXT, name TEXT, ergebnis TEXT NOT NULL, details TEXT, schnappschuss TEXT);
CREATE INDEX IF NOT EXISTS ix_prot_name ON protokoll(name);
CREATE TABLE IF NOT EXISTS schnappschuesse (
  id TEXT PRIMARY KEY, zeit TEXT NOT NULL, system TEXT NOT NULL, grund TEXT, groesse INTEGER, inhalt TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS vorschauen (
  id TEXT PRIMARY KEY, zeit TEXT NOT NULL, gueltig_bis TEXT NOT NULL, nutzlast TEXT NOT NULL,
  schritte TEXT NOT NULL, geschuetzt INTEGER NOT NULL DEFAULT 0, benutzt INTEGER NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS verwaltet (name TEXT PRIMARY KEY, wert INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS pruefungen (
  name TEXT PRIMARY KEY, zeit TEXT NOT NULL, http INTEGER, ms INTEGER, tls_tage INTEGER, dns_intern TEXT, detail TEXT);
CREATE TABLE IF NOT EXISTS sitzungen (
  id TEXT PRIMARY KEY, zeit TEXT NOT NULL, ablauf TEXT NOT NULL, nutzer TEXT, csrf TEXT NOT NULL,
  state TEXT, nonce TEXT, danach TEXT);
CREATE TABLE IF NOT EXISTS einstellungen (key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS adapter_status (system TEXT PRIMARY KEY, ok INTEGER, meldung TEXT, zuletzt TEXT);
"""


def _open(path, shared=False):
    c = sqlite3.connect(path, check_same_thread=not shared, timeout=15)
    c.row_factory = sqlite3.Row
    if path != ":memory:":
        c.execute("PRAGMA journal_mode=WAL")
    c.execute("PRAGMA busy_timeout=15000")
    c.execute("PRAGMA foreign_keys=ON")
    return c


class Con:
    def __init__(self, path):
        self.path = path
        self._local = threading.local()
        self._shared = _open(path, shared=True) if path == ":memory:" else None

    def _conn(self):
        if self._shared is not None:
            return self._shared
        c = getattr(self._local, "c", None)
        if c is None:
            c = self._local.c = _open(self.path)
        return c

    def __getattr__(self, name):
        return getattr(self._conn(), name)


def connect(path=":memory:"):
    con = Con(path)
    con._conn().executescript(SCHEMA)
    return con


def einstellung(con, key, default=None):
    r = con.execute("SELECT value FROM einstellungen WHERE key=?", (key,)).fetchone()
    return json.loads(r["value"]) if r else default


def setze_einstellung(con, key, value):
    con.execute("INSERT INTO einstellungen(key,value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                (key, json.dumps(value)))
    con.commit()


def schreiben_an(cfg, con):
    """Schreibschalter: Wert aus der Oberfläche (SQLite) hat Vorrang, sonst DNSMASTER_SCHREIBEN. Überlebt Neustarts."""
    v = einstellung(con, "schreiben")
    return bool(cfg.schreiben) if v is None else bool(v)
