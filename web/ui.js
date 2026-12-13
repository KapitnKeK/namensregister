// Bausteine: Elemente bauen (ohne innerHTML, Daten landen nur als Text), Stempel, Knöpfe, Zettel, Siegel, Ablaufband.
const NS = 'http://www.w3.org/2000/svg';

export function h(tag, attrs, ...kids) {
  const e = document.createElement(tag);
  if (attrs) {
    for (const [k, v] of Object.entries(attrs)) {
      if (v == null || v === false) continue;
      if (k === 'class') e.className = v;
      else if (k === 'style') e.style.cssText = v;   // über CSSOM, bleibt auch mit strenger CSP erlaubt
      else if (k.startsWith('on') && typeof v === 'function') e.addEventListener(k.slice(2), v);
      else if (v === true) e.setAttribute(k, '');
      else e.setAttribute(k, v);
    }
  }
  anhaengen(e, kids);
  return e;
}
export function anhaengen(e, kids) {
  for (const k of kids.flat(Infinity)) {
    if (k == null || k === false) continue;
    e.append(k instanceof Node ? k : document.createTextNode(String(k)));
  }
  return e;
}
export function leeren(e) { while (e.firstChild) e.removeChild(e.firstChild); return e; }

export function ico(name, cls = '') {
  const s = document.createElementNS(NS, 'svg');
  s.setAttribute('class', ('i ' + cls).trim());
  s.setAttribute('aria-hidden', 'true');
  const u = document.createElementNS(NS, 'use');
  u.setAttribute('href', 'icons.svg#' + name);
  s.append(u);
  return s;
}

/* Formate */
const fz = new Intl.DateTimeFormat('de-DE', { day: '2-digit', month: '2-digit', year: 'numeric', hour: '2-digit', minute: '2-digit' });
const fd = new Intl.DateTimeFormat('de-DE', { day: '2-digit', month: '2-digit', year: 'numeric' });
export const zeit = (iso) => (iso ? fz.format(new Date(iso)) : '—');
export const datum = (iso) => (iso ? fd.format(new Date(iso)) : '—');
export const tageText = (n) => (n === 1 ? '1 Tag' : `${n} Tage`);
export const tagenText = (n) => (n === 1 ? '1 Tag' : `${n} Tagen`);

/* Beschriftungen */
export const ART = {
  oeffentlich: { t: 'Öffentlich', ton: '', doppelt: true },
  intern: { t: 'Intern', ton: 'blau' },
  beides: { t: 'Beides', ton: '', doppelt: true },
  'nur-dns': { t: 'Nur DNS', ton: 'mute' },
  weiterleitung: { t: 'Weiterleitung', ton: 'mute' },
  geschuetzt: { t: 'Geschützt', ton: 'ocker' },
  unbekannt: { t: 'Unbekannt', ton: 'mute' },
};
export const STATUS = {
  ok: { t: 'In Ordnung', ton: 'gruen' },
  abweichend: { t: 'Abweichend', ton: 'rot' },
  veraltet: { t: 'Veraltet', ton: 'ocker' },
  unvollstaendig: { t: 'Unvollständig', ton: 'ocker' },
  geschuetzt: { t: 'Geschützt', ton: 'ocker' },
};
export const SYSTEM = {
  cloudflare: { t: 'Cloudflare', kurz: 'CF', icon: 'wolke' },
  technitium: { t: 'Technitium', kurz: 'DNS', icon: 'rack' },
  npm: { t: 'NPMplus', kurz: 'NPM', icon: 'weiche' },
  keycloak: { t: 'Keycloak', kurz: 'SSO', icon: 'schild' },
  zabbix: { t: 'Zabbix', kurz: 'ZBX', icon: 'uhr' },
  'npm-zertifikat': { t: 'Zertifikat', kurz: 'TLS', icon: 'siegel' },
};

