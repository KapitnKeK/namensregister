// Menü im Namensregister-Stil: Knopf mit drei Quadraten, Rechtsklick und langes Drücken öffnen dasselbe Menü.
// Auf dem Handy erscheint es als Blatt von unten, am Rechner neben dem Anker. Tastatur: Pfeile, Pos1/Ende, Enter, Esc.
import { h, ico } from './ui.js';

let offen = null;        // { el, anker, rueck }
const LANG = 500;        // ms für langes Drücken
const BEWEGUNG = 10;     // px, ab denen das Drücken als Scrollen gilt

export function schliessen(fokusZurueck = true) {
  if (!offen) return;
  const { el, anker, abraeumen } = offen;
  offen = null;
  abraeumen();
  el.remove();
  if (anker && anker.setAttribute) anker.setAttribute('aria-expanded', 'false');
  if (fokusZurueck && anker && anker.focus && document.contains(anker)) anker.focus({ preventScroll: true });
}
export const istOffen = () => !!offen;

function sichtbar(el) { return [...el.querySelectorAll('[role="menuitem"]:not([aria-disabled="true"])')]; }

/** punkte: [{kopf:'Text'} | {trenner:true} | {text, icon, onclick|href, gefahr, aus:'Grund', stempel}] */
export function oeffnen(anker, punkte, opt = {}) {
  schliessen(false);
  const blatt = window.matchMedia('(max-width: 599px)').matches;
  const liste = punkte.filter(Boolean);
  const el = h('div', { class: 'menue' + (blatt ? ' blatt' : ''), role: 'menu', 'aria-label': opt.titel || 'Aktionen', tabindex: '-1' });
  if (opt.titel) el.append(h('div', { class: 'menue-titel' }, opt.titel));
  liste.forEach((p) => {
    if (p.trenner) { el.append(h('div', { class: 'menue-trenner', role: 'separator' })); return; }
    if (p.kopf) { el.append(h('div', { class: 'menue-kopf', role: 'presentation' }, p.kopf)); return; }
    const aus = !!p.aus;
    const b = h('button', { type: 'button', role: 'menuitem', class: 'menue-punkt' + (p.gefahr ? ' gefahr' : ''), 'aria-disabled': aus ? 'true' : null, title: aus ? p.aus : null },
      p.icon ? ico(p.icon, 'k') : h('span', { class: 'leer-icon' }), h('span', { class: 'tx' }, p.text), p.stempel ? h('span', { class: 'menue-stempel' }, p.stempel) : null);
    b.addEventListener('click', () => {
      if (aus) return;
      schliessen(false);
      if (p.href) { if (location.hash === p.href) window.dispatchEvent(new HashChangeEvent('hashchange')); else location.hash = p.href; }
      else if (p.onclick) p.onclick();
    });
    el.append(b);
  });
  const hinweisAus = liste.find((p) => p.aus);
  if (hinweisAus && !liste.some((p) => !p.aus && !p.kopf && !p.trenner)) el.append(h('div', { class: 'menue-hinweis' }, hinweisAus.aus));

  const deck = h('div', { class: 'menue-deck' });         // fängt Außenklicks ab, auch auf dem Handy
  deck.addEventListener('pointerdown', (ev) => { ev.preventDefault(); schliessen(); });
  deck.addEventListener('contextmenu', (ev) => { ev.preventDefault(); schliessen(); });
  document.body.append(deck, el);
  const alt = el.remove.bind(el);
  el.remove = () => { alt(); deck.remove(); };   // Menü und Außenklick-Fläche verschwinden zusammen

  if (!blatt) {                                            // neben dem Anker oder dem Zeiger platzieren
    const r = anker && anker.getBoundingClientRect ? anker.getBoundingClientRect() : null;
    const px = opt.x ?? (r ? r.right : 12), py = opt.y ?? (r ? r.bottom + 4 : 12);
    el.style.left = '0px'; el.style.top = '0px';
    const w = el.offsetWidth, hh = el.offsetHeight;
    let x = opt.x != null ? px : px - w, y = py;
    if (x + w > innerWidth - 8) x = innerWidth - w - 8;
    if (x < 8) x = 8;
    if (y + hh > innerHeight - 8) y = Math.max(8, (r ? r.top - hh - 4 : py - hh));
    el.style.left = x + 'px'; el.style.top = y + 'px';
  }
  if (anker && anker.setAttribute) anker.setAttribute('aria-expanded', 'true');

  const taste = (ev) => {
    const eintr = sichtbar(el);
    const i = eintr.indexOf(document.activeElement);
    if (ev.key === 'Escape') { ev.preventDefault(); schliessen(); }
    else if (ev.key === 'ArrowDown') { ev.preventDefault(); (eintr[i + 1] || eintr[0])?.focus(); }
    else if (ev.key === 'ArrowUp') { ev.preventDefault(); (eintr[i - 1] || eintr[eintr.length - 1])?.focus(); }
    else if (ev.key === 'Home') { ev.preventDefault(); eintr[0]?.focus(); }
    else if (ev.key === 'End') { ev.preventDefault(); eintr[eintr.length - 1]?.focus(); }
    else if (ev.key === 'Tab') { schliessen(false); }
  };
  const bei = () => schliessen(false);
  el.addEventListener('keydown', taste);
  window.addEventListener('resize', bei); window.addEventListener('hashchange', bei);
  offen = { el, anker, abraeumen: () => { window.removeEventListener('resize', bei); window.removeEventListener('hashchange', bei); } };
  (sichtbar(el)[0] || el).focus({ preventScroll: true });
  return el;
}

