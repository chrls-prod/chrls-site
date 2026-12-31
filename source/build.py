#!/usr/bin/env python3
"""Turns the CHRLS canvas pages (*.dc.html) into the static site published on Netlify.

  python3 build.py            # prepare + prerender + finalize into ./site
Steps: 1) prepare: rewrite links/assets, add the form and SEO bits, write prerender inputs;
       2) prerender: headless Chrome renders each page once (dc-lite, prerender mode);
       3) finalize: clean up, head tags, sitemap, robots, redirects, headers.
"""
import hashlib, html, json, os, re, shutil, subprocess, sys, threading, http.server, functools
from pathlib import Path
import seo_extra

HERE = Path(__file__).resolve().parent
CFG = json.load(open(HERE / 'config.json'))
SRC = Path(CFG['pages_dir'])            # the canvas pages
# blob id -> original local file (pictures as uploaded to the canvas); optional: see REUSE
FOUND = json.load(open(CFG['assets_map'])) if Path(CFG.get('assets_map') or '/nonexistent').exists() else {}
# The last published site (a copy of site/): a picture whose original is not on this machine is taken back
# from there, already converted, under the same name (blob_outputs.json says which file each picture became).
REUSE = Path(CFG['reuse_dir']) if CFG.get('reuse_dir') else None
BLOB_OUT_FILE = HERE / 'blob_outputs.json'
BLOB_OUT = json.load(open(BLOB_OUT_FILE)) if BLOB_OUT_FILE.exists() else {}
BUILD = Path(CFG['work_dir'])           # prerender inputs (served locally)
OUT = Path(CFG['out_dir'])              # final site (Netlify publish dir)
SITE = 'https://chrlsproduction.com'
LANGS = ['fr', 'en', 'nl']
SEG = {'fr': 'projets', 'en': 'projects', 'nl': 'projecten'}
LEGAL = {'fr': 'mentions-legales', 'en': 'legal-notice', 'nl': 'wettelijke-vermeldingen'}
SLUG = {
    '12H': '12h-de-spa', 'BIV': 'biv-team', 'CAM': 'camimax', 'CSB': 'centre-sportif-bertransart',
    'DUC': 'ducati-days', 'ECL': 'eclipse', 'ELX': 'elixir-des-sens', 'EMP': 'plateau-emparis',
    'EN': 'energy', 'KIM': 'kimmo', 'LOU': 'boulangerie-louise', 'LV': 'lv-atelier', 'MC-KRO': 'kromatiek',
    'MC-PAS': 'passshok', 'MC-STV': 'stv', 'MDA': 'domaine-mont-des-anges', 'MON': 'mona-ilsa',
    'MOTO': 'moto', 'RCF': 'rugby-club-frameries', 'RGCH': 'rgch', 'RQ': 'ronquieres-festival',
    'SBGN': 'sbg-concept-natur-arbor', 'SBGT': 'sbg-concept', 'SER': 'la-serre',
    'SSS': 'scene-sur-sambre', 'WEC': 'wec-spa-2024',
}
# The projects: a page per category (Categorie-XX.dc.html is drawn once per category, at /xx/projets/<category>/)
CAT_SLUG = {
    'music':       {'fr': 'musique', 'en': 'music', 'nl': 'muziek'},
    'multicam':    {'fr': 'multicamera', 'en': 'multicam', 'nl': 'multicamera'},
    'sports':      {'fr': 'sports', 'en': 'sports', 'nl': 'sport'},
    'motorsports': {'fr': 'sports-mecaniques', 'en': 'motorsports', 'nl': 'motorsport'},
    'build':       {'fr': 'batiment-exterieurs', 'en': 'building-landscaping', 'nl': 'bouw-buitenaanleg'},
    'realestate':  {'fr': 'immobilier', 'en': 'real-estate', 'nl': 'vastgoed'},
    'hospitality': {'fr': 'receptions-gastronomie', 'en': 'hospitality-food', 'nl': 'recepties-gastronomie'},
    'corporate':   {'fr': 'entreprises', 'en': 'corporate', 'nl': 'bedrijven'},
    'other':       {'fr': 'realisations-diverses', 'en': 'other-projects', 'nl': 'andere-projecten'},
    'personal':    {'fr': 'projets-personnels', 'en': 'personal-projects', 'nl': 'persoonlijke-projecten'},
}
SEO = json.load(open(HERE / 'seo.json'))
IMG_NAMES = json.load(open(HERE / 'img_names.json'))  # blob id -> file name (without hash)
VARIANTS = (720, 1080)  # widths of the smaller copies of each picture
AMAP = {}


def cat_url(L, cid):
    return f'/{L}/{SEG[L]}/{CAT_SLUG[cid][L]}/'


def src_file(name):
    """The canvas file a page is drawn from ('Categorie@music-FR' -> Categorie-FR.dc.html)."""
    return SRC / (re.sub(r'^Categorie@[a-z]+-', 'Categorie-', name) + '.dc.html')


def page_url(name):
    """'Projet-RQ-FR' -> '/fr/projets/ronquieres-festival/' (None if the page is not published)."""
    m = re.fullmatch(r'(V3|Categorie(?:@[a-z]+)?|Legal|Page-404|Projet(?:-(.+))?)-(FR|EN|NL)', name)
    if not m:
        return None
    kind, code, L = m.group(1), m.group(2), m.group(3).lower()
    if kind == 'V3':
        return f'/{L}/'
    if kind.startswith('Categorie@'):
        return cat_url(L, kind[len('Categorie@'):])
    if kind == 'Categorie':
        return cat_url(L, 'music')   # the old list address now opens the first category (_redirects)
    if kind == 'Legal':
        return f'/{L}/{LEGAL[L]}/'
    if kind == 'Page-404':
        return '/404.html' if L == 'fr' else f'/{L}/404.html'
    if code is None:
        return f'/{L}/{SEG[L]}/'   # the old generic project page: send to the list
    return f'/{L}/{SEG[L]}/{SLUG[code]}/'


