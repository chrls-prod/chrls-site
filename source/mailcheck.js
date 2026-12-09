/* CHRLS Production, contact form: catches mistakes in the e-mail address before the message is sent.
   1. a misspelled common provider (gmai.com -> gmail.com, hotmial.be -> hotmail.be, gmail.con -> gmail.com...)
   2. a domain that cannot receive mail, asked to /.netlify/functions/check-email (the domain only, never the address)
   A visitor whose address really is unusual clicks Send a second time and the message goes through. */
(function () {
  var T = __MAILTXT__;
  var KNOWN = ['gmail.com', 'googlemail.com', 'hotmail.com', 'hotmail.be', 'hotmail.fr', 'hotmail.nl', 'hotmail.de', 'hotmail.co.uk',
    'hotmail.it', 'hotmail.es', 'outlook.com', 'outlook.be', 'outlook.fr', 'outlook.de', 'live.com', 'live.be', 'live.fr', 'live.nl',
    'live.de', 'live.co.uk', 'msn.com', 'yahoo.com', 'yahoo.fr', 'yahoo.de', 'yahoo.co.uk', 'yahoo.es', 'yahoo.it', 'ymail.com',
    'icloud.com', 'me.com', 'mac.com', 'skynet.be', 'telenet.be', 'proximus.be', 'scarlet.be', 'voo.be', 'orange.be', 'orange.fr',
    'free.fr', 'sfr.fr', 'laposte.net', 'wanadoo.fr', 'neuf.fr', 'bbox.fr', 'gmx.com', 'gmx.fr', 'gmx.de', 'gmx.net', 'web.de',
    't-online.de', 'ziggo.nl', 'kpnmail.nl', 'planet.nl', 'home.nl', 'xs4all.nl', 'hetnet.nl', 'telfort.nl', 'protonmail.com',
    'proton.me', 'pm.me', 'aol.com', 'aol.fr', 'tutanota.com', 'zoho.com', 'mail.com'];
  var SET = {};
  KNOWN.forEach(function (d) { SET[d] = 1; });
  var ONLYCOM = { gmail: 1, googlemail: 1, icloud: 1, protonmail: 1, ymail: 1, msn: 1 };
  var TLDFIX = { con: 'com', cmo: 'com', cpm: 'com', comm: 'com', ocm: 'com', vom: 'com', xom: 'com', cim: 'com', clm: 'com',
    cm: 'com', om: 'com', nte: 'net', ner: 'net', bee: 'be', ber: 'be', frr: 'fr' };
  var RX = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;

  // edit distance, where two swapped neighbouring letters count as one mistake
  function dist(a, b) {
    var m = a.length, n = b.length, d = [], i, j;
    if (Math.abs(m - n) > 2) return 9;
    for (i = 0; i <= m; i++) d[i] = [i];
    for (j = 0; j <= n; j++) d[0][j] = j;
    for (i = 1; i <= m; i++) {
      for (j = 1; j <= n; j++) {
        d[i][j] = Math.min(d[i - 1][j] + 1, d[i][j - 1] + 1, d[i - 1][j - 1] + (a[i - 1] === b[j - 1] ? 0 : 1));
        if (i > 1 && j > 1 && a[i - 1] === b[j - 2] && a[i - 2] === b[j - 1]) d[i][j] = Math.min(d[i][j], d[i - 2][j - 2] + 1);
      }
    }
    return d[m][n];
  }

  function suggest(dom) {
    dom = String(dom || '').toLowerCase();
    if (!dom || SET[dom]) return null;
    var k = dom.lastIndexOf('.');
    if (k < 1) return null;
    var sld = dom.slice(0, k), tld = dom.slice(k + 1), fixed = TLDFIX[tld];
    if (fixed) tld = fixed;
    if (ONLYCOM[sld] && tld !== 'com') return sld + '.com';
    var best = null, bd = 9;
    KNOWN.forEach(function (c) {
      var p = c.lastIndexOf('.'), cs = c.slice(0, p);
      if (c.slice(p + 1) !== tld) return;
      var dd = dist(sld, cs);
      if (dd <= (cs.length >= 6 ? 2 : 1) && dd < bd) { bd = dd; best = c; }
    });
    if (best && best !== dom) return best;
    return fixed ? sld + '.' + tld : null;
  }

  var answers = {};
  function canReceive(dom) {
    if (SET[dom]) return Promise.resolve(true);
    if (answers[dom] !== undefined) return Promise.resolve(answers[dom]);
    if (!window.fetch) return Promise.resolve(true);
    var ctl = window.AbortController ? new AbortController() : null;
    var timer = setTimeout(function () { if (ctl) ctl.abort(); }, 3500);
    return fetch('/.netlify/functions/check-email?d=' + encodeURIComponent(dom), ctl ? { signal: ctl.signal } : {})
      .then(function (r) { return r.ok ? r.json() : { ok: true }; })
      .then(function (j) { clearTimeout(timer); var ok = !(j && j.ok === false); answers[dom] = ok; return ok; },
        function () { clearTimeout(timer); return true; });
  }

  function hintBox() {
    var m = document.getElementById('f-mail');
    return m && m.parentNode ? m.parentNode.querySelector('.mail-hint') : null;
  }
  function clear() {
    var b = hintBox();
    if (b) { b.hidden = true; b.textContent = ''; b.className = 'mail-hint'; }
  }
  function say(parts, warn) {
    var b = hintBox();
    if (!b) return;
    b.textContent = '';
    parts.forEach(function (p) {
      if (typeof p === 'string') { b.appendChild(document.createTextNode(p)); return; }
      var btn = document.createElement('button');
      btn.type = 'button';
      btn.className = 'mail-sug';
      btn.textContent = p.sug;
      btn.addEventListener('click', function () {
        var m = document.getElementById('f-mail');
        if (m) { m.value = p.sug; m.focus(); }
        clear();
      });
      b.appendChild(btn);
    });
    b.className = 'mail-hint' + (warn ? ' is-warn' : '');
    b.hidden = false;
    if (warn && b.scrollIntoView) { try { b.scrollIntoView({ block: 'nearest', behavior: 'smooth' }); } catch (e) {} }
  }
  function parts(mail) {
    var at = mail.lastIndexOf('@');
    return [mail.slice(0, at), mail.slice(at + 1).toLowerCase()];
  }
  function hintFor(mail, blocking) {
    var p = parts(mail), s = suggest(p[1]);
    if (!s) return false;
    say([T.did, { sug: p[0] + '@' + s }, T.q].concat(blocking ? [T.keep] : []), blocking);
    return true;
  }

  var kept = {};
  function check(mail) {
    mail = String(mail || '').trim();
    var key = mail.toLowerCase();
    if (kept[key] || !RX.test(mail)) return Promise.resolve(true);
    if (hintFor(mail, true)) { kept[key] = 1; return Promise.resolve(false); }
    var dom = parts(mail)[1];
    return canReceive(dom).then(function (ok) {
      if (ok) { clear(); return true; }
      kept[key] = 1;
      say([T.nomx.replace('%s', dom), T.keep], true);
      return false;
    });
  }

  document.addEventListener('focusout', function (e) {
    var t = e.target;
    if (!t || t.id !== 'f-mail') return;
    var v = String(t.value || '').trim();
    if (RX.test(v) && !kept[v.toLowerCase()]) { if (!hintFor(v, false)) clear(); }
  }, true);
  document.addEventListener('input', function (e) {
    if (e.target && e.target.id === 'f-mail') clear();
  }, true);

  window.CHRLS_MAIL = { check: check, suggest: suggest };
})();
