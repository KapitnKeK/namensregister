// Namensregister: Router, Zustand, Kopfstreifen. Ansichten in ansichten.js, Bausteine in ui.js, Server in api.js.
import { h, leeren, ico, zettel, knopf } from './ui.js';
import { get, Z, ApiFehler } from './api.js';
import * as V from './ansichten.js';

const S = { ich: null, einst: null, bogen: null, neu: null, _e: null, _ez: 0, _z: null, _zz: 0, scrollListe: 0 };
const $ = (id) => document.getElementById(id);
const enc = encodeURIComponent;
const wide = window.matchMedia('(min-width: 960px)');

const ctx = {
  S,
  get schreiben() { return !!S.ich && S.ich.modus === 'schreiben'; },
  nav: (hash) => { if (location.hash === hash) render(); else location.hash = hash; },
  setQuery(q) {
    const base = (location.hash.split('?')[0]) || '#/';
    const p = Object.entries(q).filter(([, v]) => v).map(([k, v]) => `${k}=${enc(v)}`).join('&');
    history.replaceState(null, '', base + (p ? '?' + p : ''));
  },
  verwerfen() { S._e = null; S._z = null; },
  async eintraege(neu) { if (!neu && S._e && Date.now() - S._ez < 20000) return S._e; S._e = await get('/eintraege'); S._ez = Date.now(); return S._e; },
  async zertifikate(neu) { if (!neu && S._z && Date.now() - S._zz < 20000) return S._z; S._z = await get('/zertifikate'); S._zz = Date.now(); return S._z; },
  async einstellungen(neu) { if (!neu && S.einst) return S.einst; S.einst = await get('/einstellungen'); return S.einst; },
  thema(v) { try { localStorage.setItem('dm-thema', v); } catch (e) { /* egal */ } document.documentElement.setAttribute('data-thema', v === 'system' ? 'system' : v); },
  melde(err) { $('inhalt').prepend(V.fehlerZettel(err)); window.scrollTo(0, 0); },
  ichNeu: () => ladeIch(),
  kurz(text) {                      // kleine Einblendung unten („Kopiert“)
    let k = $('kurz'); if (!k) { k = h('div', { id: 'kurz', role: 'status' }); document.body.append(k); }
    k.textContent = text; k.classList.add('an'); clearTimeout(k._t); k._t = setTimeout(() => k.classList.remove('an'), 1600);
  },
};

/* ---------- Reiter ---------- */
const REITER = [['register', 'Register', 'register', '#/'], ['zertifikate', 'Zertifikate', 'siegel', '#/zertifikate'], ['zugaenge', 'Zugänge', 'schluessel', '#/zugaenge'],
  ['protokoll', 'Protokoll', 'feder', '#/protokoll'], ['einstellungen', 'Einstellungen', 'regler', '#/einstellungen']];
function baueReiter() {
  const nav = $('reiter'); leeren(nav);
  nav.append(h('div', { class: 'marke' }, h('b', null, 'Namensregister'), h('span', { class: 'cond' }, (S.ich && S.ich.titel) || '')),
    ...REITER.map(([id, t, i, href]) => h('a', { href, 'data-reiter': id }, ico(i), h('span', null, t))));
}
function reiterAktiv(id) { document.querySelectorAll('#reiter a').forEach((a) => { if (a.dataset.reiter === id) a.setAttribute('aria-current', 'page'); else a.removeAttribute('aria-current'); }); }