def pages():
    out = []
    for f in sorted(SRC.glob('*.dc.html')):
        name = f.name[:-len('.dc.html')]
        if name.startswith(('Main', 'V2-')) or re.fullmatch(r'Projet-(FR|EN|NL)', name):
            continue
        m = re.fullmatch(r'Categorie-(FR|EN|NL)', name)
        if m:
            out += [f'Categorie@{cid}-{m.group(1)}' for cid in CAT_SLUG]
            continue
        out.append(name)
    return out


# ---------- assets ----------
def short(path):
    return hashlib.sha256(open(path, 'rb').read()).hexdigest()[:8]


def build_assets():
    """Copies fonts, icons, the runtime, images (as WebP) and the hero video. Returns {old url: new url}."""
    amap = {}
    dst = BUILD / 'assets'
    for d in ('img', 'video', 'fonts', 'js', 'og'):
        (dst / d).mkdir(parents=True, exist_ok=True)
    from PIL import Image
    used = {}
    for name in pages():
        for bid in re.findall(r'/_blob/([0-9a-f]{32})', src_file(name).read_text()):
            used.setdefault(bid, name)
    taken = set()
    for bid, first in used.items():
        if (bid not in FOUND or not Path(FOUND[bid]).exists()) and REUSE and bid in BLOB_OUT:
            reuse_blob(bid, dst, amap)
            continue
        src = Path(FOUND[bid])
        stem = re.sub(r'[^a-z0-9]+', '-', src.stem.lower()).strip('-')
        if bid in IMG_NAMES:
            # a descriptive, keyword-based file name (img_names.json), e.g. 12h-de-spa-ford-vds-racing-03
            stem = IMG_NAMES[bid]
        if re.fullmatch(r'([0-9a-f]{8}-)?image(-\d+)?', stem) or len(stem) < 3:
            m = re.fullmatch(r'Projet-(.+)-(FR|EN|NL)', first)
            stem = (SLUG.get(m.group(1)) if m else 'chrls') + '-photo'
        parent = re.sub(r'[^a-z0-9]+', '-', src.parent.name.lower()).strip('-')
        if bid not in IMG_NAMES and parent and parent not in ('uploads', 'assets', 'user-data', 'out', 'minia') and not stem.startswith(parent):
            stem = f'{parent}-{stem}'
        h = short(src)
        if src.suffix.lower() == '.mp4':
            # the home video: a lighter encode, a cropped upright one for phones held upright, a small one for the rest
            hv = CFG['hero_video']
            names = {}
            for k in ('big', 'small', 'portrait'):
                if k not in hv:
                    continue
                p = Path(hv[k])
                h = short(p)
                o = dst / 'video' / (p.name if p.stem.endswith('-' + h) else f'{p.stem}-{h}.mp4')
                shutil.copyfile(p, o)
                names[k] = f'/assets/video/{o.name}'
            amap[f'/_blob/{bid}'] = names['big']
            amap['__hero_small__'] = names['small']
            if 'portrait' in names:
                amap['__hero_portrait__'] = names['portrait']
            continue
        base = f'{stem}-{h}'
        while base in taken:
            base += 'x'
        taken.add(base)
        out = dst / 'img' / f'{base}.webp'
        if not out.exists():
            im = Image.open(src)
            alpha = im.mode in ('RGBA', 'LA') or (im.mode == 'P' and 'transparency' in im.info)
            im = im.convert('RGBA' if alpha else 'RGB')
            im.save(out, 'WEBP', quality=90 if alpha else 82, method=6)
        # smaller copies for phones and small columns (srcset): 720 and 1080 px wide
        for vw in VARIANTS:
            vout = dst / 'img' / f'{base}-w{vw}.webp'
            if vout.exists():
                continue
            with Image.open(out) as im:
                if im.width < vw * 1.25:
                    continue
                alpha = im.mode in ('RGBA', 'LA')
                im.resize((vw, round(im.height * vw / im.width)), Image.LANCZOS).save(vout, 'WEBP', quality=90 if alpha else 80, method=6)
        amap[f'/_blob/{bid}'] = f'/assets/img/{out.name}'
    # what each picture became, so a later build can do without the originals
    for k, v in amap.items():
        if k.startswith('/_blob/') and v.startswith('/assets/img/'):
            BLOB_OUT[k[len('/_blob/'):]] = v
    json.dump(dict(sorted(BLOB_OUT.items())), open(BLOB_OUT_FILE, 'w'), indent=1, ensure_ascii=False)
    # fonts (self-hosted: no request to Google)
    fsrc = Path(CFG.get('fonts_dir') or '/nonexistent')
    fonts = {
        'dm-sans-latin.woff2': fsrc / '@fontsource-variable/dm-sans/files/dm-sans-latin-opsz-normal.woff2',
        'dm-sans-latin-ext.woff2': fsrc / '@fontsource-variable/dm-sans/files/dm-sans-latin-ext-opsz-normal.woff2',
        'bebas-neue-latin.woff2': fsrc / '@fontsource/bebas-neue/files/bebas-neue-latin-400-normal.woff2',
        'bebas-neue-latin-ext.woff2': fsrc / '@fontsource/bebas-neue/files/bebas-neue-latin-ext-400-normal.woff2',
    }
    for n, p in fonts.items():
        shutil.copyfile(p if p.exists() else REUSE / 'assets' / 'fonts' / n, dst / 'fonts' / n)
    # icons
    for n in ('favicon.ico', 'favicon.svg', 'apple-touch-icon.png', 'icon-192.png', 'icon-512.png'):
        p = Path(CFG.get('brand_dir') or '/nonexistent') / n
        shutil.copyfile(p if p.exists() else REUSE / n, BUILD / n)
    # runtime
    js = (HERE / 'dc-lite.js').read_bytes()
    jsn = f'dc-lite-{hashlib.sha256(js).hexdigest()[:8]}.js'
    for old in (dst / 'js').glob('dc-lite-*.js'):
        old.unlink()
    (dst / 'js' / jsn).write_bytes(js)
    amap['__runtime__'] = f'/assets/js/{jsn}'
    return amap


