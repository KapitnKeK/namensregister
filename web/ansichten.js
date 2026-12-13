// Ansichten des Namensregisters. Jede Funktion füllt ein Element; Daten kommen nur über ../API.md.
import { h, ico, leeren, anhaengen, stempel, artStempel, statusStempel, knopf, zettel, marke, band, stufe, zeit, datum, tageText, tagenText, ART, STATUS, SYSTEM } from './ui.js';
import { get, post, put, ApiFehler } from './api.js';
import { oeffnen, mehrKnopf, anbinden } from './menue.js';

const enc = encodeURIComponent;
const NAMEN = /^(?=.{4,253}$)([a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,}$/i;
const anh = (el, ...kinder) => anhaengen(el, kinder);
const qs = (q) => { const p = Object.entries(q || {}).filter(([, v]) => v); return p.length ? '?' + p.map(([k, v]) => `${k}=${enc(v)}`).join('&') : ''; };

/* ---------- Gemeinsames ---------- */
export function fehlerZettel(err, nochmal) {
  if (err instanceof ApiFehler && err.status === 401) {
    return zettel('ocker', 'Nicht angemeldet', 'Du bist nicht angemeldet.', knopf('Anmelden', { href: '/anmelden', voll: true, icon: 'schild' }));
  }
  const netz = err instanceof ApiFehler && err.status === 0;
  return zettel('rot', netz ? 'Keine Verbindung' : 'Fehler', netz ? 'Der Server antwortet nicht.' : (err.message || 'Unbekannter Fehler.'),
    nochmal ? knopf('Noch einmal', { icon: 'abgleich', onclick: nochmal }) : null);
}
const lesenHinweis = () => zettel('ocker', 'Nur lesen', 'Schreiben ist aus. Ändern, Anlegen und Löschen sind gesperrt.');
const schreibtitel = (ctx) => (ctx.schreiben ? null : 'Schreiben ist aus');
const skelett = (n = 6) => h('div', { 'aria-busy': 'true', 'aria-label': 'Lädt' }, Array.from({ length: n }, () => h('div', { class: 'skelett' })));
const AUS_TEXT = 'Schreiben ist aus (Einstellungen)';
const kopieren = async (text, ctx) => {
  try { await navigator.clipboard.writeText(text); }
  catch (e) { const t = h('textarea', { style: 'position:fixed;opacity:0' }); t.value = text; document.body.append(t); t.select(); try { document.execCommand('copy'); } catch (x) { /* egal */ } t.remove(); }
  if (ctx && ctx.kurz) ctx.kurz('Kopiert');
};
const zielText = (e) => { const z = e.ziel; return z && z.host ? `${z.schema || 'http'}://${z.host}${z.port ? ':' + z.port : ''}` : null; };

/** Alle Aktionen für einen Namen: dasselbe Menü im Register (⋯, Rechtsklick, langes Drücken) und im Detailbogen. */
function eintragsPunkte(ctx, e, q) {
  const aus = ctx.schreiben ? null : AUS_TEXT;
  const Q = e.quellen, enc1 = enc(e.name), qq = qs(q);
  const vorhanden = [['technitium', Q.technitium.vorhanden], ['cloudflare', Q.cloudflare.vorhanden], ['npm', Q.npm.vorhanden]].filter(([, v]) => v).map(([k]) => k);
  const p = [{ text: 'Bogen öffnen', icon: 'register', href: `#/n/${enc1}${qq}` }, { trenner: true },
    { text: Q.technitium.vorhanden ? 'Intern ändern' : 'Intern anlegen', icon: 'rack', href: `#/n/${enc1}/technitium${qq}`, aus },
    { text: Q.cloudflare.vorhanden ? 'Öffentlich ändern' : 'Öffentlich anlegen', icon: 'wolke', href: `#/n/${enc1}/cloudflare${qq}`, aus },
    { text: Q.npm.vorhanden ? 'Proxy-Host ändern' : 'Proxy-Host anlegen', icon: 'weiche', href: `#/n/${enc1}/npm${qq}`, aus }];
  if (Q.npm.vorhanden) {
    const lan = Q.npm.zugriff === 'nur-lan';
    p.push({ text: lan ? 'Zugriff öffnen (offen)' : 'Zugriff auf nur LAN stellen', icon: 'schloss', onclick: () => zugriffUmstellen(ctx, e), aus, stempel: lan ? null : 'offen' },
      { text: 'Zertifikat zuweisen', icon: 'siegel', href: `#/n/${enc1}/npm?fokus=zertifikat_id`, aus });
  }
  p.push({ text: 'Jetzt prüfen', icon: 'abgleich', href: `#/n/${enc1}?pruefen=1` }, { trenner: true },
    { text: 'Name kopieren', icon: 'kopie', onclick: () => kopieren(e.name, ctx) });
  if (zielText(e)) p.push({ text: 'Ziel kopieren', icon: 'kopie', onclick: () => kopieren(zielText(e), ctx) });
  if (vorhanden.length) {
    p.push({ trenner: true }, { kopf: 'Löschen aus' });
    const T = { technitium: 'Nur intern (Technitium)', cloudflare: 'Nur öffentlich (Cloudflare)', npm: 'Proxy-Host (NPMplus)' };
    vorhanden.forEach((k) => p.push({ text: T[k], icon: 'papierkorb', gefahr: true, aus, onclick: () => loeschen(ctx, e, [k]) }));
    if (vorhanden.length > 1) p.push({ text: 'Überall löschen', icon: 'papierkorb', gefahr: true, aus, stempel: `${vorhanden.length} Systeme`, onclick: () => loeschen(ctx, e, vorhanden) });
  }
  return p;
}
/** Menü für einen Abschnitt (ein System) im Detailbogen. */
function systemPunkte(ctx, e, system, q) {
  const aus = ctx.schreiben ? null : AUS_TEXT, Q = e.quellen[system], enc1 = enc(e.name), qq = qs(q), S = SYSTEM[system];
  const p = [{ kopf: S.t }, { text: Q.vorhanden ? 'Bearbeiten' : 'Anlegen', icon: Q.vorhanden ? 'stift' : 'plus', href: `#/n/${enc1}/${system}${qq}`, aus }];
  if (system === 'npm' && Q.vorhanden) {
    const lan = Q.zugriff === 'nur-lan';
    p.push({ text: lan ? 'Zugriff öffnen (offen)' : 'Zugriff auf nur LAN stellen', icon: 'schloss', onclick: () => zugriffUmstellen(ctx, e), aus },
      { text: 'Zertifikat zuweisen', icon: 'siegel', href: `#/n/${enc1}/npm?fokus=zertifikat_id`, aus });
  }
  const wert = system === 'cloudflare' ? Q.inhalt : system === 'technitium' ? Q.ip : zielText(e);
  if (Q.vorhanden && wert) p.push({ text: 'Wert kopieren', icon: 'kopie', onclick: () => kopieren(String(wert), ctx) });
  if (Q.vorhanden) p.push({ trenner: true }, { text: `Aus ${S.t} löschen`, icon: 'papierkorb', gefahr: true, aus, onclick: () => loeschen(ctx, e, [system]) });
  return p;
}
async function zugriffUmstellen(ctx, e) {
  try {
    const d = await get('/eintraege/' + enc(e.name));
    const r = (d.roh || {}).npm;
    if (!r) throw new ApiFehler(404, { meldung: 'Der Proxy-Host wurde nicht gefunden.' });
    const neu = d.quellen.npm.zugriff === 'nur-lan' ? 'offen' : 'nur-lan';
    const daten = { schema: r.forward_scheme, ziel_host: r.forward_host, ziel_port: r.forward_port, zugriff: neu, zertifikat_id: r.certificate_id || null, ssl_erzwungen: r.ssl_forced !== false, websocket: r.allow_websocket_upgrade !== false };
    const v = await post('/vorschau', { aenderungen: [{ op: 'aendern', system: 'npm', name: e.name, daten }] });
    ctx.S.bogen = { vorschau: v, name: e.name, von: location.hash, titel: `Zugriff ${neu === 'offen' ? 'öffnen' : 'auf nur LAN stellen'}: ${e.name}` };
    ctx.nav('#/bogen');
  } catch (err) { ctx.melde(err); }
}
const adapterAus = (ctx, key) => { const a = (ctx.S.ich?.adapter || []).find((x) => x.system === key); return a && !a.ok; };

/* ---------- Register ---------- */
function marken(ctx, e) {
  const q = e.quellen, warn = ctx.S.einst?.zertifikat_warnung_tage ?? 14;
  const cf = adapterAus(ctx, 'cloudflare') ? 'nr' : q.cloudflare.vorhanden ? 'ok' : 'fehlt';
  const s = q.technitium.server || {};
  const lag = !!q.technitium.uebertragung_laeuft;
  const prim = q.technitium.primaer;
  const d = adapterAus(ctx, 'technitium') ? 'nr' : !q.technitium.vorhanden ? 'fehlt' : Object.values(s).some((v) => v === false) ? (lag && s[prim] ? 'warn' : 'abw') : 'ok';
  const n = adapterAus(ctx, 'npm') ? 'nr' : !q.npm.vorhanden ? 'fehlt' : q.npm.aktiv === false ? 'abw' : 'ok';
  const z = e.zertifikat;
  const tz = z ? (z.tage <= 5 ? 'abw' : z.tage <= warn ? 'warn' : 'ok') : 'fehlt';
  const erwartet = { 'nur-dns': { cf: 0, npm: 0, tls: 0 }, geschuetzt: { dns: 0, npm: 0, tls: 0 } }[e.art] || {};
  const na = (k, z) => (erwartet[k] === 0 && z === 'fehlt' ? 'na' : z);
  return [marke('cf', 'CF', na('cf', cf), null, `Cloudflare: ${{ ok: 'vorhanden', fehlt: 'fehlt', nr: 'nicht erreichbar' }[cf]}`),
    marke('dns', 'DNS', na('dns', d), null, `Technitium: ${{ ok: 'alle Server', fehlt: 'fehlt', abw: 'weicht ab (der Primärserver ist die Wahrheit)', warn: 'Zonenübertragung läuft', nr: 'nicht erreichbar' }[d]}`),
    marke('npm', 'NPM', na('npm', n), null, `NPMplus: ${{ ok: 'vorhanden', fehlt: 'kein Proxy-Host', abw: 'Host ist aus', nr: 'nicht erreichbar' }[n]}`),
    marke('tls', 'TLS', na('tls', tz), z ? `${z.tage} T` : null, z ? `Zertifikat gültig bis ${datum(z.gueltig_bis)}` : 'Kein Zertifikat')];
}

function zeile(ctx, e, q, aktiv) {
  const z = e.ziel;
  const a = h('a', { class: 'zeile', href: `#/n/${enc(e.name)}${qs(q)}`, 'aria-current': aktiv ? 'true' : null },
    h('div', { class: 'z-name' }, h('div', { class: 'n' }, e.name),
      h('div', { class: 'ziel', title: z && z.host ? `${z.schema || 'http'}://${z.host}${z.port ? ':' + z.port : ''}` : null }, z && z.host ? `${z.schema === 'https' ? 'https://' : ''}${z.host}${z.port ? ':' + z.port : ''}` : e.zone ? `Zone ${e.zone}` : '—')),
    h('div', { class: 'z-status' }, e.status === 'ok' ? h('span', { class: 'mk ok', title: 'In Ordnung' }, ico('haken', 'k'), h('span', { class: 'nur-leser' }, 'In Ordnung')) : statusStempel(e.status)),
    h('div', { class: 'siegel' }, ...marken(ctx, e)),
    h('div', { class: 'z-art' }, e.art === e.status ? null : artStempel(e.art)));
  const hulle = h('div', { class: 'zh' }, a, mehrKnopf(() => eintragsPunkte(ctx, e, q), `Aktionen für ${e.name}`, { menuTitel: e.name }));
  anbinden(hulle, () => eintragsPunkte(ctx, e, q), { menuTitel: e.name });
  return hulle;
}

function filtern(l, q) {
  const s = (q.suche || '').toLowerCase().trim();
  return l.filter((e) => (!q.art || e.art === q.art) && (!q.status || e.status === q.status)
    && (!q.fehlt || (e.art !== 'geschuetzt' && !(e.quellen[q.fehlt] && e.quellen[q.fehlt].vorhanden)))
    && (!s || e.name.toLowerCase().includes(s) || ((e.ziel && e.ziel.host) || '').toLowerCase().includes(s)));
}

function wahl(label, wert, optionen, bei) {
  const sel = h('select', { 'aria-label': label, class: wert ? 'an' : '', onchange: (ev) => bei(ev.target.value) },
    optionen.map(([v, t]) => h('option', { value: v, selected: v === (wert || '') ? true : null }, t)));
  return h('label', { class: 'wahl' }, h('span', null, label), sel);
}

export async function register(ctx, el, q, aktiverName) {
  leeren(el);
  const neuKnopf = knopf('Neu', { icon: 'neu', klein: true, titel: 'Neu anlegen' });
  neuKnopf.setAttribute('aria-haspopup', 'menu');
  neuKnopf.addEventListener('click', () => oeffnen(neuKnopf, [
    { text: 'Neuer Dienst (Assistent)', icon: 'wuerfel', href: '#/neu', aus: ctx.schreiben ? null : AUS_TEXT },
    { text: 'Neuer Eintrag', icon: 'plus', href: '#/neu-eintrag', aus: ctx.schreiben ? null : AUS_TEXT },
    { text: 'Neues Zertifikat', icon: 'siegel', href: '#/zertifikat-neu', aus: ctx.schreiben ? null : AUS_TEXT }], { titel: 'Neu' }));
  const kopf = h('div', { class: 'kopfzeile' }, h('h1', null, 'Namensregister'), neuKnopf);
  const zaehl = h('p', { class: 'zaehlzeile', 'aria-live': 'polite' }, ' ');
  const liste = h('div', { class: 'liste' }, skelett(7));
  const suche = h('input', { type: 'search', inputmode: 'search', autocomplete: 'off', autocapitalize: 'off', spellcheck: 'false', placeholder: 'Name oder Ziel suchen', 'aria-label': 'Suchen', value: q.suche || '' });
  const filterBox = h('div', { class: 'filter' });
  anh(el, kopf, zaehl, h('div', { class: 'werkzeug' }, h('div', { class: 'suche' }, ico('lupe'), suche), filterBox), liste);

  let daten;
  try { daten = [...(await ctx.eintraege())].sort((x, y) => x.name.localeCompare(y.name, 'de')); } catch (err) { leeren(liste); anh(liste, fehlerZettel(err, () => register(ctx, el, q, aktiverName))); zaehl.textContent = ''; return; }

  const zeichne = () => {
    const f = filtern(daten, q);
    const abw = daten.filter((e) => e.status === 'abweichend').length;
    const zerts = new Map(); daten.forEach((e) => { if (e.zertifikat) zerts.set(e.zertifikat.id, e.zertifikat); });
    const warn = ctx.S.einst?.zertifikat_warnung_tage ?? 14;
    const bald = [...zerts.values()].filter((z) => z.tage <= warn);
    const minT = bald.length ? Math.min(...bald.map((z) => z.tage)) : null;
    leeren(zaehl);
    anh(zaehl, h('b', null, `${daten.length} Namen`));
    if (abw) anh(zaehl, ' · ', h('b', null, `${abw} abweichend`));
    if (bald.length) anh(zaehl, ' · ', h('b', null, `${bald.length} ${bald.length === 1 ? 'Zertifikat läuft' : 'Zertifikate laufen'} in ${tagenText(minT)} ab`));
    if (!abw && !bald.length) anh(zaehl, h('span', { class: 'w' }, ' · nichts auffällig'));
    if (f.length !== daten.length) anh(zaehl, h('span', { class: 'w' }, ` · ${f.length} gezeigt`));
    leeren(liste);
    anh(liste, h('div', { class: 'listenkopf', 'aria-hidden': 'true' }, ...[['name', 'Name'], ['art', 'Art'], ['cf', 'CF'], ['dns', 'DNS'], ['npm', 'NPM'], ['tls', 'TLS'], ['status', 'Status']].map(([k, t]) => h('span', { class: 'h-' + k }, t))));
    if (!f.length) {
      anh(liste, zettel('mute', 'Keine Treffer', 'Keine Namen gefunden.', knopf('Filter zurücksetzen', { icon: 'kreuz', onclick: () => { Object.keys(q).forEach((k) => delete q[k]); suche.value = ''; baueFilter(); zeichne(); ctx.setQuery(q); } })));
      return;
    }
    f.forEach((e) => anh(liste, zeile(ctx, e, q, e.name === aktiverName)));
  };
  const baueFilter = () => {
    leeren(filterBox);
    const a = (k) => (v) => { if (v) q[k] = v; else delete q[k]; ctx.setQuery(q); baueFilter(); zeichne(); };
    anh(filterBox, 
      wahl('Art', q.art, [['', 'Alle'], ['oeffentlich', 'Öffentlich'], ['intern', 'Intern'], ['beides', 'Beides'], ['nur-dns', 'Nur DNS'], ['weiterleitung', 'Weiterleitung'], ['geschuetzt', 'Geschützt']], a('art')),
      wahl('Status', q.status, [['', 'Alle'], ['ok', 'In Ordnung'], ['abweichend', 'Abweichend'], ['unvollstaendig', 'Unvollständig'], ['veraltet', 'Veraltet'], ['geschuetzt', 'Geschützt']], a('status')),
      wahl('Fehlt in', q.fehlt, [['', 'Nirgends'], ['cloudflare', 'Cloudflare'], ['technitium', 'Technitium'], ['npm', 'NPMplus']], a('fehlt')));
  };
  suche.addEventListener('input', () => { if (suche.value.trim()) q.suche = suche.value; else delete q.suche; ctx.setQuery(q); zeichne(); });
  baueFilter(); zeichne();
}

/* ---------- Detailbogen ---------- */
function dl(paare) {
  return h('dl', { class: 'kv' }, paare.filter(Boolean).flatMap(([k, v]) => [h('dt', null, k), h('dd', null, v)]));
}
function abschnittKopf(icon, titel, aktionen) {
  const k = h('div', { class: 'kopf' }, h('span', { class: 'cond' }, ico(icon, 'k'), titel), ...(aktionen || []));
  const m = (aktionen || []).find((x) => x && x.classList && x.classList.contains('mehr'));
  if (m && m._liefere) anbinden(k, m._liefere, { menuTitel: m._menuTitel });   // Rechtsklick und langes Drücken auf dem Abschnittskopf
  return k;
}

export async function detail(ctx, el, name, q) {
  leeren(el);
  anh(el, skelett(4));
  let e;
  try { e = await get('/eintraege/' + enc(name)); } catch (err) { leeren(el); anh(el, zurueckLink(q), fehlerZettel(err, () => detail(ctx, el, name, q))); return; }
  leeren(el);
  const abschnittMenue = (sys) => [mehrKnopf(() => systemPunkte(ctx, e, sys, q), `Aktionen für ${SYSTEM[sys].t}`, { menuTitel: `${e.name} · ${SYSTEM[sys].t}` })];

  const gesamt = mehrKnopf(() => eintragsPunkte(ctx, e, q), `Aktionen für ${e.name}`, { menuTitel: e.name });
  anh(el, zurueckLink(q), h('h2', { class: 'titelname' }, e.name),
    h('div', { class: 'stempelreihe' }, artStempel(e.art, { schraeg: true }), statusStempel(e.status, { schraeg: true }),
      e.angelegt_von_app ? stempel('Von der App angelegt', 'mute', { icon: 'neu' }) : null, h('span', { style: 'margin-left:auto' }, gesamt)));
  if (!ctx.schreiben) anh(el, lesenHinweis());
  if (e.schutzgrund) anh(el, zettel('ocker', 'Geschützt', `${e.schutzgrund}. Änderungen und Löschen brauchen im Änderungsbogen die Bestätigung durch Eintippen des Namens.`));
  (e.hinweise || []).forEach((t) => anh(el, zettel('ocker', 'Hinweis', t)));

  /* Cloudflare */
  const cf = e.quellen.cloudflare;
  anh(el, h('section', { class: 'abschnitt' }, abschnittKopf('wolke', 'Öffentlich · Cloudflare', abschnittMenue('cloudflare')),
    cf.vorhanden ? dl([['Typ', cf.typ], ['Inhalt', cf.inhalt], ['Proxy', cf.proxied ? 'ja' : 'nein, nur DNS']]) : h('p', { class: 'leer' }, 'Kein öffentlicher Eintrag.')));
  /* Technitium */
  const tn = e.quellen.technitium, srv = tn.server || {};
  const lag = !!tn.uebertragung_laeuft, ser = tn.serien || {}, prim = tn.primaer;
  const srvMarke = (s) => marke('dns', s, srv[s] ? 'ok' : (lag && s !== prim ? 'warn' : 'fehlt'), null,
    `Server ${s} (${s === prim ? 'Primär' : 'Sekundär'}): ${srv[s] ? 'vorhanden' : lag && s !== prim ? 'Zonenübertragung läuft noch' : 'fehlt'}`);
  const serienText = Object.keys(srv).map((s) => `${s} = ${ser[s] ?? '–'}`).join(' · ');
  anh(el, h('section', { class: 'abschnitt' }, abschnittKopf('rack', 'Intern · DNS-Server (Primär schreibt, Sekundär folgt)', abschnittMenue('technitium')),
    tn.vorhanden ? dl([['Adresse', tn.ip || tn.inhalt], ['Server', h('span', { style: 'display:inline-flex;gap:16px' }, ...Object.keys(srv).map(srvMarke))],
      ...(Object.keys(ser).length ? [['Zonenserie', serienText + (lag ? ' · Übertragung läuft' : '')]] : [])]) : h('p', { class: 'leer' }, 'Kein interner Eintrag. Im Heimnetz wird der Name nicht aufgelöst.')));
  /* NPM */
  const nm = e.quellen.npm, z = e.ziel;
  anh(el, h('section', { class: 'abschnitt' }, abschnittKopf('weiche', 'Weiterleitung · NPMplus', abschnittMenue('npm')),
    nm.vorhanden ? dl([['Ziel', z ? `${z.schema || 'http'}://${z.host}:${z.port}` : '—'], ['Zugriff', zugriffText(nm.zugriff)], ['Zertifikat', nm.zertifikat_id != null ? `Nr. ${nm.zertifikat_id}` : 'keines'],
      ['SSL erzwungen', nm.ssl_erzwungen ? 'ja' : 'nein'], ['Aktiv', nm.aktiv === false ? 'nein' : 'ja']]) : h('p', { class: 'leer' }, 'Kein Proxy-Host.')));
  /* Zertifikat */
  anh(el, h('section', { class: 'abschnitt' }, abschnittKopf('siegel', 'Zertifikat', [nm.vorhanden ? knopf('Zuweisen', { klein: true, icon: 'stift', disabled: !ctx.schreiben, titel: ctx.schreiben ? 'Zertifikat zuweisen' : AUS_TEXT, href: ctx.schreiben ? `#/n/${enc(e.name)}/npm?fokus=zertifikat_id` : null }) : null, knopf('Alle Zertifikate', { klein: true, still: true, href: '#/zertifikate', icon: 'pfeil-rechts' })]),
    e.zertifikat ? h('div', null, h('p', { class: 'mono', style: 'margin:8px 0 0;font-size:14px' }, e.zertifikat.name), band(e.zertifikat, ctx.S.einst?.zertifikat_warnung_tage ?? 14),
      h('p', { class: 'mute', style: 'margin:0;font-size:14.5px' }, `Läuft in ${tagenText(e.zertifikat.tage)} ab.`)) : h('p', { class: 'leer' }, 'Kein Zertifikat zugewiesen.')));
  /* SSO */
  anh(el, h('section', { class: 'abschnitt' }, abschnittKopf('schild', 'Anmeldung'),
    e.sso && e.sso.aktiv ? dl([['Keycloak-Client', e.sso.keycloak_client], ['Stand', 'angebunden']]) : h('p', { class: 'leer' }, 'Keine Anmeldung über Keycloak angebunden.')));
  /* Erreichbarkeit */
  const pr = h('div'); const er = e.erreichbar;
  anh(el, h('section', { class: 'abschnitt' }, abschnittKopf('uhr', 'Erreichbarkeit', [knopf('Jetzt prüfen', { icon: 'abgleich', klein: true, onclick: () => pruefen(ctx, e.name, pr) })]),
    er ? dl([['Antwort', er.http != null ? `HTTP ${er.http} in ${er.ms} ms` : 'keine Antwort'], ['TLS', er.tls_tage != null ? `noch ${tageText(er.tls_tage)}` : '—'], ['Geprüft', zeit(er.geprueft)]]) : h('p', { class: 'leer' }, 'Noch nicht geprüft.'), pr));
  if (q.pruefen) pruefen(ctx, e.name, pr);
  /* Verlauf */
  anh(el, h('section', { class: 'abschnitt' }, abschnittKopf('feder', 'Verlauf'),
    (e.verlauf || []).length ? h('ul', { class: 'verlauf' }, e.verlauf.map((v) => h('li', null, h('span', { class: 'z' }, zeit(v.zeit)), h('span', null, `${v.akteur}: ${v.aktion}`)))) : h('p', { class: 'leer' }, 'Noch keine Änderungen.')));
  /* Rohdaten */
  if (e.roh) anh(el, h('details', { class: 'roh' }, h('summary', null, 'Rohdaten der Systeme'), h('pre', null, JSON.stringify(e.roh, null, 2))));
}
const zugriffText = (z) => (z === 'nur-lan' ? 'Nur LAN' : z === 'offen' ? 'Offen' : z && z.startsWith('liste:') ? `Liste „${z.slice(6)}“` : z || '—');
const zurueckLink = (q) => h('a', { class: 'zurueck nur-handy', href: '#/' + qs(q) }, ico('pfeil-links', 'k'), 'Register');

async function pruefen(ctx, name, ziel) {
  leeren(ziel); anh(ziel, h('p', { class: 'mute' }, 'Prüfe …'));
  try {
    const r = await get('/pruefung/' + enc(name));
    leeren(ziel);
    anh(ziel, h('ul', { class: 'pruefschritte' }, (Array.isArray(r) ? r : r.schritte || []).map((s) => h('li', null,
      h('span', { class: 's ' + (s.ok ? '' : ''), style: `color:var(--${s.ok ? 'gruen' : 'rot'})` }, ico(s.ok ? 'haken' : 'kreuz', 'k'), ' ', s.schritt), h('span', { class: 'd' }, s.detail || '')))));
  } catch (err) { leeren(ziel); anh(ziel, fehlerZettel(err)); }
}

async function loeschen(ctx, e, systeme) {
  const liste = Array.isArray(systeme) ? systeme : [systeme];
  try {
    const v = await post('/vorschau', { aenderungen: liste.map((system) => ({ op: 'loeschen', system, name: e.name, daten: {} })) });
    ctx.S.bogen = { vorschau: v, name: e.name, von: location.hash, titel: liste.length > 1 ? `${e.name} überall löschen` : `${SYSTEM[liste[0]].t}: ${e.name} löschen` };
    ctx.nav('#/bogen');
  } catch (err) { ctx.melde(err); }
}

/* ---------- Bearbeiten und Neuer Eintrag ---------- */
// Gemeinsamer Formularbau: liefert die Felder, die Feldverweise und eine Funktion, die die Daten für die Vorschau liest.
function systemFormular(system, s, e, zerts) {
  const f = {};
  const feld = (key, label, el2, hilfe) => h('label', { class: 'feld' }, h('span', { class: 'cond' }, label), el2, hilfe ? h('div', { class: 'hilfe' }, hilfe) : null);
  const text = (key, wert, o = {}) => (f[key] = h('input', { type: o.typ || 'text', value: wert ?? '', inputmode: o.inputmode, autocomplete: 'off', autocapitalize: 'off', spellcheck: 'false', required: o.pflicht ? true : null, min: o.min, max: o.max }));
  const auswahl = (key, wert, opts) => (f[key] = h('select', null, opts.map(([v, t]) => h('option', { value: v, selected: String(v) === String(wert) ? true : null }, t))));
  const haken = (key, wert, t, sub) => { const i = (f[key] = h('input', { type: 'checkbox', checked: wert ? true : null })); return h('label', { class: 'haken' }, i, h('span', { class: 'tx' }, t, sub ? h('small', null, sub) : null)); };
  const felder = [];
  if (system === 'cloudflare') {
    felder.push(feld('typ', 'Typ', auswahl('typ', s.typ || 'CNAME', ['A', 'AAAA', 'CNAME', 'TXT'].map((t) => [t, t]))),
      feld('inhalt', 'Inhalt', text('inhalt', s.inhalt || '', { pflicht: true }), 'Ziel des Eintrags, bei CNAME ein Name, bei A eine Adresse.'),
      feld('ttl', 'TTL', text('ttl', s.ttl ?? 1, { typ: 'number', inputmode: 'numeric', min: 1 }), '1 bedeutet automatisch.'),
      haken('proxied', s.proxied, 'Über den Cloudflare-Proxy', 'Aus lassen, wenn NPMplus selbst antworten soll.'));
  } else if (system === 'technitium') {
    felder.push(feld('typ', 'Typ', auswahl('typ', s.typ || 'A', ['A', 'AAAA', 'CNAME'].map((t) => [t, t]))),
      feld('wert', 'Adresse oder Ziel', text('wert', s.ip || s.inhalt || '', { pflicht: true }), 'Wird auf dem Primärserver geschrieben, die Sekundärserver übernehmen per Zonenübertragung. Zonen werden nie angelegt.'));
  } else {
    const z = e.ziel || {};
    felder.push(feld('schema', 'Schema', auswahl('schema', z.schema || 'http', [['http', 'http'], ['https', 'https']])),
      feld('ziel_host', 'Ziel-Adresse', text('ziel_host', z.host || '', { pflicht: true, inputmode: 'decimal' })),
      feld('ziel_port', 'Ziel-Port', text('ziel_port', z.port || '', { typ: 'number', inputmode: 'numeric', pflicht: true, min: 1, max: 65535 })),
      feld('zugriff', 'Zugriff', auswahl('zugriff', s.zugriff || 'nur-lan', [['nur-lan', 'Nur LAN'], ['offen', 'Offen']])),
      feld('zertifikat_id', 'Zertifikat', auswahl('zertifikat_id', s.zertifikat_id ?? '', [['', 'Keines'], ...zerts.map((c) => [c.id, `Nr. ${c.id} · ${c.domains.join(', ')}`])])),
      haken('ssl_erzwungen', s.ssl_erzwungen ?? true, 'SSL erzwingen', 'Leitet http auf https um.'),
      haken('websocket', true, 'WebSocket erlauben'));
  }
  const daten = () => {
    if (system === 'cloudflare') return { typ: f.typ.value, inhalt: f.inhalt.value.trim(), ttl: Number(f.ttl.value) || 1, proxied: f.proxied.checked };
    if (system === 'technitium') return f.typ.value === 'CNAME' ? { typ: 'CNAME', inhalt: f.wert.value.trim() } : { typ: f.typ.value, ip: f.wert.value.trim() };
    return { schema: f.schema.value, ziel_host: f.ziel_host.value.trim(), ziel_port: Number(f.ziel_port.value), zugriff: f.zugriff.value, zertifikat_id: f.zertifikat_id.value === '' ? null : Number(f.zertifikat_id.value), ssl_erzwungen: f.ssl_erzwungen.checked, websocket: f.websocket.checked };
  };
  return { f, felder, daten };
}

export async function bearbeiten(ctx, el, name, system, q) {
  leeren(el); anh(el, skelett(3));
  let e, zerts = [];
  try { [e, zerts] = await Promise.all([get('/eintraege/' + enc(name)), system === 'npm' ? ctx.zertifikate() : Promise.resolve([])]); }
  catch (err) { leeren(el); anh(el, fehlerZettel(err, () => bearbeiten(ctx, el, name, system, q))); return; }
  leeren(el);
  const s = e.quellen[system], vorhanden = s && s.vorhanden;
  const S = SYSTEM[system];
  const { f, felder, daten } = systemFormular(system, s, e, zerts);
  const absenden = async (ev) => {
    ev.preventDefault();
    try {
      const v = await post('/vorschau', { aenderungen: [{ op: vorhanden ? 'aendern' : 'anlegen', system, name: e.name, daten: daten() }] });
      ctx.S.bogen = { vorschau: v, name: e.name, von: `#/n/${enc(e.name)}${qs({ ...q, fokus: undefined })}`, titel: `${S.t}: ${e.name}` };
      ctx.nav('#/bogen');
    } catch (err) { ctx.melde(err); }
  };
  anh(el, h('a', { class: 'zurueck', href: `#/n/${enc(e.name)}${qs({ ...q, fokus: undefined })}` }, ico('pfeil-links', 'k'), 'Zurück zum Bogen'),
    h('div', { class: 'cond', style: 'display:flex;gap:8px;align-items:center' }, ico(S.icon, 'k'), `${S.t} · ${vorhanden ? 'bearbeiten' : 'anlegen'}`),
    h('h2', { class: 'titelname', style: 'margin:4px 0 18px' }, e.name),
    ctx.schreiben ? null : lesenHinweis(), e.schutzgrund ? zettel('ocker', 'Geschützt', `${e.schutzgrund}. Änderungen brauchen im nächsten Schritt eine Bestätigung durch Eintippen des Namens.`) : null,
    h('form', { onsubmit: absenden, novalidate: false }, ...felder,
      h('div', { class: 'reihe zwischen' }, knopf('Abbrechen', { href: `#/n/${enc(e.name)}${qs({ ...q, fokus: undefined })}` }),
        knopf('Vorschau ansehen', { typ: 'submit', voll: true, icon: 'pfeil-rechts', disabled: !ctx.schreiben, titel: schreibtitel(ctx) }))));
  if (q.fokus && f[q.fokus]) setTimeout(() => f[q.fokus].focus(), 50);
}

/* Neuer Eintrag: Name + ein System + Wert. Für mehrere Systeme auf einmal gibt es den Assistenten „Neuer Dienst“. */
export async function neuerEintrag(ctx, el) {
  leeren(el); anh(el, skelett(3));
  let zerts = [];
  try { zerts = await ctx.zertifikate(); } catch (err) { leeren(el); anh(el, fehlerZettel(err, () => neuerEintrag(ctx, el))); return; }
  leeren(el);
  const stand = (ctx.S.neuEintrag ||= { name: '', system: 'technitium' });
  const name = h('input', { type: 'text', value: stand.name, inputmode: 'url', autocomplete: 'off', autocapitalize: 'off', spellcheck: 'false', placeholder: 'dienst.example.com', 'aria-label': 'Name', oninput: (ev) => { stand.name = ev.target.value; } });
  const formBox = h('div'), fehler = h('div');
  let fm = null;
  const zeichne = () => {
    leeren(formBox);
    fm = systemFormular(stand.system, {}, {}, zerts);
    anh(formBox, h('form', { id: 'neu-form', onsubmit: absenden }, ...fm.felder));
  };
  const absenden = async (ev) => {
    ev.preventDefault(); leeren(fehler);
    const n = stand.name.trim().toLowerCase();
    if (!NAMEN.test(n)) { anh(fehler, zettel('rot', 'Eingabe prüfen', 'Bitte einen gültigen Namen eintragen, zum Beispiel dienst.example.com.')); return; }
    try {
      const v = await post('/vorschau', { aenderungen: [{ op: 'anlegen', system: stand.system, name: n, daten: fm.daten() }] });
      ctx.S.bogen = { vorschau: v, name: n, von: '#/neu-eintrag', titel: `${SYSTEM[stand.system].t}: ${n} anlegen` };
      ctx.nav('#/bogen');
    } catch (err) { anh(fehler, fehlerZettel(err)); }
  };
  const system = h('div', { class: 'optionen', role: 'radiogroup', 'aria-label': 'System' }, [['technitium', 'Intern'], ['cloudflare', 'Öffentlich'], ['npm', 'Proxy-Host']].map(([v, t]) => h('label', null,
    h('input', { type: 'radio', name: 'sys', value: v, checked: stand.system === v ? true : null, onchange: () => { stand.system = v; zeichne(); } }), h('span', null, t))));
  anh(el, h('a', { class: 'zurueck', href: '#/' }, ico('pfeil-links', 'k'), 'Register'), h('h1', null, 'Neuer Eintrag'),
    h('p', { class: 'zaehlzeile' }, 'Ein Eintrag in einem System. Mehrere auf einmal (intern, öffentlich, Proxy) legt der ', h('a', { href: '#/neu' }, 'Assistent „Neuer Dienst“'), ' an.'),
    ctx.schreiben ? null : lesenHinweis(),
    h('label', { class: 'feld' }, h('span', { class: 'cond' }, 'Name'), name), h('div', { class: 'feld' }, h('span', { class: 'cond' }, 'Wohin'), system,
      h('div', { class: 'hilfe' }, 'Intern: Technitium (beide Server). Öffentlich: Cloudflare. Proxy-Host: NPMplus.')),
    formBox, fehler,
    h('div', { class: 'reihe zwischen' }, knopf('Abbrechen', { href: '#/' }),
      knopf('Vorschau ansehen', { voll: true, icon: 'pfeil-rechts', disabled: !ctx.schreiben, titel: schreibtitel(ctx), onclick: () => document.getElementById('neu-form').requestSubmit() })));
  zeichne();
}

/* ---------- Änderungsbogen ---------- */
const fmt = (v) => (v == null ? '—' : Array.isArray(v) ? v.join(', ') : typeof v === 'object' ? JSON.stringify(v) : v === true ? 'ja' : v === false ? 'nein' : String(v));
function diff(vorher, nachher) {
  const keys = [...new Set([...Object.keys(vorher || {}), ...Object.keys(nachher || {})])];
  return h('div', { class: 'diff' }, keys.map((k) => {
    const a = vorher ? vorher[k] : undefined, b = nachher ? nachher[k] : undefined;
    const gleich = vorher && nachher && JSON.stringify(a) === JSON.stringify(b);
    return h('div', { class: 'zl' }, h('span', { class: 'k' }, k),
      gleich ? h('span', { class: 'gleich' }, fmt(a))
        : h('span', null, vorher ? h('div', { class: 'alt' }, h('span', { class: 'p' }, '−'), fmt(a)) : null, nachher ? h('div', { class: 'neu' }, h('span', { class: 'p' }, '+'), fmt(b)) : null));
  }));
}
const RISIKO = { niedrig: 'gruen', mittel: 'ocker', hoch: 'rot' };
const OP = { anlegen: 'Anlegen', aendern: 'Ändern', loeschen: 'Löschen' };

export function bogen(ctx, el) {
  leeren(el);
  const b = ctx.S.bogen;
  if (!b) { anh(el, zettel('mute', 'Kein Änderungsbogen', 'Es liegt keine Vorschau vor.', knopf('Zum Register', { href: '#/', icon: 'register' }))); return; }
  const v = b.vorschau;
  const noetig = !!(v.geschuetzt || (v.schritte || []).some((s) => s.bestaetigung_noetig));
  const soll = v.bestaetigung_text || b.name || ((v.schritte || [])[0] || {}).name || '';
  const eingabe = h('input', { type: 'text', autocomplete: 'off', autocapitalize: 'off', spellcheck: 'false', 'aria-label': 'Namen zur Bestätigung eintippen', placeholder: soll });
  const ok = () => !noetig || eingabe.value.trim() === soll;
  const anwenden = knopf('Anwenden', { voll: true, icon: 'haken', disabled: true });
  const ergebnis = h('div');
  const sync = () => { const sperre = !ctx.schreiben || !ok(); anwenden.disabled = sperre; anwenden.setAttribute('aria-disabled', String(sperre)); };
  anwenden.addEventListener('click', async () => {
    anwenden.disabled = true; leeren(ergebnis);
    try {
      const r = await post('/anwenden', { vorschau_id: v.vorschau_id, bestaetigung: noetig ? eingabe.value.trim() : undefined });
      ctx.verwerfen();
      const ton = { ok: 'gruen', teilweise: 'ocker', zurueckgerollt: 'ocker', fehler: 'rot' }[r.ergebnis] || 'mute';
      const text = { ok: 'Alles ist geschrieben und geprüft.', teilweise: 'Nur ein Teil wurde geschrieben. Bitte prüfen.', zurueckgerollt: 'Etwas ging schief. Es wurde automatisch zurückgerollt.', fehler: 'Es wurde nichts geändert.' }[r.ergebnis] || r.ergebnis;
      anh(ergebnis, zettel(ton, ({ ok: 'Fertig', teilweise: 'Teilweise', zurueckgerollt: 'Zurückgerollt', fehler: 'Fehler' })[r.ergebnis] || r.ergebnis, text),
        h('ul', { class: 'pruefschritte' }, (r.schritte || []).map((s) => h('li', null, h('span', { class: 's', style: `color:var(--${s.ok ? 'gruen' : 'rot'})` }, ico(s.ok ? 'haken' : 'kreuz', 'k'), ` Schritt ${s.nr}`), h('span', { class: 'd' }, s.pruefung || '')))),
        r.schnappschuss ? h('p', { class: 'mute mono', style: 'font-size:13px' }, `Schnappschuss ${r.schnappschuss}`) : null,
        h('div', { class: 'reihe' }, knopf('Zum Register', { href: '#/', icon: 'register', voll: true }), knopf('Protokoll', { href: '#/protokoll', icon: 'feder' })));
      ctx.S.bogen = null; anwenden.hidden = true; unterschrift.hidden = true; abbr.hidden = true;
    } catch (err) { anh(ergebnis, fehlerZettel(err)); sync(); }
  });
  eingabe.addEventListener('input', sync);
  const abbr = knopf('Abbrechen', { onclick: () => { ctx.S.bogen = null; ctx.nav(b.von && b.von !== '#/bogen' ? b.von : '#/'); } });
  const unterschrift = h('div', { class: 'unterschrift' }, noetig ? h('label', { class: 'feld' }, h('span', { class: 'cond' }, (v.geschuetzt ? 'Geschützt: tippe zur Bestätigung ' : 'Tippe zur Bestätigung '), h('b', { class: 'mono', style: 'text-transform:none;letter-spacing:0;color:var(--ink)' }, soll)), eingabe) : null,
    h('div', { class: 'reihe zwischen' }, abbr, anwenden));
  anh(el, h('div', { class: 'aenderung' },
    h('div', { class: 'reihe zwischen' }, h('span', { class: 'cond' }, 'Änderungsbogen'), h('span', { class: 'nr' }, v.vorschau_id)),
    h('h2', { style: 'margin:6px 0 4px;font-size:22px' }, b.titel || 'Änderung'),
    h('p', { class: 'mute', style: 'margin:0 0 6px;font-size:15px' }, ctx.schreiben ? 'Erst nach Bestätigung wird geschrieben. Vorher wird ein Schnappschuss gespeichert.' : 'Schreiben ist aus. Die Vorschau ist nur zur Ansicht.'),
    (v.schritte || []).map((s) => h('div', { class: 'schritt' },
      h('div', { class: 'kopf' }, h('span', { class: 'nrz' }, s.nr), h('span', { class: 'cond', style: 'color:var(--ink)' }, `${(SYSTEM[s.system] || { t: s.system }).t} · ${OP[s.op] || s.op}`),
        stempel(`Risiko ${s.risiko || 'niedrig'}`, RISIKO[s.risiko] || 'gruen')),
      diff(s.vorher, s.nachher), s.warnung ? zettel('ocker', 'Achtung', s.warnung) : null)),
    (v.uebersprungen || []).length ? zettel('blau', 'Übersprungen', `Das gibt es schon: ${v.uebersprungen.join('; ')}`) : null,
    (v.manuell || []).length ? zettel('ocker', 'Von Hand', `Nicht automatisch: ${v.manuell.join(', ')}`) : null,
    ctx.schreiben ? null : lesenHinweis(), unterschrift, ergebnis));
  sync();
}

/* ---------- Neuer Dienst ---------- */
const SCHRITTE = ['Name & Ziel', 'Art & Zugriff', 'Zertifikat', 'Zusätze', 'Vorschau'];
export async function neuerDienst(ctx, el, nr) {
  leeren(el);
  const n = Math.min(5, Math.max(1, Number(nr) || 1));
  const d = (ctx.S.neu ||= { name: '', ziel_host: '', ziel_port: '', schema: 'http', art: 'intern', zugriff: 'nur-lan', zertifikat_id: null, zabbix_check: true, keycloak_client: false });
  let zerts = [];
  try { zerts = await ctx.zertifikate(); } catch (err) { anh(el, fehlerZettel(err, () => neuerDienst(ctx, el, nr))); return; }
  if (d.zertifikat_id == null) { const w = zerts.find((c) => (c.domains || []).some((x) => x.startsWith('*.'))); if (w) d.zertifikat_id = w.id; }
  const weiter = (ziel) => ctx.nav('#/neu/' + ziel);
  const fehler = h('div');
  const eingabe = (key, o = {}) => h('input', { type: o.typ || 'text', value: d[key] ?? '', inputmode: o.inputmode, autocomplete: 'off', autocapitalize: 'off', spellcheck: 'false', placeholder: o.platz, oninput: (ev) => { d[key] = ev.target.value; } });
  const optionen = (key, opts, bei) => h('div', { class: 'optionen', role: 'radiogroup' }, opts.map(([v, t]) => h('label', null,
    h('input', { type: 'radio', name: key, value: v, checked: d[key] === v ? true : null, onchange: () => { d[key] = v; if (bei) bei(); } }), h('span', null, t))));
  let inhalt;
  if (n === 1) {
    inhalt = [h('label', { class: 'feld' }, h('span', { class: 'cond' }, 'Name'), eingabe('name', { platz: 'dienst.example.com', inputmode: 'url' }), h('div', { class: 'hilfe' }, 'Der vollständige Name, unter dem der Dienst erreichbar sein soll.')),
      h('label', { class: 'feld' }, h('span', { class: 'cond' }, 'Ziel-Adresse'), eingabe('ziel_host', { platz: '198.51.100.x', inputmode: 'decimal' })),
      h('label', { class: 'feld' }, h('span', { class: 'cond' }, 'Ziel-Port'), eingabe('ziel_port', { typ: 'number', inputmode: 'numeric', platz: '8080' })),
      h('div', { class: 'feld' }, h('span', { class: 'cond' }, 'Schema'), optionen('schema', [['http', 'http'], ['https', 'https']]))];
  } else if (n === 2) {
    const zug = h('div'); const zeichneZug = () => { leeren(zug); anh(zug, optionen('zugriff', [['nur-lan', 'Nur LAN'], ['offen', 'Offen']])); if (d.art === 'intern') { d.zugriff = 'nur-lan'; zug.querySelectorAll('input').forEach((i) => { i.disabled = true; i.checked = i.value === 'nur-lan'; }); } };
    zeichneZug();
    inhalt = [h('div', { class: 'feld' }, h('span', { class: 'cond' }, 'Art'), optionen('art', [['intern', 'Intern'], ['oeffentlich', 'Öffentlich'], ['beides', 'Beides']], () => { d.zugriff = d.art === 'intern' ? 'nur-lan' : 'offen'; zeichneZug(); }),
      h('div', { class: 'hilfe' }, 'Intern: Technitium (beide Server) und Proxy, nur im Heimnetz. Öffentlich: Cloudflare und Proxy, aus dem Internet erreichbar. Beides: alle drei Systeme.')),
      h('div', { class: 'feld' }, h('span', { class: 'cond' }, 'Zugriff über den Proxy'), zug, h('div', { class: 'hilfe' }, 'Intern erzwingt „Nur LAN“. Was es in einem System schon gibt, wird übersprungen.'))];
  } else if (n === 3) {
    const sel = h('select', { onchange: (ev) => { d.zertifikat_id = ev.target.value === '' ? null : Number(ev.target.value); } },
      [h('option', { value: '' }, 'Keines (nur http)'), ...zerts.map((c) => h('option', { value: c.id, selected: c.id === d.zertifikat_id ? true : null }, `Nr. ${c.id} · ${c.domains.join(', ')} · noch ${tageText(c.tage)}`))]);
    inhalt = [h('label', { class: 'feld' }, h('span', { class: 'cond' }, 'Zertifikat'), sel, h('div', { class: 'hilfe' }, 'Ein Wildcard-Zertifikat deckt alle Namen unter seiner Domain ab.'))];
  } else if (n === 4) {
    const hk = (key, t, sub) => h('label', { class: 'haken' }, h('input', { type: 'checkbox', checked: d[key] ? true : null, onchange: (ev) => { d[key] = ev.target.checked; } }), h('span', { class: 'tx' }, t, h('small', null, sub)));
    inhalt = [hk('zabbix_check', 'Zabbix-Prüfung anlegen', 'Meldet, wenn der Dienst nicht antwortet.'), hk('keycloak_client', 'Keycloak-Client anlegen', 'Für die Anmeldung mit deinem Konto (Einrichtung im Dienst bleibt von Hand).')];
  } else {
    const z = (k) => ({ intern: 'Technitium (beide Server)', oeffentlich: 'Cloudflare', beides: 'Technitium (beide Server) + Cloudflare' })[k];
    inhalt = [dl([['Name', d.name], ['Ziel', `${d.schema}://${d.ziel_host}:${d.ziel_port}`], ['Art', ({ intern: 'Intern', oeffentlich: 'Öffentlich', beides: 'Beides' })[d.art]], ['Zugriff', d.zugriff === 'nur-lan' ? 'Nur LAN' : 'Offen'],
      ['Zertifikat', d.zertifikat_id != null ? `Nr. ${d.zertifikat_id}` : 'keines'], ['Zusätze', [d.zabbix_check ? 'Zabbix' : null, d.keycloak_client ? 'Keycloak' : null].filter(Boolean).join(', ') || 'keine']]),
      h('p', { class: 'mute' }, `Es entstehen: ${z(d.art)} · NPMplus-Host${d.zabbix_check ? ' · Zabbix-Prüfung' : ''}${d.keycloak_client ? ' · Keycloak-Client' : ''}. Zuerst kommt die Vorschau, geschrieben wird erst danach.`)];
  }
  const pruefe = () => {
    if (n === 1) {
      if (!NAMEN.test(d.name.trim())) return 'Bitte einen gültigen Namen eintragen, zum Beispiel dienst.example.com.';
      if (!/^[0-9a-z.\-]+$/i.test((d.ziel_host || '').trim())) return 'Bitte die Adresse des Ziels eintragen.';
      const p = Number(d.ziel_port); if (!Number.isInteger(p) || p < 1 || p > 65535) return 'Der Port muss zwischen 1 und 65535 liegen.';
    }
    return null;
  };
  const vor = async () => {
    leeren(fehler); const m = pruefe(); if (m) { anh(fehler, zettel('rot', 'Eingabe prüfen', m)); return; }
    if (n < 5) { weiter(n + 1); return; }
    try {
      const v = await post('/neuer-dienst/vorschau', { name: d.name.trim(), ziel_host: d.ziel_host.trim(), ziel_port: Number(d.ziel_port), schema: d.schema, art: d.art, zugriff: d.zugriff, zertifikat_id: d.zertifikat_id, zabbix_check: d.zabbix_check, keycloak_client: d.keycloak_client });
      ctx.S.bogen = { vorschau: v, name: d.name.trim(), von: '#/neu/5', titel: `Neuer Dienst ${d.name.trim()}` }; ctx.nav('#/bogen');
    } catch (err) { anh(fehler, fehlerZettel(err)); }
  };
  anh(el, h('h1', null, 'Neuer Dienst'), ctx.schreiben ? null : lesenHinweis(),
    h('ol', { class: 'schritte', style: 'padding:0' }, SCHRITTE.map((t, i) => h('li', { class: i + 1 < n ? 'fertig' : i + 1 === n ? 'jetzt' : '', 'aria-current': i + 1 === n ? 'step' : null }, h('b', null, i + 1), h('span', null, t)))),
    h('div', { class: 'cond schrittzeile' }, `Schritt ${n} von 5`),
    h('h2', { style: 'margin-bottom:16px' }, SCHRITTE[n - 1]), ...inhalt, fehler,
    h('div', { class: 'reihe zwischen', style: 'margin-top:8px' }, n > 1 ? knopf('Zurück', { icon: 'pfeil-links', onclick: () => weiter(n - 1) }) : knopf('Abbrechen', { href: '#/' }),
      knopf(n < 5 ? 'Weiter' : 'Vorschau erstellen', { voll: true, icon: 'pfeil-rechts', onclick: vor, disabled: n === 5 && !ctx.schreiben, titel: n === 5 ? schreibtitel(ctx) : null })));
}

/* ---------- Zertifikate ---------- */
async function zertifikatVorschau(ctx, body, titel) {
  try {
    const v = await post('/zertifikate/vorschau', body);
    ctx.S.bogen = { vorschau: v, name: null, von: '#/zertifikate', titel };
    ctx.nav('#/bogen');
  } catch (err) { ctx.melde(err); }
}
function zertPunkte(ctx, c) {
  const aus = ctx.schreiben ? null : AUS_TEXT, benutzt = (c.verwendet_von || []).length, name = c.domains[0];
  return [{ kopf: c.domains.join(', ') },
    { text: 'Erneuern', icon: 'abgleich', aus, onclick: () => zertifikatVorschau(ctx, { aktion: 'erneuern', id: c.id }, `Zertifikat ${name} erneuern`) },
    { text: 'Namen kopieren', icon: 'kopie', onclick: () => kopieren(c.domains.join(', '), ctx) },
    { trenner: true },
    { text: 'Löschen', icon: 'papierkorb', gefahr: true, aus: aus || (benutzt ? `Wird noch von ${benutzt} ${benutzt === 1 ? 'Namen' : 'Namen'} verwendet, erst dort ein anderes zuweisen` : null),
      onclick: () => zertifikatVorschau(ctx, { aktion: 'loeschen', id: c.id }, `Zertifikat ${name} löschen`) }];
}

export async function zertifikate(ctx, el) {
  leeren(el);
  anh(el, h('h1', null, 'Zertifikate'), h('p', { class: 'zaehlzeile' }, ' '), skelett(3));
  let l;
  try { l = await ctx.zertifikate(true); } catch (err) { leeren(el); anh(el, h('h1', null, 'Zertifikate'), fehlerZettel(err, () => zertifikate(ctx, el))); return; }
  const warn = ctx.S.einst?.zertifikat_warnung_tage ?? 14;
  leeren(el);
  const bald = l.filter((c) => c.tage <= warn);
  const ergebnis = h('div');
  anh(el, h('div', { class: 'kopfzeile' }, h('h1', null, 'Zertifikate'),
      knopf('Neues Zertifikat', { icon: 'neu', klein: true, disabled: !ctx.schreiben, titel: ctx.schreiben ? 'Zertifikat bei Let’s Encrypt beantragen' : AUS_TEXT, href: ctx.schreiben ? '#/zertifikat-neu' : null })),
    h('p', { class: 'zaehlzeile' }, h('b', null, `${l.length} Zertifikate`), bald.length ? [' · ', h('b', null, `${bald.length} laufen in ${tagenText(Math.min(...bald.map((c) => c.tage)))} ab`)] : h('span', { class: 'w' }, ' · alle ausreichend gültig')),
    ergebnis, ctx.schreiben ? null : lesenHinweis(),
    l.map((c) => {
      const st = stufe(c.tage, warn);
      const karte = h('div', { class: 'zert' },
        h('div', { class: 'zk' }, h('div', null, h('div', { class: 'zn' }, c.domains.join(', ')), h('div', { class: 'mute', style: 'font-size:14px;margin-top:2px' }, `${c.anbieter} · Nr. ${c.id} · ${c.erneuerung || 'manuell'}`)),
          h('div', { style: 'display:flex;align-items:flex-start;gap:4px' }, h('div', { class: 'tage ' + st }, c.tage, h('small', null, c.tage === 1 ? 'Tag' : 'Tage')),
            mehrKnopf(() => zertPunkte(ctx, c), `Aktionen für ${c.domains[0]}`, { menuTitel: c.domains[0] }))),
        band(c, warn),
        h('details', null, h('summary', null, ico('pfeil-rechts', 'k'), `Verwendet von ${(c.verwendet_von || []).length}`),
          h('div', { class: 'verwendet' }, (c.verwendet_von || []).map((n) => h('a', { href: '#/n/' + enc(n) }, n)))),
        h('div', { class: 'aktionen' }, h('span', { class: 'mute', style: 'font-size:13.5px' }, c.letzter_versuch ? `Letzter Versuch ${zeit(c.letzter_versuch)}` : ''),
          knopf('Erneuern', { icon: 'abgleich', klein: true, disabled: !ctx.schreiben, titel: schreibtitel(ctx), onclick: () => zertifikatVorschau(ctx, { aktion: 'erneuern', id: c.id }, `Zertifikat ${c.domains[0]} erneuern`) })));
      anbinden(karte, () => zertPunkte(ctx, c), { menuTitel: c.domains[0] });
      return karte;
    }),
    l.length ? null : zettel('mute', 'Keine Zertifikate', 'Es sind keine Zertifikate bekannt.', knopf('Zertifikat beantragen', { icon: 'neu', href: ctx.schreiben ? '#/zertifikat-neu' : null, disabled: !ctx.schreiben })));
}

export function zertifikatNeu(ctx, el) {
  leeren(el);
  const st = (ctx.S.zertNeu ||= { namen: '', challenge: 'dns' });
  const namen = h('textarea', { rows: 3, autocomplete: 'off', autocapitalize: 'off', spellcheck: 'false', placeholder: 'dienst.example.com\n*.example.com', 'aria-label': 'Namen', oninput: (ev) => { st.namen = ev.target.value; } });
  namen.value = st.namen;
  const fehler = h('div');
  const wahlbox = h('div', { class: 'optionen', role: 'radiogroup', 'aria-label': 'Herausforderung' }, [['dns', 'DNS (Cloudflare)'], ['http', 'HTTP']].map(([v, t]) => h('label', null,
    h('input', { type: 'radio', name: 'chal', value: v, checked: st.challenge === v ? true : null, onchange: () => { st.challenge = v; } }), h('span', null, t))));
  const absenden = async () => {
    leeren(fehler);
    const l = [...new Set(st.namen.split(/[\s,;]+/).map((x) => x.trim().toLowerCase()).filter(Boolean))];
    if (!l.length) { anh(fehler, zettel('rot', 'Eingabe prüfen', 'Bitte mindestens einen Namen eintragen.')); return; }
    const schlecht = l.find((x) => !NAMEN.test(x.replace(/^\*\./, '')));
    if (schlecht) { anh(fehler, zettel('rot', 'Eingabe prüfen', `„${schlecht}“ ist kein gültiger Name.`)); return; }
    if (st.challenge === 'http' && l.some((x) => x.startsWith('*.'))) { anh(fehler, zettel('rot', 'Eingabe prüfen', 'Wildcard-Namen gehen nur mit der DNS-Herausforderung.')); return; }
    await zertifikatVorschau(ctx, { aktion: 'anlegen', domains: l, challenge: st.challenge }, `Zertifikat ${l[0]}${l.length > 1 ? ` und ${l.length - 1} weitere` : ''} beantragen`);
  };
  anh(el, h('a', { class: 'zurueck', href: '#/zertifikate' }, ico('pfeil-links', 'k'), 'Zertifikate'), h('h1', null, 'Neues Zertifikat'),
    h('p', { class: 'zaehlzeile' }, 'Let’s Encrypt stellt ein echtes Zertifikat aus, etwa 90 Tage gültig. NPMplus erneuert es danach selbst.'),
    ctx.schreiben ? null : lesenHinweis(),
    h('label', { class: 'feld' }, h('span', { class: 'cond' }, 'Namen'), namen, h('div', { class: 'hilfe' }, 'Ein Name pro Zeile oder mit Komma getrennt. Mit *. vorne gilt es für alle Namen darunter (Wildcard).')),
    h('div', { class: 'feld' }, h('span', { class: 'cond' }, 'Herausforderung'), wahlbox,
      h('div', { class: 'hilfe' }, 'DNS: Der DNS-Master legt dafür kurz einen Eintrag in Cloudflare an. Geht auch für Wildcards und für Namen, die nur intern bekannt sind. HTTP: Der Name muss öffentlich erreichbar sein.')),
    zettel('ocker', 'Hinweis', 'Let’s Encrypt begrenzt, wie oft für dieselben Namen ausgestellt wird. Bitte nicht mehrfach hintereinander beantragen.'),
    fehler,
    h('div', { class: 'reihe zwischen' }, knopf('Abbrechen', { href: '#/zertifikate' }), knopf('Vorschau ansehen', { voll: true, icon: 'pfeil-rechts', disabled: !ctx.schreiben, titel: schreibtitel(ctx), onclick: absenden })));
}

/* ---------- Zugänge ---------- */
export async function zugaenge(ctx, el) {
  leeren(el); anh(el, h('h1', null, 'Zugänge'), skelett(3));
  let l;
  try { l = await get('/zugaenge'); } catch (err) { leeren(el); anh(el, h('h1', null, 'Zugänge'), fehlerZettel(err, () => zugaenge(ctx, el))); return; }
  leeren(el);
  anh(el, h('h1', null, 'Zugänge'), h('p', { class: 'zaehlzeile' }, 'Welcher Zugang darf was? Hier stehen ', h('b', null, 'nie Werte'), ', nur der Verweis auf den Tresor.'),
    l.map((z) => h('div', { class: 'zugang' }, h('div', { class: 'ic' }, ico((SYSTEM[z.system] || { icon: 'schluessel' }).icon, 'g')),
      h('div', { class: 'zn' }, z.name),
      h('div', { class: 'meta' }, ...(z.rechte || []).map((r) => stempel(r, '')), stempel(z.geltungsbereich || '', 'mute'), z.ok ? stempel('Funktioniert', 'gruen', { icon: 'haken' }) : stempel('Fehler', 'rot', { icon: 'kreuz' })),
      h('div', { class: 'tresor' }, z.tresor || ''),
      h('div', { class: 'mute', style: 'font-size:14px' }, `Ablauf: ${z.ablauf ? datum(z.ablauf) : 'keiner'} · zuletzt geprüft ${zeit(z.zuletzt_geprueft)}`),
      z.hinweis ? h('div', { class: 'hinweis' }, ico('warnung', 'k'), z.hinweis) : null)),
    l.length ? null : zettel('mute', 'Keine Zugänge', 'Es sind keine Zugänge hinterlegt.'));
}

/* ---------- Protokoll ---------- */
export async function protokoll(ctx, el) {
  leeren(el); anh(el, h('h1', null, 'Protokoll'), skelett(4));
  let p, s;
  try { [p, s] = await Promise.all([get('/protokoll?limit=50'), get('/schnappschuesse')]); } catch (err) { leeren(el); anh(el, h('h1', null, 'Protokoll'), fehlerZettel(err, () => protokoll(ctx, el))); return; }
  leeren(el);
  const meldung = h('div');
  anh(el, h('h1', null, 'Protokoll'), h('p', { class: 'zaehlzeile' }, 'Jede Änderung mit Zeit, Akteur und Ergebnis.'), meldung,
    p.length ? h('ul', { class: 'zeitleiste' }, p.map((x) => h('li', null, h('span', { class: 'z' }, zeit(x.zeit)),
      h('span', { class: 'a' }, `${x.akteur}: ${x.aktion} `, h('b', null, x.name || ''), ' ', h('span', { class: 'mute' }, (SYSTEM[x.system] || { t: x.system || '' }).t)),
      stempel(x.ergebnis === 'ok' ? 'OK' : 'Fehler', x.ergebnis === 'ok' ? 'gruen' : 'rot')))) : zettel('mute', 'Noch leer', 'Es wurde noch nichts geändert.'),
    h('div', { class: 'zwischenueberschrift' }, h('h2', null, 'Schnappschüsse'),
      knopf('Export', { icon: 'export', klein: true, disabled: !ctx.schreiben, titel: schreibtitel(ctx), onclick: async () => { leeren(meldung); try { const r = await post('/export'); anh(meldung, zettel('gruen', 'Export gespeichert', `Schnappschuss ${r.id || r.schnappschuss || ''} enthält alle Systeme.`)); } catch (err) { anh(meldung, fehlerZettel(err)); } } })),
    s.length ? s.map((x) => h('div', { class: 'snap' }, h('div', null, h('div', { class: 'sn' }, x.id), h('div', { class: 'sg' }, `${zeit(x.zeit)} · ${(SYSTEM[x.system] || { t: x.system }).t} · ${x.grund || ''}`)),
      knopf('Zurückspielen', { icon: 'rueckspul', klein: true, disabled: !ctx.schreiben, titel: schreibtitel(ctx),
        onclick: async () => { try { const v = await post('/zurueck/' + enc(x.id)); ctx.S.bogen = { vorschau: v, name: null, von: '#/protokoll', titel: `Schnappschuss ${x.id} zurückspielen` }; ctx.nav('#/bogen'); } catch (err) { leeren(meldung); anh(meldung, fehlerZettel(err)); } } })))
      : zettel('mute', 'Keine Schnappschüsse', 'Vor dem ersten Anwenden wird automatisch einer gespeichert.'));
}

/* ---------- Einstellungen ---------- */
export async function einstellungen(ctx, el) {
  leeren(el); anh(el, h('h1', null, 'Einstellungen'), skelett(3));
  let e;
  try { e = await ctx.einstellungen(true); } catch (err) { leeren(el); anh(el, h('h1', null, 'Einstellungen'), fehlerZettel(err, () => einstellungen(ctx, el))); return; }
  leeren(el);
  const meldung = h('div');
  const speichern = async (teil) => { Object.assign(e, teil); try { await put('/einstellungen', e); ctx.S.einst = e; leeren(meldung); anh(meldung, zettel('gruen', 'Gespeichert', null)); } catch (err) { leeren(meldung); anh(meldung, fehlerZettel(err)); } };
  const intervall = h('input', { type: 'number', inputmode: 'numeric', min: 1, max: 1440, value: e.pruefintervall_min });
  const warn = h('input', { type: 'number', inputmode: 'numeric', min: 1, max: 60, value: e.zertifikat_warnung_tage });
  const sw = h('input', { type: 'checkbox', checked: e.schreiben ? true : null, 'aria-describedby': 'sw-h' });
  sw.addEventListener('change', async () => {
    const an = sw.checked; leeren(meldung);
    try { await put('/einstellungen', { schreiben: an }); e.schreiben = an; await ctx.ichNeu(); anh(meldung, zettel(an ? 'rot' : 'gruen', an ? 'Schreiben an' : 'Schreiben aus', an ? 'Änderungen werden nach Bestätigung geschrieben.' : 'Der Dienst schreibt nichts mehr, bis du es wieder einschaltest.')); }
    catch (err) { sw.checked = !an; anh(meldung, fehlerZettel(err)); }
  });
  anh(el, h('h1', null, 'Einstellungen'),
    h('div', { class: 'zeilenfeld' }, h('span', { class: 'cond' }, 'Schreiben'),
      h('label', { class: 'schalter' }, h('span', { class: 'tx' }, 'Änderungen erlauben', h('small', { id: 'sw-h' }, 'Aus = nur lesen. Der Schalter bleibt auch nach einem Neustart so stehen.')), sw, h('span', { class: 'gleis', 'aria-hidden': 'true' }))),
    h('div', { class: 'zeilenfeld' }, h('span', { class: 'cond' }, 'Darstellung'),
      h('div', { class: 'optionen', role: 'radiogroup' }, [['system', 'System', 'regler'], ['hell', 'Hell', 'sonne'], ['dunkel', 'Dunkel', 'mond']].map(([v, t, i]) => h('label', null,
        h('input', { type: 'radio', name: 'dar', value: v, checked: e.darstellung === v ? true : null, onchange: () => { ctx.thema(v); speichern({ darstellung: v }); } }), h('span', null, ico(i, 'k'), ' ', t)))),
      h('p', { class: 'h' }, 'Papier hell oder dunkel. „System“ folgt dem Gerät.')),
    h('div', { class: 'zeilenfeld' }, h('label', null, h('span', { class: 'cond' }, 'Prüfintervall in Minuten'), h('div', { class: 'feld', style: 'margin:0' }, intervall)),
      h('p', { class: 'h' }, 'Wie oft die Erreichbarkeit der Namen geprüft wird.')),
    h('div', { class: 'zeilenfeld' }, h('label', null, h('span', { class: 'cond' }, 'Warnung vor Zertifikatsablauf in Tagen'), h('div', { class: 'feld', style: 'margin:0' }, warn)),
      h('div', { class: 'reihe' }, knopf('Speichern', { voll: true, icon: 'haken', onclick: () => speichern({ pruefintervall_min: Number(intervall.value) || 10, zertifikat_warnung_tage: Number(warn.value) || 14 }) }))),
    meldung,
    h('div', { class: 'zeilenfeld' }, h('span', { class: 'cond' }, 'Angemeldet'), h('div', { class: 'mono' }, ctx.S.ich?.name || '—'),
      h('div', { class: 'reihe' }, knopf('Abmelden', { href: '/abmelden', icon: 'abmelden' }))),
    h('p', { class: 'fuss' }, `Namensregister ${ctx.S.ich?.version || ''} · Modus ${ctx.S.ich?.modus || '—'}`));
}

/* ---------- Anmelden ---------- */
export function anmelden(ctx, el) {
  leeren(el);
  anh(el, h('h1', null, 'Namensregister'), zettel('ocker', 'Nicht angemeldet', 'Du bist nicht angemeldet. Die Anmeldung läuft über deinen Anmeldedienst (OpenID Connect).', knopf('Anmelden', { href: '/anmelden', voll: true, icon: 'schild' })));
}