/* ---------- Kopfstreifen ---------- */
const hhmm = (d) => d.toLocaleTimeString('de-DE', { hour: '2-digit', minute: '2-digit' });
function zeichneKopf(fehler) {  // fehler: true = keine Verbindung, 'auth' = nicht angemeldet
  const k = $('kopf'); leeren(k);
  const ich = S.ich;
  k.classList.toggle('schreibt', !!ich && ich.modus === 'schreiben');
  if (!ich) { k.style.setProperty('--modus', 'var(--mute)'); k.append(h('span', { class: 'modus' }, ico(fehler === 'auth' ? 'schloss' : 'auge', 'k'), fehler === 'auth' ? 'Nicht angemeldet' : fehler ? 'Keine Verbindung' : 'Lädt')); return; }
  const lesen = ich.modus !== 'schreiben';
  k.style.setProperty('--modus', lesen ? 'var(--ocker)' : 'var(--rot)');
  const alt = S.sitzung === 'abgelaufen';
  k.append(h('span', { class: 'modus', title: lesen ? 'Der Server schreibt nichts.' : 'Änderungen werden nach Bestätigung geschrieben.' }, ico(lesen ? 'auge' : 'stift', 'k'), lesen ? 'Nur lesen' : 'Schreiben an'),
    S.geprueft ? h('span', { class: 'geprueft' + (alt ? ' alt' : ''), title: alt ? 'Die Anmeldung ist abgelaufen' : `Anmeldung geprüft um ${hhmm(S.geprueft)}` },
      alt ? [ico('schloss', 'k'), h('span', { class: 'lang' }, 'Sitzung '), 'abgelaufen'] : [ico('haken', 'k'), h('span', { class: 'lang' }, 'Anmeldung '), h('span', { class: 'wort' }, 'geprüft '), hhmm(S.geprueft)]) : null,
    h('div', { class: 'adapter' }, (ich.adapter || []).map((a) => h('span', { class: 'a' + (a.ok ? '' : ' aus'), title: `${(a.system)}: ${a.meldung || (a.ok ? 'erreichbar' : 'nicht erreichbar')}` }, h('i'), (({ cloudflare: 'CF', technitium: 'DNS', npm: 'NPM', keycloak: 'SSO' })[a.system]) || a.system,
      h('span', { class: 'nur-leser' }, a.ok ? ' erreichbar' : ' nicht erreichbar')))));
}
async function ladeIch() {
  try { S.ich = await get('/ich'); Z.csrf = S.ich.csrf; S.geprueft = new Date(); S.sitzung = 'ok'; sitzungsZettel(false); zeichneKopf(); return true; }
  catch (err) {
    const auth = err instanceof ApiFehler && err.status === 401;
    if (S.ich && (auth || (err instanceof ApiFehler && err.status === 0))) {          // laufende Arbeit behalten
      if (auth) { S.sitzung = 'abgelaufen'; sitzungsZettel(true); }
      zeichneKopf(); return err;
    }
    S.ich = null; zeichneKopf(auth ? 'auth' : err instanceof ApiFehler && err.status === 0); return err;
  }
}

/* ---------- Sitzung: Prüfung beim Öffnen des Tabs, Hinweiszettel, Entwurf retten ---------- */
const ENTWURF = 'dm-entwurf';
function felderSammeln() { return [...document.querySelectorAll('#inhalt input, #inhalt select, #inhalt textarea, #seite input, #seite select, #seite textarea')]; }
function entwurfSichern() {
  try {
    const felder = felderSammeln().map((e) => (e.type === 'checkbox' || e.type === 'radio' ? { c: e.checked } : { v: e.value }));
    sessionStorage.setItem(ENTWURF, JSON.stringify({ hash: location.hash, zeit: Date.now(), felder, neu: S.neu, neuEintrag: S.neuEintrag, zertNeu: S.zertNeu, bogen: S.bogen }));
  } catch (e) { /* kein Speicher: dann eben nicht */ }
}
function entwurfLaden() {      // vor dem ersten Zeichnen: Zustand der Assistenten und des Änderungsbogens zurückholen
  try {
    const d = JSON.parse(sessionStorage.getItem(ENTWURF) || 'null');
    if (!d || Date.now() - d.zeit > 30 * 60 * 1000) { sessionStorage.removeItem(ENTWURF); return; }
    ['neu', 'neuEintrag', 'zertNeu', 'bogen'].forEach((k) => { if (d[k]) S[k] = d[k]; });
    S._entwurf = d;
  } catch (e) { /* ignorieren */ }
}
function entwurfFelder() {     // nach dem Zeichnen: Feldwerte (nur wenn dieselbe Seite und gleiche Feldanzahl)
  const d = S._entwurf; if (!d) return;
  if (d.hash !== location.hash) return;
  const f = felderSammeln();
  if (f.length === d.felder.length) { f.forEach((e, i) => { const x = d.felder[i]; if ('c' in x) e.checked = x.c; else if ('v' in x && e.type !== 'file') e.value = x.v; e.dispatchEvent(new Event('input')); }); ctx.kurz('Entwurf wiederhergestellt'); }
  S._entwurf = null; try { sessionStorage.removeItem(ENTWURF); } catch (e) { /* egal */ }
}
function sitzungsZettel(an) {
  let z = $('sitzung');
  if (!an) { if (z) z.remove(); return; }
  if (z) return;
  entwurfSichern();
  z = h('div', { id: 'sitzung', class: 'sitzung-zettel-aussen' }, zettel('rot', 'Sitzung abgelaufen', 'Deine Anmeldung ist abgelaufen. Deine Eingaben bleiben erhalten, nach dem Anmelden bist du wieder hier.',
    knopf('Anmelden', { voll: true, icon: 'schild', href: '/anmelden?danach=' + enc('/' + location.hash), onclick: () => entwurfSichern() })));
  z.firstChild.classList.add('sitzung-zettel');
  $('kopf').after(z);
}
let letztePruefung = 0;
function pruefeLogin(erzwingen) {
  if (!erzwingen && Date.now() - letztePruefung < 30000) return;     // höchstens alle 30 Sekunden
  letztePruefung = Date.now();
  return ladeIch();
}