def reuse_blob(bid, dst, amap):
    """A picture (or the home video) taken back from the last published site, converted copies included."""
    out = BLOB_OUT[bid]
    if isinstance(out, dict):   # the home video: its three encodes
        for k, u in out.items():
            shutil.copyfile(REUSE / u.lstrip('/'), dst / 'video' / Path(u).name)
        amap[f'/_blob/{bid}'] = out['big']
        amap['__hero_small__'] = out['small']
        if 'portrait' in out:
            amap['__hero_portrait__'] = out['portrait']
        return
    name = Path(out).name
    shutil.copyfile(REUSE / out.lstrip('/'), dst / 'img' / name)
    for vw in VARIANTS:
        v = REUSE / 'assets' / 'img' / f'{name[:-len(".webp")]}-w{vw}.webp'
        if v.exists():
            shutil.copyfile(v, dst / 'img' / v.name)
    amap[f'/_blob/{bid}'] = out


FONT_CSS = """@font-face{font-family:'DM Sans';font-style:normal;font-display:swap;font-weight:100 1000;src:url(/assets/fonts/dm-sans-latin-ext.woff2) format('woff2');unicode-range:U+0100-02BA,U+02BD-02C5,U+02C7-02CC,U+02CE-02D7,U+02DD-02FF,U+0304,U+0308,U+0329,U+1D00-1DBF,U+1E00-1E9F,U+1EF2-1EFF,U+2020,U+20A0-20AB,U+20AD-20C0,U+2113,U+2C60-2C7F,U+A720-A7FF}
@font-face{font-family:'DM Sans';font-style:normal;font-display:swap;font-weight:100 1000;src:url(/assets/fonts/dm-sans-latin.woff2) format('woff2');unicode-range:U+0000-00FF,U+0131,U+0152-0153,U+02BB-02BC,U+02C6,U+02DA,U+02DC,U+0304,U+0308,U+0329,U+2000-206F,U+20AC,U+2122,U+2191,U+2193,U+2212,U+2215,U+FEFF,U+FFFD}
@font-face{font-family:'Bebas Neue';font-style:normal;font-display:swap;font-weight:400;src:url(/assets/fonts/bebas-neue-latin-ext.woff2) format('woff2');unicode-range:U+0100-02BA,U+02BD-02C5,U+02C7-02CC,U+02CE-02D7,U+02DD-02FF,U+0304,U+0308,U+0329,U+1D00-1DBF,U+1E00-1E9F,U+1EF2-1EFF,U+2020,U+20A0-20AB,U+20AD-20C0,U+2113,U+2C60-2C7F,U+A720-A7FF}
@font-face{font-family:'Bebas Neue';font-style:normal;font-display:swap;font-weight:400;src:url(/assets/fonts/bebas-neue-latin.woff2) format('woff2');unicode-range:U+0000-00FF,U+0131,U+0152-0153,U+02BB-02BC,U+02C6,U+02DA,U+02DC,U+0304,U+0308,U+0329,U+2000-206F,U+20AC,U+2122,U+2191,U+2193,U+2212,U+2215,U+FEFF,U+FFFD}
.vh{position:absolute!important;width:1px!important;height:1px!important;padding:0!important;margin:-1px!important;overflow:hidden!important;clip:rect(0,0,0,0)!important;white-space:nowrap!important;border:0!important}"""

HOME_EARLY = """<script>try{var h=(location.hash||'').slice(1);if(sessionStorage.getItem('chrls_intro')==='1'||['work','story','process','faq','contact'].indexOf(h)>=0)document.documentElement.className+=' no-intro'}catch(e){}</script>
<style>.no-intro .ld,.no-intro .ld-line{display:none!important}.no-intro #top{--d:.15s!important}</style>"""


# ---------- per page ----------
def split_page(text):
    head_title = re.search(r'<title>(.*?)</title>', text, re.S).group(1)
    lang = re.search(r'<html lang="(\w+)"', text).group(1)
    helmet = text[text.index('<helmet>') + len('<helmet>'):text.index('</helmet>')]
    body = text[text.index('</helmet>') + len('</helmet>'):text.index('</x-dc>')]
    m = re.search(r'(<script type="text/x-dc"[^>]*>)(.*?)</script>', text, re.S)
    return head_title, lang, helmet, body, m.group(1), m.group(2)


def rewrite(s, amap, cat=None):
    s = re.sub(r'/_blob/[0-9a-f]{32}', lambda m: amap.get(m.group(0), m.group(0)), s)
    # links to a category of projects go to that category's page; the language switch of a category page
    # goes to the same category in the other language
    s = re.sub(r'\bCategorie-(FR|EN|NL)\.dc\.html#([a-z]+)',
               lambda m: cat_url(m.group(1).lower(), m.group(2)) if m.group(2) in CAT_SLUG else m.group(0), s)
    s = re.sub(r'\bCategorie-(FR|EN|NL)\.dc\.html(?![#\w])', lambda m: cat_url(m.group(1).lower(), cat or 'music'), s)

    def link(m):
        u = page_url(m.group(1))
        return u if u else m.group(0)
    return re.sub(r'\b((?:V3|Categorie|Legal|Page-404|Projet)(?:-[A-Z0-9]+)*-(?:FR|EN|NL))\.dc\.html', link, s)


