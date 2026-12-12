// Schnittstelle zum Server (Vertrag: ../API.md). Fehler werden als ApiFehler geworfen.
export const Z = { csrf: null, laufend: 0 };

export class ApiFehler extends Error {
  constructor(status, body) {
    super((body && body.meldung) || `Fehler ${status}`);
    this.status = status;
    this.kuerzel = (body && body.fehler) || (status === 0 ? 'netz' : 'fehler');
    this.body = body || {};
  }
}

const linie = () => document.getElementById('ladelinie');
function laden(an) {
  Z.laufend += an ? 1 : -1;
  const l = linie();
  if (!l) return;
  if (Z.laufend > 0) { l.classList.add('an'); l.style.width = '70%'; }
  else { l.style.width = '100%'; setTimeout(() => { if (Z.laufend === 0) { l.classList.remove('an'); l.style.width = '0'; } }, 220); }
}

export async function api(pfad, o = {}) {
  const methode = o.methode || 'GET';
  const kopf = { Accept: 'application/json' };
  if (methode !== 'GET') { kopf['Content-Type'] = 'application/json'; if (Z.csrf) kopf['X-DM-CSRF'] = Z.csrf; }
  laden(true);
  try {
    let r;
    try {
      r = await fetch('/api' + pfad, { method: methode, headers: kopf, credentials: 'same-origin', body: o.body !== undefined ? JSON.stringify(o.body) : undefined });
    } catch (e) { throw new ApiFehler(0, { meldung: 'Der Server antwortet nicht.' }); }
    let body = null;
    try { body = await r.json(); } catch (e) { /* leer */ }
    if (r.status === 401) { window.dispatchEvent(new CustomEvent('dm-401', { detail: body })); throw new ApiFehler(401, body || { meldung: 'Nicht angemeldet.' }); }
    if (!r.ok) throw new ApiFehler(r.status, body);
    return body;
  } finally { laden(false); }
}
export const get = (p) => api(p);
export const post = (p, body) => api(p, { methode: 'POST', body: body ?? {} });
export const put = (p, body) => api(p, { methode: 'PUT', body });