/* ---------- Router ---------- */
function parse(hash) {
  const roh = (hash ?? location.hash).replace(/^#/, '');
  const [pfad, query = ''] = roh.split('?');
  const t = pfad.split('/').filter(Boolean).map((x) => { try { return decodeURIComponent(x); } catch { return x; } });
  const q = Object.fromEntries(new URLSearchParams(query));
  return { k: t[0] || '', name: t[1], system: t[2], nr: t[1], q };
}
const hauptFuer = (r) => (el) => {
  switch (r.k) {
    case 'zertifikate': return V.zertifikate(ctx, el);
    case 'zugaenge': return V.zugaenge(ctx, el);
    case 'protokoll': return V.protokoll(ctx, el);
    case 'einstellungen': return V.einstellungen(ctx, el);
    case 'neu': return V.neuerDienst(ctx, el, r.nr);
    case 'neu-eintrag': return V.neuerEintrag(ctx, el);
    case 'zertifikat-neu': return V.zertifikatNeu(ctx, el);
    case 'anmelden': return V.anmelden(ctx, el);
    default: return V.register(ctx, el, r.q, r.k === 'n' ? r.name : null);
  }
};
const TITEL = { '': 'Register', n: 'Register', zertifikate: 'Zertifikate', zugaenge: 'Zugänge', protokoll: 'Protokoll', einstellungen: 'Einstellungen', neu: 'Neuer Dienst', 'neu-eintrag': 'Neuer Eintrag', 'zertifikat-neu': 'Neues Zertifikat', bogen: 'Änderungsbogen', anmelden: 'Anmelden' };
let letzteSeite = null;

async function render() {
  const r = parse();
  const breit = wide.matches;
  let haupt, seite = null, reiter = 'register';
  if (r.k === 'n') seite = r.system ? (el) => V.bearbeiten(ctx, el, r.name, r.system, r.q) : (el) => V.detail(ctx, el, r.name, r.q);
  if (r.k === 'bogen') {
    seite = (el) => V.bogen(ctx, el);
    const von = S.bogen && S.bogen.von ? parse(S.bogen.von) : { k: '', q: {} };
    haupt = hauptFuer(von); reiter = REITER.find((x) => x[0] === von.k) ? von.k : 'register';
  } else {
    haupt = hauptFuer(r); reiter = r.k === 'zertifikat-neu' ? 'zertifikate' : REITER.find((x) => x[0] === r.k) ? r.k : 'register';
  }
  reiterAktiv(reiter);
  document.title = `${TITEL[r.k] || 'Namensregister'} · Namensregister`;
  const inhalt = $('inhalt'), sd = $('seite');
  $('huelle').classList.toggle('mit-seite', breit && !!seite);
  const schluessel = breit ? r.k : location.hash.split('?')[0];
  if (!breit && letzteSeite === '#/' && schluessel !== '#/' ) S.scrollListe = window.scrollY;
  if (!breit && seite) { leeren(sd); await seite(leeren(inhalt)); }
  else { await haupt(leeren(inhalt)); if (breit && seite) await seite(leeren(sd)); else leeren(sd); }
  if (schluessel !== letzteSeite) {
    if (!breit && schluessel === '#/' && S.scrollListe) window.scrollTo(0, S.scrollListe); else if (!(breit && r.k === 'n' && letzteSeite === 'n')) window.scrollTo(0, 0);
  }
  if (breit) sd.scrollTop = 0;
  letzteSeite = schluessel;
}

window.addEventListener('hashchange', render);
wide.addEventListener('change', () => { letzteSeite = null; render(); });
window.addEventListener('dm-401', () => {
  if (S.ich) { S.sitzung = 'abgelaufen'; sitzungsZettel(true); zeichneKopf(); }        // laufende Arbeit nicht wegnavigieren
  else if (location.hash !== '#/anmelden') location.hash = '#/anmelden';
});
document.addEventListener('visibilitychange', () => { if (!document.hidden) pruefeLogin(); });
window.addEventListener('focus', () => pruefeLogin());
window.addEventListener('pageshow', (ev) => { if (ev.persisted) pruefeLogin(true); });
setInterval(() => { if (!document.hidden) pruefeLogin(true); }, 60000);

/* ---------- Start ---------- */
(async function start() {
  entwurfLaden(); baueReiter(); zeichneKopf();
  const ok = await ladeIch();
  if (ok === true) { try { const e = await ctx.einstellungen(); ctx.thema(e.darstellung || 'system'); } catch (e) { /* Darstellung bleibt */ } }
  else if (ok instanceof ApiFehler && ok.status === 401) location.hash = '#/anmelden';
  if (!location.hash) location.hash = '#/';
  await render(); entwurfFelder();
})();