def patch_home(body, code, L):
    t = SEO['home'][L]
    # H1: what the page is about, for Google and screen readers. The big C H R L S / PRODUCTION logo is
    # drawn with letters: it stays out of the H1 (else the title reads « … Hainaut CHRLS PRODUCTION »)
    opening = '<h1 class="logo-c bebas" aria-label="CHRLS Production">'
    i = body.index(opening)
    j = body.index('</h1>', i)
    logo = '<div class="logo-c bebas" aria-hidden="true">' + body[i + len(opening):j] + '</div>'
    body = body[:i] + f'<h1 class="vh">{html.escape(t["h1"])}</h1>\n' + logo + body[j + len('</h1>'):]
    # where he works, said once, quietly
    body = re.sub(r'(<p class="contact-txt">.*?</p>)',
                  lambda m: m.group(1) + f'\n        <p class="contact-zone">{html.escape(t["zone"])}</p>', body, count=1, flags=re.S)
    # the form, sent through Netlify Forms
    body = body.replace('<form class="cform">',
                        '<form class="cform" name="contact" method="POST" data-netlify="true" netlify-honeypot="bot-field">'
                        f'<input type="hidden" name="form-name" value="contact"><input type="hidden" name="langue" value="{L}">'
                        '<p class="vh" aria-hidden="true"><label>Ne pas remplir <input name="bot-field" tabindex="-1" autocomplete="off"></label></p>', 1)
    for fid, nm in (('f-name', 'nom'), ('f-mail', 'email'), ('f-type', 'type'), ('f-src', 'source'), ('f-msg', 'message')):
        body = re.sub(rf'(<(?:input|select|textarea) id="{fid}")', rf'\1 name="{nm}"', body, count=1)
    # the home video: wide screens get 1080p, phones held upright a sharp upright crop, other small screens 720p
    m = re.search(r'<video class="hero-vid" src="([^"]+)"', body)
    if m and '__hero_small__' in AMAP:
        body = body.replace(m.group(0), '<video class="hero-vid"', 1)
        body = re.sub(r'(<video class="hero-vid"[^>]*>)', lambda v: v.group(1) + f'<source src="{m.group(1)}" type="video/mp4" media="(min-width: 801px)">' + (f'<source src="{AMAP["__hero_portrait__"]}" type="video/mp4" media="(orientation: portrait)">' if '__hero_portrait__' in AMAP else '') + f'<source src="{AMAP["__hero_small__"]}" type="video/mp4">', body, count=1)
    # the e-mail address is checked before sending (mailcheck.js), and repeated in the thank-you message
    mt = MAILTXT[L]
    mail_input = re.search(r'<input id="f-mail"[^>]*>', body)
    assert mail_input, 'mail input not found'
    body = body.replace(mail_input.group(0), mail_input.group(0) + '<p class="mail-hint" aria-live="polite" hidden></p>', 1)
    body, n = re.subn(r'(<p class="thx-p">.*?</p>)', lambda m: m.group(1) + (
        f'\n        <p class="thx-mail">{html.escape(mt["copy"])} <b>{{{{sentTo}}}}</b>. '
        f'<button type="button" class="thx-fix" onClick="{{{{fix}}}}">{html.escape(mt["wrong"])}</button></p>'), body, count=1, flags=re.S)
    assert n == 1, 'thank-you text not found'
    send = "        this.setState({ sent: true, err: false });\n      },\n      again: () => this.setState({ sent: false, err: false }),"
    assert send in code, 'send handler not found'
    code = code.replace(send, SEND_JS, 1)
    sent_line = 'sent: !!this.state.sent,'
    assert sent_line in code, 'sent value not found'
    code = code.replace(sent_line, sent_line + "\n      sentTo: this.state.sentTo || '',", 1)
    return body, code


def patch_category(body, code, L, cid):
    """One category of the projects page: only its projects, its tab marked, the tabs are plain links.
    An old address with #category (the list before it had a page per category) goes to that category's page."""
    urls = {c: cat_url(L, c) for c in CAT_SLUG}
    # tabs: real links, no in-page switching
    n0 = body.count('onClick="{{t.pick}}"')
    assert n0 == 1, 'category tab not found'
    body = body.replace(' onClick="{{t.pick}}"', '', 1)
    old = "href: CAT_FILE + '#' + c.id,"
    assert old in code, 'tab link not found'
    code = code.replace(old, 'href: CAT_URLS[c.id],', 1)
    # only this category's projects in the page
    m = re.search(r'const PROJ = (\[.*?\]);', code, re.S)
    proj = [p for p in json.loads(m.group(1)) if p['cat'] == cid]
    code = code.replace(m.group(0), 'const PROJ = ' + json.dumps(proj, ensure_ascii=False) + ';', 1)
    # the page's category is fixed
    i = code.index('    const s0 = fromStore();')
    j = code.index('}, 250);', i) + len('}, 250);')
    code = code[:i] + (
        "    // a page per category; an old link to the list with #category opens that category's page\n"
        "    const h0 = fromHash();\n"
        "    if (h0 && h0 !== PAGE_CAT && CAT_URLS[h0]) { try { location.replace(CAT_URLS[h0]); } catch (e) {} }\n"
        "    this.state = { cat: PAGE_CAT, navHidden: false };") + code[j:]
    code = code.replace('class Component extends DCLogic {',
                        f"const PAGE_CAT = {json.dumps(cid)};\nconst CAT_URLS = {json.dumps(urls)};\nclass Component extends DCLogic {{", 1)
    return body, code


# what the form does once the fields are filled: check the address, post to Netlify Forms (on the page itself,
# '/' is redirected by language), show the thanks with the address; "fix" brings the form back filled in
SEND_JS = """        const go = () => {
          const f = document.querySelector('form.cform');
          const keep = {};
          ['f-name', 'f-mail', 'f-type', 'f-src', 'f-msg'].forEach((id) => { const el = document.getElementById(id); if (el) keep[id] = el.value; });
          this._lastForm = keep;
          try { if (f) fetch(location.pathname, { method: 'POST', headers: { 'Content-Type': 'application/x-www-form-urlencoded' }, body: new URLSearchParams(new FormData(f)).toString() }).catch(() => {}); } catch (e) {}
          this.setState({ sent: true, err: false, sentTo: mail });
        };
        const mc = window.CHRLS_MAIL;
        if (!mc) { go(); return; }
        if (this._checking) return;
        this._checking = true;
        mc.check(mail).then((ok) => { this._checking = false; if (ok) go(); }, () => { this._checking = false; go(); });
      },
      again: () => this.setState({ sent: false, err: false }),
      fix: () => {
        const keep = this._lastForm || {};
        this.setState({ sent: false, err: false });
        setTimeout(() => {
          Object.keys(keep).forEach((id) => { const el = document.getElementById(id); if (el) el.value = keep[id]; });
          const m = document.getElementById('f-mail');
          if (m) { m.focus(); try { m.select(); } catch (e) {} }
        }, 90);
      },"""

