// E-mail domain checks shared by the functions (the contact page has the same typo list in its own script).
import { promises as dns } from 'node:dns';
import { domainToASCII } from 'node:url';

const KNOWN = ['gmail.com', 'googlemail.com', 'hotmail.com', 'hotmail.be', 'hotmail.fr', 'hotmail.nl', 'hotmail.de', 'hotmail.co.uk',
  'hotmail.it', 'hotmail.es', 'outlook.com', 'outlook.be', 'outlook.fr', 'outlook.de', 'live.com', 'live.be', 'live.fr', 'live.nl',
  'live.de', 'live.co.uk', 'msn.com', 'yahoo.com', 'yahoo.fr', 'yahoo.de', 'yahoo.co.uk', 'yahoo.es', 'yahoo.it', 'ymail.com',
  'icloud.com', 'me.com', 'mac.com', 'skynet.be', 'telenet.be', 'proximus.be', 'scarlet.be', 'voo.be', 'orange.be', 'orange.fr',
  'free.fr', 'sfr.fr', 'laposte.net', 'wanadoo.fr', 'neuf.fr', 'bbox.fr', 'gmx.com', 'gmx.fr', 'gmx.de', 'gmx.net', 'web.de',
  't-online.de', 'ziggo.nl', 'kpnmail.nl', 'planet.nl', 'home.nl', 'xs4all.nl', 'hetnet.nl', 'telfort.nl', 'protonmail.com',
  'proton.me', 'pm.me', 'aol.com', 'aol.fr', 'tutanota.com', 'zoho.com', 'mail.com'];
const SET = new Set(KNOWN);
const ONLYCOM = new Set(['gmail', 'googlemail', 'icloud', 'protonmail', 'ymail', 'msn']);
const TLDFIX = { con: 'com', cmo: 'com', cpm: 'com', comm: 'com', ocm: 'com', vom: 'com', xom: 'com', cim: 'com', clm: 'com',
  cm: 'com', om: 'com', nte: 'net', ner: 'net', bee: 'be', ber: 'be', frr: 'fr' };

// edit distance, where two swapped neighbouring letters count as one mistake
function dist(a, b) {
  const m = a.length, n = b.length;
  if (Math.abs(m - n) > 2) return 9;
  const d = Array.from({ length: m + 1 }, (_, i) => [i]);
  for (let j = 0; j <= n; j++) d[0][j] = j;
  for (let i = 1; i <= m; i++) {
    for (let j = 1; j <= n; j++) {
      d[i][j] = Math.min(d[i - 1][j] + 1, d[i][j - 1] + 1, d[i - 1][j - 1] + (a[i - 1] === b[j - 1] ? 0 : 1));
      if (i > 1 && j > 1 && a[i - 1] === b[j - 2] && a[i - 2] === b[j - 1]) d[i][j] = Math.min(d[i][j], d[i - 2][j - 2] + 1);
    }
  }
  return d[m][n];
}

// a likely intended domain for a misspelled one (gmai.com -> gmail.com), or null
export function suggest(dom) {
  dom = String(dom || '').toLowerCase();
  if (!dom || SET.has(dom)) return null;
  const k = dom.lastIndexOf('.');
  if (k < 1) return null;
  const sld = dom.slice(0, k);
  const fixed = TLDFIX[dom.slice(k + 1)];
  const tld = fixed || dom.slice(k + 1);
  if (ONLYCOM.has(sld) && tld !== 'com') return `${sld}.com`;
  let best = null, bd = 9;
  for (const c of KNOWN) {
    const p = c.lastIndexOf('.');
    if (c.slice(p + 1) !== tld) continue;
    const cs = c.slice(0, p), dd = dist(sld, cs);
    if (dd <= (cs.length >= 6 ? 2 : 1) && dd < bd) { bd = dd; best = c; }
  }
  if (best && best !== dom) return best;
  return fixed ? `${sld}.${tld}` : null;
}

const within = (promise, ms) => Promise.race([
  promise,
  new Promise((_, reject) => setTimeout(() => reject(Object.assign(new Error('timeout'), { code: 'ETIMEOUT' })), ms)),
]);

// can this domain receive mail? { ok, why } — ok stays true when DNS cannot be reached
export async function canReceive(domain) {
  const d = domainToASCII(String(domain || '').trim().toLowerCase().replace(/\.$/, ''));
  if (!d || !/^(?=.{3,253}$)([a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z0-9-]{2,63}$/.test(d)) return { ok: false, why: 'syntax' };
  if (SET.has(d)) return { ok: true, why: 'known' };
  try {
    const mx = await within(dns.resolveMx(d), 2500);
    if (mx.some((r) => r.exchange && r.exchange !== '.')) return { ok: true, why: 'mx' };
    if (mx.length) return { ok: false, why: 'null-mx' };
  } catch (e) {
    if (e.code === 'ENOTFOUND') return { ok: false, why: 'no-domain' };
    if (e.code !== 'ENODATA') return { ok: true, why: 'unknown' };
  }
  // no MX record: mail can still go to the domain's own address (A or AAAA record)
  for (const look of ['resolve4', 'resolve6']) {
    try {
      const a = await within(dns[look](d), 2000);
      if (a.length) return { ok: true, why: 'address' };
    } catch (e) {
      if (e.code !== 'ENODATA' && e.code !== 'ENOTFOUND') return { ok: true, why: 'unknown' };
    }
  }
  return { ok: false, why: 'no-mail' };
}