/** ⋯-Knopf: liefere() gibt die Menüpunkte zurück (wird erst beim Öffnen aufgerufen, damit er den aktuellen Stand sieht). */
export function mehrKnopf(liefere, titel = 'Aktionen', opt = {}) {
  const b = h('button', { type: 'button', class: 'mehr' + (opt.klasse ? ' ' + opt.klasse : ''), 'aria-haspopup': 'menu', 'aria-expanded': 'false', 'aria-label': titel, title: titel }, ico('mehr'));
  b._liefere = liefere; b._menuTitel = opt.menuTitel;
  b.addEventListener('click', (ev) => { ev.preventDefault(); ev.stopPropagation(); if (offen && offen.anker === b) schliessen(); else oeffnen(b, liefere(), { titel: opt.menuTitel }); });
  return b;
}

/** Rechtsklick und langes Drücken auf einem Element (z. B. einer Zeile). Die normale Berührung bleibt unverändert. */
export function anbinden(el, liefere, opt = {}) {
  let timer = null, start = null, ausgeloest = 0;
  const abbrechen = () => { clearTimeout(timer); timer = null; };
  const auf = (x, y) => { ausgeloest = Date.now(); oeffnen(el, liefere(), { x, y, titel: opt.menuTitel }); };
  el.addEventListener('contextmenu', (ev) => {
    ev.preventDefault();
    if (Date.now() - ausgeloest < 700) return;                 // das lange Drücken hat schon geöffnet
    auf(ev.clientX, ev.clientY);
  });
  el.addEventListener('pointerdown', (ev) => {
    if (ev.pointerType === 'mouse' || ev.button > 0) return;
    start = { x: ev.clientX, y: ev.clientY };
    abbrechen();
    timer = setTimeout(() => { timer = null; auf(start.x, start.y); if (navigator.vibrate) navigator.vibrate(12); }, LANG);
  });
  el.addEventListener('pointermove', (ev) => { if (timer && start && Math.hypot(ev.clientX - start.x, ev.clientY - start.y) > BEWEGUNG) abbrechen(); });
  ['pointerup', 'pointercancel', 'pointerleave'].forEach((t) => el.addEventListener(t, abbrechen));
  el.addEventListener('click', (ev) => { if (Date.now() - ausgeloest < 700) { ev.preventDefault(); ev.stopPropagation(); } }, true);   // kein Öffnen nach langem Drücken
  el.addEventListener('dragstart', (ev) => { if (Date.now() - ausgeloest < 700) ev.preventDefault(); });
  return el;
}