MAILTXT = {
    'fr': {'did': 'Vouliez-vous dire ', 'q': ' ?',
           'keep': ' Si votre adresse est correcte, cliquez à nouveau sur « Envoyer le message ».',
           'nomx': 'Le domaine « %s » ne semble pas recevoir d’e-mails. Vérifiez votre adresse.',
           'copy': 'Vous recevrez une copie de votre message à l’adresse', 'wrong': 'Ce n’est pas la bonne adresse ?'},
    'en': {'did': 'Did you mean ', 'q': '?',
           'keep': ' If your address is correct, click “Send message” again.',
           'nomx': 'The domain “%s” doesn’t seem to receive email. Please check your address.',
           'copy': 'You’ll receive a copy of your message at', 'wrong': 'Wrong address?'},
    'nl': {'did': 'Bedoelde u ', 'q': '?',
           'keep': ' Klopt uw adres, klik dan nogmaals op ‘Bericht versturen’.',
           'nomx': 'Het domein ‘%s’ lijkt geen e-mails te ontvangen. Controleer uw adres.',
           'copy': 'U ontvangt een kopie van uw bericht op', 'wrong': 'Verkeerd adres?'},
}
MAIL_CSS = ('.mail-hint{margin:6px 0 0;font-size:13px;line-height:1.45;color:#C2C2C2}.mail-hint[hidden]{display:none}'
            '.mail-hint.is-warn{color:#EDEDED}'
            '.mail-sug{padding:0;border:0;background:none;color:var(--acc);font:inherit;text-decoration:underline;text-underline-offset:3px;cursor:pointer;word-break:break-all}'
            '.thx-mail{margin:0;font-size:15px;line-height:1.6;color:#959595;max-width:520px;animation:thxUp .7s cubic-bezier(.2,.8,.2,1) .85s both}'
            '.thx-mail b{color:#EDEDED;font-weight:500;word-break:break-all}'
            '.thx-fix{padding:0;border:0;background:none;color:inherit;font:inherit;text-decoration:underline;text-underline-offset:3px;cursor:pointer}'
            '.thx-fix:hover{color:#FFFFFF}'
            '@media (prefers-reduced-motion:reduce){.thx-mail{animation:none}}')


def mail_script(L):
    js = (HERE / 'mailcheck.js').read_text()
    return '<script>' + js.replace('__MAILTXT__', json.dumps({k: MAILTXT[L][k] for k in ('did', 'q', 'keep', 'nomx')}, ensure_ascii=False)) + '</script>'


def prepare():
    if BUILD.exists():
        shutil.rmtree(BUILD)
    BUILD.mkdir(parents=True)
    amap = build_assets()
    AMAP.update(amap)
    manifest = []
    for name in pages():
        text = src_file(name).read_text()
        title, lang, helmet, body, xtag, code = split_page(text)
        helmet = re.sub(r'<link rel="preconnect" href="https://fonts\.googleapis\.com">\s*', '', helmet)
        helmet = re.sub(r'<link rel="stylesheet" href="https://fonts\.googleapis\.com[^>]*>\s*', '', helmet)
        mc = re.fullmatch(r'Categorie@([a-z]+)-(FR|EN|NL)', name)
        cat = mc.group(1) if mc else None
        helmet, body, code = rewrite(helmet, amap, cat), rewrite(body, amap, cat), rewrite(code, amap, cat)
        L = lang
        if cat:
            body, code = patch_category(body, code, L, cat)
        if name.startswith('V3-'):
            body, code = patch_home(body, code, L)
            helmet += '\n<style>.contact-zone{margin:-12px 0 0;max-width:380px;color:#959595;font-size:14px;line-height:1.55}@media (max-width:760px){.contact-zone{order:4;width:100%;max-width:none;margin:18px 0 0;text-align:center;font-size:13px}}</style>'
            helmet += f'\n<style>{MAIL_CSS}</style>\n' + mail_script(L)
        url = page_url(name)
        path = BUILD / (url.lstrip('/') + ('' if url.endswith('.html') else 'index.html'))
        path.parent.mkdir(parents=True, exist_ok=True)
        early = HOME_EARLY if name.startswith('V3-') else ''
        doc = f"""<!doctype html>
<html lang="{lang}">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{title}</title>
<!--SEO-->
<link rel="preload" href="/assets/fonts/dm-sans-latin.woff2" as="font" type="font/woff2" crossorigin>
<link rel="preload" href="/assets/fonts/bebas-neue-latin.woff2" as="font" type="font/woff2" crossorigin>
<style>{FONT_CSS}</style>
<style>@media (prefers-reduced-motion:no-preference){{@view-transition{{navigation:auto}}}}</style>
{early}
{helmet.strip()}
</head>
<body>
<template id="dc-src">{body}</template>
{xtag}{code}</script>
<script>window.__DC_PRERENDER=1</script>
<script src="{amap['__runtime__']}"></script>
</body>
</html>
"""
        path.write_text(doc)
        manifest.append({'name': name, 'url': url, 'file': str(path.relative_to(BUILD)), 'lang': lang})
    json.dump({'pages': manifest, 'amap': amap}, open(BUILD / '_manifest.json', 'w'), indent=1)
    print('prepared', len(manifest), 'pages')


