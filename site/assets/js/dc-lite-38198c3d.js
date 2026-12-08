/* dc-lite — the small runtime behind the CHRLS Production pages.
   Each page ships already rendered (readable without JavaScript); this script wires it back up:
   it runs the page's own logic (class Component), keeps {{bindings}} live and redraws the
   <sc-if> / <sc-for> blocks when the state changes. */
(function () {
  'use strict';
  var W = window, D = document;
  var RX = /\{\{\s*([^}]+?)\s*\}\}/g;
  var ONE = /^\s*\{\{\s*([^}]+?)\s*\}\}\s*$/;
  var PRE = !!W.__DC_PRERENDER;

  function get(ctx, path) {
    var parts = String(path).split('.'), v = ctx;
    for (var i = 0; i < parts.length; i++) { if (v == null) return undefined; v = v[parts[i]]; }
    return v;
  }
  function str(v) { return v == null ? '' : String(v); }
  function interp(tpl, ctx) { return tpl.replace(RX, function (_, e) { return str(get(ctx, e)); }); }
  function one(tpl) { var m = ONE.exec(tpl || ''); return m ? m[1] : null; }
  function hash(s) { var h = 2166136261; for (var i = 0; i < s.length; i++) { h ^= s.charCodeAt(i); h = (h * 16777619) >>> 0; } return h.toString(36); }
  function sig(list) {
    try { return hash(JSON.stringify(list, function (k, v) { return typeof v === 'function' ? undefined : v; }) || ''); } catch (e) { return String(Math.random()); }
  }

  // ---- the base class the page logic extends ----
  function DCLogic(props) { this.props = props || {}; this.state = {}; }
  DCLogic.prototype.setState = function (u, cb) {
    var s = typeof u === 'function' ? u(this.state, this.props) : u;
    if (!s) return;
    if (!this.__prevState) this.__prevState = this.state;
    this.state = Object.assign({}, this.state, s);
    schedule(cb);
  };
  DCLogic.prototype.forceUpdate = function (cb) { schedule(cb); };
  W.DCLogic = DCLogic;

  var comp = null, vals = {}, mounted = false, queued = false, cbs = [];
  var binds = [];   // {el, a:{name:tpl}, t:tpl, ctx, last:{}}
  var blocks = [];  // {kind:'if'|'for', expr, as, src, start, end, on, sig, ctx}
  var nextId = 0;

  function schedule(cb) {
    if (cb) cbs.push(cb);
    if (PRE || queued) return;
    queued = true;
    Promise.resolve().then(update);
  }

  // ---- rendering a piece of template ----
  // top: true outside list items (those parts stay live); false inside a list item (redrawn with its list)
  function render(nodes, ctx, parent, before, top) {
    for (var i = 0; i < nodes.length; i++) {
      var n = nodes[i];
      if (n.nodeType === 3) {
        var t = n.nodeValue;
        if (t.indexOf('{{') < 0) { parent.insertBefore(D.createTextNode(t), before); continue; }
        var tn = D.createTextNode(interp(t, ctx));
        var raw = /^(style|script|textarea|title)$/i.test(parent.nodeName || '');
        if (PRE && top && !raw) parent.insertBefore(D.createComment('dc:t:' + encodeURIComponent(t)), before);
        parent.insertBefore(tn, before);
        if (top && !raw) binds.push({ el: tn, text: t, ctx: ctx, last: { text: tn.nodeValue } });
        continue;
      }
      if (n.nodeType !== 1) continue;
      var tag = n.localName;
      if (tag === 'sc-if' || tag === 'sc-for') { renderBlock(n, ctx, parent, before, top); continue; }
      var el = D.importNode(n, false), info = null, b = null;
      for (var j = el.attributes.length - 1; j >= 0; j--) {
        var at = el.attributes[j], v = at.value;
        if (v.indexOf('{{') < 0) continue;
        var nm = at.name;
        if (nm.slice(0, 2) === 'on') {
          el.removeAttribute(nm);
          bindEvent(el, nm.slice(2), one(v), top ? null : ctx);
          info = info || {}; (info.on = info.on || {})[nm.slice(2)] = one(v);
          continue;
        }
        var out = interp(v, ctx);
        el.setAttribute(nm, out);
        if (top) { b = b || { el: el, a: {}, ctx: ctx, last: {} }; b.a[nm] = v; b.last[nm] = out; }
        info = info || {}; (info.a = info.a || {})[nm] = v;
      }
      if (b) binds.push(b);
      if (PRE && info && (top || info.on)) el.setAttribute('data-dc', JSON.stringify(top ? info : { on: info.on }));
      parent.insertBefore(el, before);
      if (n.localName === 'template') { el.innerHTML = n.innerHTML; continue; }
      render(n.childNodes, ctx, el, null, top);
    }
  }

  function bindEvent(el, evt, expr, itemCtx) {
    if (!expr) return;
    el.addEventListener(evt, function (e) {
      var f = get(itemCtx || vals, expr);
      if (typeof f === 'function') return f(e);
    });
  }

  function renderBlock(n, ctx, parent, before, top) {
    var isIf = n.localName === 'sc-if';
    var expr = one(n.getAttribute(isIf ? 'value' : 'list'));
    if (!top) {
      // inside a list item: plain output, no markers
      if (isIf) { if (get(ctx, expr)) render(n.childNodes, ctx, parent, before, false); }
      else renderItems(n, ctx, get(ctx, expr), parent, before, null);
      return;
    }
    var id = nextId++;
    var blk = { kind: isIf ? 'if' : 'for', id: id, expr: expr, as: n.getAttribute('as'), src: n, ctx: ctx };
    blk.start = D.createComment(''); blk.end = D.createComment('/dc:' + blk.kind + ':' + id);
    parent.insertBefore(blk.start, before);
    parent.insertBefore(blk.end, before);
    if (isIf) {
      blk.on = !!get(ctx, expr);
      if (blk.on) render(n.childNodes, ctx, parent, blk.end, true);
      blk.start.nodeValue = 'dc:if:' + id + ':' + (blk.on ? 1 : 0);
    } else {
      var list = get(ctx, expr) || [];
      blk.sig = sig(list);
      renderItems(n, ctx, list, parent, blk.end, blk);
      blk.start.nodeValue = 'dc:for:' + id + ':' + blk.sig;
    }
    blocks.push(blk);
    if (PRE) { var tp = D.createElement('template'); tp.setAttribute('data-dc-b', id); tp.innerHTML = n.outerHTML; (D.body || parent).appendChild(tp); }
  }

  function renderItems(n, ctx, list, parent, before, blk) {
    var as = n.getAttribute('as') || 'item';
    for (var k = 0; k < (list ? list.length : 0); k++) {
      var c = Object.create(ctx); c[as] = list[k];
      if (blk && PRE) parent.insertBefore(D.createComment('dc:i'), before);
      render(n.childNodes, c, parent, before, false);
    }
  }

  function clear(blk) {
    var p = blk.start.parentNode, x = blk.start.nextSibling;
    while (x && x !== blk.end) { var nx = x.nextSibling; p.removeChild(x); x = nx; }
  }

  // ---- after the first paint: pick up what the build already rendered ----
  function hydrate() {
    var tpls = {};
    Array.prototype.forEach.call(D.querySelectorAll('template[data-dc-b]'), function (t) {
      tpls[t.getAttribute('data-dc-b')] = t.content.firstElementChild;
    });
    var walker = D.createTreeWalker(D.body, NodeFilter.SHOW_COMMENT), c, open = {}, found = [];
    var texts = [];
    while ((c = walker.nextNode())) {
      if (c.nodeValue.slice(0, 5) === 'dc:t:') { texts.push(c); continue; }
      var m = /^(\/?)dc:(if|for):(\d+)(?::(.*))?$/.exec(c.nodeValue);
      if (!m) continue;
      if (!m[1]) { open[m[3]] = { kind: m[2], id: +m[3], start: c, state: m[4] }; found.push(open[m[3]]); }
      else if (open[m[3]]) open[m[3]].end = c;
    }
    found.forEach(function (f) {
      var src = tpls[f.id]; if (!src || !f.end) return;
      var isIf = f.kind === 'if';
      var blk = { kind: f.kind, id: f.id, src: src, expr: one(src.getAttribute(isIf ? 'value' : 'list')), as: src.getAttribute('as'), ctx: vals, start: f.start, end: f.end };
      if (isIf) blk.on = f.state === '1'; else blk.sig = f.state;
      blocks.push(blk);
      if (!isIf) {
        // list items: rebind their clicks to the matching item
        var list = get(vals, blk.expr) || [], k = -1, x = blk.start.nextSibling;
        if (sig(list) !== blk.sig) return;
        while (x && x !== blk.end) {
          if (x.nodeType === 8 && x.nodeValue === 'dc:i') k++;
          else if (x.nodeType === 1 && k >= 0) {
            var ic = Object.create(vals); ic[blk.as || 'item'] = list[k];
            hookItem(x, ic);
          }
          x = x.nextSibling;
        }
      }
    });
    nextId = found.reduce(function (m, f) { return Math.max(m, f.id + 1); }, 0);
    texts.forEach(function (cm) {
      var tpl; try { tpl = decodeURIComponent(cm.nodeValue.slice(5)); } catch (e) { return; }
      var tn = cm.nextSibling;
      if (!tn || tn.nodeType !== 3) { tn = D.createTextNode(''); cm.parentNode.insertBefore(tn, cm.nextSibling); }
      if (!insideItem(tn.parentNode)) binds.push({ el: tn, text: tpl, ctx: null, last: { text: tn.nodeValue } });
    });
    // live bindings outside list items
    Array.prototype.forEach.call(D.querySelectorAll('[data-dc]'), function (el) {
      if (insideItem(el)) return;
      var info; try { info = JSON.parse(el.getAttribute('data-dc')); } catch (e) { return; }
      if (info.on) Object.keys(info.on).forEach(function (ev) { bindEvent(el, ev, info.on[ev], null); });
      if (info.a) { var b = { el: el, a: info.a, ctx: null, last: {} }; Object.keys(info.a).forEach(function (k) { b.last[k] = el.getAttribute(k); }); binds.push(b); }
    });
  }
  function hookItem(root, ic) {
    var els = [root].concat(Array.prototype.slice.call(root.querySelectorAll('[data-dc]')));
    els.forEach(function (el) {
      if (!el.hasAttribute || !el.hasAttribute('data-dc')) return;
      var info; try { info = JSON.parse(el.getAttribute('data-dc')); } catch (e) { return; }
      if (info.on) Object.keys(info.on).forEach(function (ev) { bindEvent(el, ev, info.on[ev], ic); });
      el.setAttribute('data-dc-item', '');
    });
  }
  function insideItem(el) {
    if (el.hasAttribute('data-dc-item')) return true;
    // an element that sits between the markers of a list belongs to an item
    for (var i = 0; i < blocks.length; i++) {
      var b = blocks[i];
      if (b.kind !== 'for') continue;
      var x = b.start.nextSibling;
      while (x && x !== b.end) { if (x === el || (x.nodeType === 1 && x.contains(el))) return true; x = x.nextSibling; }
    }
    return false;
  }

  // ---- a state change: refresh what depends on it ----
  function update() {
    queued = false;
    if (!comp) return;
    var prevState = comp.__prevState || comp.state; comp.__prevState = null;
    vals = comp.renderVals() || {};
    for (var i = 0; i < blocks.length; i++) {
      var b = blocks[i];
      if (!b.start.isConnected) { blocks.splice(i--, 1); continue; }
      if (b.kind === 'if') {
        var on = !!get(vals, b.expr);
        if (on === b.on) continue;
        b.on = on; clear(b);
        if (on) render(b.src.childNodes, vals, b.start.parentNode, b.end, true);
      } else {
        var list = get(vals, b.expr) || [], s = sig(list);
        if (s === b.sig) continue;
        b.sig = s; clear(b);
        renderItems(b.src, vals, list, b.start.parentNode, b.end, null);
      }
    }
    for (var j = 0; j < binds.length; j++) {
      var bd = binds[j];
      if (!bd.el.isConnected) { binds.splice(j--, 1); continue; }
      if (bd.text !== undefined) { var tv = interp(bd.text, vals); if (tv !== bd.last.text) { bd.el.nodeValue = tv; bd.last.text = tv; } continue; }
      for (var k in bd.a) {
        var v = interp(bd.a[k], vals);
        if (v !== bd.last[k]) { bd.el.setAttribute(k, v); bd.last[k] = v; }
      }
    }
    if (mounted && comp.componentDidUpdate) { try { comp.componentDidUpdate(comp.props, prevState); } catch (e) { if (W.console) console.error(e); } }
    var list2 = cbs; cbs = [];
    list2.forEach(function (f) { try { f(); } catch (e) {} });
  }

  // ---- start ----
  function propsOf(script) {
    var p = {};
    try { var spec = JSON.parse(script.getAttribute('data-props') || '{}'); Object.keys(spec).forEach(function (k) { if (k.charAt(0) !== '$' && spec[k] && 'default' in spec[k]) p[k] = spec[k].default; }); } catch (e) {}
    return p;
  }
  function boot() {
    var script = D.querySelector('script[type="text/x-dc"]');
    if (!script) return;
    var Component = new Function('DCLogic', script.textContent + '\n;return Component;')(DCLogic);
    comp = new Component(propsOf(script));
    if (!comp.state) comp.state = {};
    vals = comp.renderVals() || {};
    if (PRE) {
      var src = D.getElementById('dc-src');
      var frag = D.createDocumentFragment(), holder = D.createElement('div');
      holder.appendChild(frag);
      render(src.content.childNodes, vals, holder, null, true);
      while (holder.firstChild) D.body.insertBefore(holder.firstChild, src);
      src.parentNode.removeChild(src);
      W.__DC_DONE = true;
      return;
    }
    hydrate();
    update();
    mounted = true;
    W.__dc = { comp: comp, update: update };
    if (comp.componentDidMount) comp.componentDidMount();
    W.addEventListener('pagehide', function () { if (comp && comp.componentWillUnmount) { try { comp.componentWillUnmount(); } catch (e) {} } });
  }
  // a language picked by hand is remembered (Netlify reads the nf_lang cookie when it sends visitors to /fr/, /en/ or /nl/)
  D.addEventListener('click', function (e) {
    var a = e.target && e.target.closest ? e.target.closest('a[hreflang]') : null;
    var l = a && a.getAttribute('hreflang');
    if (l && /^(fr|en|nl)$/.test(l)) { try { D.cookie = 'nf_lang=' + l + '; path=/; max-age=31536000; SameSite=Lax'; } catch (err) {} }
  }, true);
  // this script comes last in the page: everything it needs is already there
  boot();
})();