/* Stempel */
export function stempel(text, ton = '', opt = {}) {
  const k = ['stempel', ton, opt.doppelt ? 'doppelt' : '', opt.schraeg ? 'schraeg' : '', opt.voll ? 'voll' : '', opt.gross ? 'gross' : ''].filter(Boolean).join(' ');
  return h('span', { class: k, title: opt.titel }, opt.icon ? ico(opt.icon, 'k') : null, h('span', null, text));
}
export const artStempel = (art, opt = {}) => { const a = ART[art] || ART.unbekannt; return stempel(a.t, a.ton, { doppelt: a.doppelt, ...opt }); };
export const statusStempel = (st, opt = {}) => { const s = STATUS[st] || { t: st, ton: 'mute' }; return stempel(s.t, s.ton, opt); };

/* Knopf */
export function knopf(text, o = {}) {
  const cl = ['knopf', o.ton || '', o.voll ? 'voll' : '', o.klein ? 'klein' : '', o.still ? 'still' : '', o.nurIcon ? 'nuricon' : ''].filter(Boolean).join(' ');
  const kids = [o.icon ? ico(o.icon, 'k') : null, o.nurIcon ? h('span', { class: 'tx' }, text) : text];
  if (o.href && !o.disabled) return h('a', { class: cl, href: o.href, title: o.titel }, ...kids);
  return h('button', { class: cl, type: o.typ || 'button', onclick: o.disabled ? null : o.onclick, disabled: o.disabled ? true : null, title: o.titel }, ...kids);
}

/* Zettel (Hinweis mit Linie links) */
export function zettel(ton, titel, text, ...aktionen) {
  const z = h('div', { class: 'zettel ' + (ton || ''), role: ton === 'rot' ? 'alert' : 'status' },
    titel ? h('span', { class: 't' }, titel) : null, text ? h('span', null, text) : null);
  const a = aktionen.flat().filter(Boolean);
  if (a.length) z.append(h('div', { class: 'reihe' }, ...a));
  return z;
}

/* Siegel in der Listenzeile: Kürzel + Zustandszeichen */
export function marke(klasse, kurz, zustand, text, titel) {
  const icon = { ok: 'm-ok', fehlt: 'm-fehlt', abw: 'm-abw', nr: 'm-nr', warn: 'm-abw' }[zustand] || 'm-fehlt';
  const lesbar = { ok: 'vorhanden', fehlt: 'fehlt', abw: 'weicht ab', nr: 'nicht erreichbar', warn: 'bald fällig', na: 'nicht nötig' }[zustand];
  if (zustand === 'na') return h('span', { class: `mk m-${klasse} na`, title: titel || `${kurz}: nicht nötig` }, h('span', { class: 'l' }, kurz), h('span', { class: 'strich', 'aria-hidden': 'true' }, '–'), h('span', { class: 'nur-leser' }, `${kurz} nicht nötig`));
  return h('span', { class: `mk m-${klasse} ${zustand}`, title: titel || `${kurz}: ${lesbar}` },
    h('span', { class: 'l' }, kurz), ico(icon, 'k'), text ? h('span', { class: 't' }, text) : null, h('span', { class: 'nur-leser' }, titel || `${kurz} ${lesbar}`));
}

/* Ablaufband: 90 Tage Skala, Rest als Balken, Ende mit Datum */
export function band(z, warnTage = 14) {
  const tage = z.tage;
  const stufe = tage <= 5 ? 'krit' : tage <= warnTage ? 'warn' : '';
  const pct = Math.max(1, Math.min(100, (tage / 90) * 100));
  const ende = h('span', { class: 'ende ' + (pct < 24 ? 'rechts' : ''), style: `left:${pct}%` }, datum(z.gueltig_bis));
  return h('div', { class: 'band ' + stufe, role: 'img', 'aria-label': `Läuft in ${tageText(tage)} ab, am ${datum(z.gueltig_bis)}` },
    h('div', { class: 'skala' }), h('div', { class: 'rest', style: `width:${pct}%` }), h('span', { class: 'heute' }, 'Heute'), ende);
}
export const stufe = (tage, warn = 14) => (tage <= 5 ? 'krit' : tage <= warn ? 'warn' : '');