# ---------- prerender ----------
def serve(root, port):
    handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(root))
    class Quiet(handler.func):
        def log_message(self, *a):
            pass
    srv = http.server.ThreadingHTTPServer(('127.0.0.1', port), functools.partial(Quiet, directory=str(root)))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv


def prerender():
    from playwright.sync_api import sync_playwright
    man = json.load(open(BUILD / '_manifest.json'))
    srv = serve(BUILD, 8777)
    base = 'http://127.0.0.1:8777'
    errors = []
    with sync_playwright() as p:
        b = p.chromium.launch(executable_path=CFG.get('chrome', '/usr/bin/google-chrome'), args=['--no-sandbox'])
        for pg_info in man['pages']:
            ctx = b.new_context(viewport={'width': 1440, 'height': 900})
            ctx.route('**/*', lambda r: r.abort() if (not r.request.url.startswith(base) or r.request.resource_type in ('media', 'image', 'font')) else r.continue_())
            pg = ctx.new_page()
            pg.on('pageerror', lambda e, n=pg_info['name']: errors.append((n, str(e))))
            pg.goto(base + pg_info['url'], wait_until='domcontentloaded')
            pg.wait_for_function('window.__DC_DONE === true', timeout=15000)
            out = pg.evaluate("'<!doctype html>\\n' + document.documentElement.outerHTML")
            (BUILD / (pg_info['file'] + '.pre')).write_text(out)
            ctx.close()
        b.close()
    srv.shutdown()
    if errors:
        print('PAGE ERRORS:', errors[:10])
    print('prerendered', len(man['pages']))


# ---------- finalize ----------
def alt_group(name):
    m = re.fullmatch(r'(.+)-(FR|EN|NL)', name)
    return m.group(1)


def og_image(src_path, slug):
    from PIL import Image
    out = OUT / 'assets' / 'og' / f'{slug}.jpg'
    out.parent.mkdir(parents=True, exist_ok=True)
    if not Path(src_path).exists() and REUSE:
        # original not on this machine: the card made by the last build
        old = REUSE / 'assets' / 'og' / f'{slug}.jpg'
        if old.exists():
            shutil.copyfile(old, out)
            return f'/assets/og/{slug}.jpg'
        src_path = REUSE / 'assets' / 'og' / 'default.jpg'
    im = Image.open(src_path).convert('RGB')
    W, H = 1200, 630
    r = max(W / im.width, H / im.height)
    im = im.resize((round(im.width * r), round(im.height * r)), Image.LANCZOS)
    x, y = (im.width - W) // 2, (im.height - H) // 2
    im.crop((x, y, x + W, y + H)).save(out, 'JPEG', quality=84, optimize=True, progressive=True)
    return f'/assets/og/{slug}.jpg'


def seo_for(name, L):
    group = alt_group(name)
    if group == 'V3':
        d = SEO['home'][L]
        return d['title'], d['desc'], True
    if group.startswith('Categorie@'):
        d = SEO['cats'][group[len('Categorie@'):]][L]
        return d['title'], d['desc'], True
    if group == 'Legal':
        d = SEO['legal'][L]
        return d['title'], d['desc'], True
    if group == 'Page-404':
        d = SEO['404'][L]
        return d['title'], d['desc'], False
    code = group[len('Projet-'):]
    d = SEO['project'][code][L]
    return d['title'], d['desc'], True


def categories():
    """Category labels per language, and the first project of each category (its card is the category's card)."""
    labels, first = {}, {}
    for L in LANGS:
        js = (SRC / f'Categorie-{L.upper()}.dc.html').read_text()
        labels[L] = {c['id']: c['label'] for c in json.loads(re.search(r'const CATS = (\[.*?\]);', js).group(1))}
        if L == 'fr':
            for p in json.loads(re.search(r'const PROJ = (\[.*?\]);', js, re.S).group(1)):
                first.setdefault(p['cat'], re.fullmatch(r'Projet-(.+)-FR\.dc\.html', p['href']).group(1))
    return labels, first


CAT_LABEL, FIRST_OF_CAT = categories()


def finalize():
    man = json.load(open(BUILD / '_manifest.json'))
    if OUT.exists():
        shutil.rmtree(OUT)
    shutil.copytree(BUILD / 'assets', OUT / 'assets')
    for n in ('favicon.ico', 'favicon.svg', 'apple-touch-icon.png', 'icon-192.png', 'icon-512.png'):
        shutil.copyfile(BUILD / n, OUT / n)
    by_group = {}
    for pinfo in man['pages']:
        by_group.setdefault(alt_group(pinfo['name']), {})[pinfo['lang']] = pinfo['url']
    og_src = CFG['og_sources']
    sitemap = []
    lastmod = seo_extra.Lastmod()
    for pinfo in man['pages']:
        name, url, L = pinfo['name'], pinfo['url'], pinfo['lang']
        s = (BUILD / (pinfo['file'] + '.pre')).read_text()
        # drop the prerender switch; block templates go before the scripts
        s = s.replace('<script>window.__DC_PRERENDER=1</script>', '')
        # the © line carries the year of the build (the canvas keeps the year it was drawn in)
        s = seo_extra.copyright_year(s)
        tpls = re.findall(r'<template data-dc-b="\d+">.*?</template>', s, re.S)
        for t in tpls:
            s = s.replace(t, '', 1)
        i = s.index('<script type="text/x-dc"')
        s = s[:i] + '\n'.join(tpls) + '\n' + s[i:]
        title, desc, index = seo_for(name, L)
        group = alt_group(name)
        alts = by_group.get(group, {})
        # Bunny players: a picture + play button, the player loads on the first click
        s, videos = seo_extra.facades(s, L)
        # every picture states its size, so the page does not jump while pictures load
        s = add_dims(s)
        # phones and small columns load a smaller copy of each picture
        s = add_srcset(s, group)
        slug = (url.strip('/').replace('/', '-').replace('.html', '') or 'home')
        if group.startswith('Categorie@'):
            # a category: the card of its first project
            og = f'/assets/og/{L}-{SEG[L]}-{SLUG[FIRST_OF_CAT[group[len("Categorie@"):]]]}.jpg'
        else:
            src_img = og_src.get(group) or og_src['default']
            og = og_image(src_img, slug if group != 'Page-404' else 'default')
        head = [f'<meta name="description" content="{html.escape(desc)}">']
        if index:
            head.append('<meta name="robots" content="max-image-preview:large, max-snippet:-1, max-video-preview:-1">')
            head.append(f'<link rel="canonical" href="{SITE}{url}">')
            for l2 in LANGS:
                if l2 in alts:
                    head.append(f'<link rel="alternate" hreflang="{l2}" href="{SITE}{alts[l2]}">')
            if group == 'V3':
                # the home for every other language: the English one (the bare address redirects, so it can't be it)
                head.append(f'<link rel="alternate" hreflang="x-default" href="{SITE}/en/">')
        else:
            head.append('<meta name="robots" content="noindex">')
        loc = {'fr': 'fr_BE', 'en': 'en_GB', 'nl': 'nl_BE'}[L]
        head += [
            '<meta name="theme-color" content="#0A0A0B">',
            '<link rel="icon" href="/favicon.ico" sizes="32x32">',
            '<link rel="icon" href="/favicon.svg" type="image/svg+xml">',
            '<link rel="apple-touch-icon" href="/apple-touch-icon.png">',
            '<link rel="manifest" href="/site.webmanifest">',
            '<meta property="og:site_name" content="CHRLS Production">',
            '<meta property="og:type" content="website">',
            f'<meta property="og:locale" content="{loc}">',
            f'<meta property="og:title" content="{html.escape(title)}">',
            f'<meta property="og:description" content="{html.escape(desc)}">',
            f'<meta property="og:url" content="{SITE}{url}">',
            f'<meta property="og:image" content="{SITE}{og}">',
            '<meta property="og:image:width" content="1200">',
            '<meta property="og:image:height" content="630">',
            '<meta name="twitter:card" content="summary_large_image">',
        ]
        ld = jsonld(group, L, url, title, desc, og, by_group)
        if group.startswith('Projet-') and videos:
            sp = SEO['project'][group[len('Projet-'):]][L]
            vo = seo_extra.video_objects(videos, sp['name'], desc, url, sp.get('vkw', ''))
            if vo:
                ld = {'@context': 'https://schema.org', '@graph': [{k: v for k, v in ld.items() if k != '@context'}] + vo}
        if group.startswith('Categorie@'):
            # phones: the row of category tabs scrolls to show the page's own tab
            s = s.replace('</body>', '<script>(function(){try{var t=document.querySelector(".tabs .tab-on"),c=t&&t.closest(".tabs");'
                          'if(c&&c.scrollWidth>c.clientWidth)c.scrollLeft+=t.getBoundingClientRect().left-c.getBoundingClientRect().left-(c.clientWidth-t.offsetWidth)/2}catch(e){}})();</script>\n</body>', 1)
        if group == 'V3' and ld:
            fq = seo_extra.faq_page(s, url)
            if fq:
                ld['@graph'].append(fq)
        if ld:
            head.append('<script type="application/ld+json">' + json.dumps(ld, ensure_ascii=False) + '</script>')
        s = re.sub(r'<title>.*?</title>', f'<title>{html.escape(title)}</title>', s, count=1, flags=re.S)
        s = s.replace('<!--SEO-->', '\n'.join(head), 1)
        dst = OUT / pinfo['file']
        dst.parent.mkdir(parents=True, exist_ok=True)
        dst.write_text(s)
        if index:
            sitemap.append((url, alts, group == 'V3', lastmod.stamp(url, s)))
    write_sitemap(sitemap)
    lastmod.save()
    write_llms()
    (OUT / f'{seo_extra.INDEXNOW_KEY}.txt').write_text(seo_extra.INDEXNOW_KEY)
    (OUT / 'robots.txt').write_text(f'User-agent: *\nAllow: /\n\nSitemap: {SITE}/sitemap.xml\n')
    (OUT / 'site.webmanifest').write_text(json.dumps({
        'name': 'CHRLS Production', 'short_name': 'CHRLS', 'start_url': '/',
        'icons': [{'src': '/icon-192.png', 'sizes': '192x192', 'type': 'image/png'},
                  {'src': '/icon-512.png', 'sizes': '512x512', 'type': 'image/png'}],
        'theme_color': '#0A0A0B', 'background_color': '#0A0A0B', 'display': 'browser'}, indent=1))
    shutil.copyfile(HERE / '_redirects', OUT / '_redirects')
    shutil.copyfile(HERE / '_headers', OUT / '_headers')
    # Pages added by hand outside the canvas (free resources…): copied as they are
    if (HERE / 'extra').exists():
        shutil.copytree(HERE / 'extra', OUT, dirs_exist_ok=True)
        for f in (HERE / 'extra').rglob('*.html'):
            dst = OUT / f.relative_to(HERE / 'extra')
            dst.write_text(seo_extra.copyright_year(dst.read_text()))
    print('finalized', len(man['pages']), 'pages,', len(sitemap), 'in the sitemap')


def jsonld(group, L, url, title, desc, og, by_group):
    home = {'fr': 'Accueil', 'en': 'Home', 'nl': 'Home'}[L]
    plist = {'fr': 'Projets', 'en': 'Projects', 'nl': 'Projecten'}[L]
    if group == 'V3':
        return seo_extra.business_graph(L, url, desc, og)
    if group.startswith('Categorie@'):
        cid = group[len('Categorie@'):]
        items = [(home, f'/{L}/'), (CAT_LABEL[L][cid], url)]
    elif group.startswith('Projet-'):
        cid = SEO['project'][group[len('Projet-'):]][L]['cat']
        items = [(home, f'/{L}/'), (CAT_LABEL[L][cid], cat_url(L, cid)), (SEO['project'][group[len('Projet-'):]][L]['name'], url)]
    else:
        return None
    return {'@context': 'https://schema.org', '@type': 'BreadcrumbList', 'itemListElement': [
        {'@type': 'ListItem', 'position': i + 1, 'name': n, 'item': SITE + u} for i, (n, u) in enumerate(items)]}


_DIMS = {}


def add_dims(s):
    """Adds width/height (the WebP's own size) to <img> tags of the site's pictures that have none."""
    from PIL import Image

    def rep(m):
        tag = m.group(0)
        # only where the page's own style already sets the drawn size (width plus height auto / 100 %):
        # logos sized by max-width / max-height keep their natural behaviour
        if re.search(r'\swidth=', tag) or not re.search(r'style="[^"]*height:\s*(auto|100%)', tag):
            return tag
        src = m.group(1)
        if src not in _DIMS:
            f = OUT / src.lstrip('/')
            if not f.exists():
                return tag
            with Image.open(f) as im:
                _DIMS[src] = im.size
        w, h = _DIMS[src]
        end = 2 if tag.endswith('/>') else 1
        return tag[:-end].rstrip() + f' width="{w}" height="{h}"' + tag[-end:]
    return re.sub(r'<img\s[^>]*?src="(/assets/img/[^"]+)"[^>]*>', rep, s)


SIZES = {
    'tile': '(max-width: 600px) 92vw, (max-width: 1000px) 46vw, 31vw',        # projects page: 3 / 2 / 1 columns (page margins taken off)
    'ctile': '(max-width: 760px) 46vw, (max-width: 1100px) 32vw, 19vw',      # home: category cards, 5 / 3 / 2 columns
    'gallery': '(max-width: 640px) 92vw, (max-width: 960px) 46vw, 45vw',     # project photos (columns of about 280 px and more)
    'cover': '(max-width: 760px) 92vw, 60vw',
}


def add_srcset(s, group):
    """Adds srcset / sizes to the site's pictures that have smaller copies (-w720, -w1080)."""
    def rep(m):
        tag = m.group(0)
        if 'srcset=' in tag:
            return tag
        src = m.group(1)
        stem = src[:-len('.webp')]
        cands = [(f'{stem}-w{vw}.webp', vw) for vw in VARIANTS if (OUT / f'{stem}-w{vw}.webp'.lstrip('/')).exists()]
        if not cands or src not in _DIMS:
            return tag
        style = (re.search(r'style="([^"]*)"', tag) or [None, ''])[1]
        if 'inset: 0' in style:
            kind = 'ctile' if group == 'V3' else 'tile' if group.startswith('Categorie') else 'cover'
        elif 'width: 100%' in style and 'height: auto' in style:
            kind = 'gallery'
        else:
            return tag
        srcset = ', '.join(f'{u} {w}w' for u, w in cands + [(src, _DIMS[src][0])])
        end = 2 if tag.endswith('/>') else 1
        return tag[:-end].rstrip() + f' srcset="{srcset}" sizes="{SIZES[kind]}"' + tag[-end:]
    return re.sub(r'<img\s[^>]*?src="(/assets/img/[^"]+\.webp)"[^>]*>', rep, s)


def write_llms():
    """llms.txt: a plain summary of the site for AI assistants, projects grouped as on the site (French)."""
    cat_js = (SRC / 'Categorie-FR.dc.html').read_text()
    cats = [(c['id'], c['label'], cat_url('fr', c['id'])) for c in json.loads(re.search(r'const CATS = (\[.*?\]);', cat_js).group(1))]
    proj = json.loads(re.search(r'const PROJ = (\[.*?\]);', cat_js, re.S).group(1))
    items = []
    for p in proj:
        code = re.fullmatch(r'Projet-(.+)-FR\.dc\.html', p['href']).group(1)
        text = (SRC / p['href']).read_text()
        body = text[text.index('</helmet>'):text.index('</x-dc>')]
        body = re.sub(r'<(script|style|svg|template)[^>]*>.*?</\1>', '', body, flags=re.S)
        intro = ''
        for m in re.finditer(r'<p\b[^>]*>(.*?)</p>', body, re.S):
            t = html.unescape(re.sub(r'\s+', ' ', re.sub(r'<[^>]+>', '', m.group(1)))).strip()
            if len(t) > 60:
                intro = t
                break
        items.append((p['cat'], SEO['project'][code]['fr']['name'], page_url(f'Projet-{code}-FR'), intro or SEO['project'][code]['fr']['desc']))
    home = OUT / 'fr' / 'index.html'
    faq = seo_extra.faq_items(home.read_text()) if home.exists() else []
    (OUT / 'llms.txt').write_text(seo_extra.llms_txt(items, cats, faq))


def write_sitemap(entries):
    lines = ['<?xml version="1.0" encoding="UTF-8"?>',
             '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9" xmlns:xhtml="http://www.w3.org/1999/xhtml">']
    for url, alts, is_home, mod in entries:
        lines.append('  <url>')
        lines.append(f'    <loc>{SITE}{url}</loc>')
        lines.append(f'    <lastmod>{mod}</lastmod>')
        for l2 in LANGS:
            if l2 in alts:
                lines.append(f'    <xhtml:link rel="alternate" hreflang="{l2}" href="{SITE}{alts[l2]}"/>')
        if is_home:
            lines.append(f'    <xhtml:link rel="alternate" hreflang="x-default" href="{SITE}/en/"/>')
        lines.append('  </url>')
    lines.append('</urlset>')
    (OUT / 'sitemap.xml').write_text('\n'.join(lines) + '\n')


if __name__ == '__main__':
    steps = sys.argv[1:] or ['prepare', 'prerender', 'finalize']
    for st in steps:
        globals()[st]()
