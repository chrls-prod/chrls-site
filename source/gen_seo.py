# Builds seo.json: page titles and descriptions in FR / EN / NL (project ones from each page's own intro).
import html, json, re
from pathlib import Path
SRC = Path('/home/claude/site/project')
KW = {
  'music':       {'fr': 'vidéo de festival', 'en': 'festival video', 'nl': 'festivalvideo'},
  'multicam':    {'fr': 'captation multicaméra', 'en': 'multi-camera recording', 'nl': 'multicamera-opname'},
  'sports':      {'fr': 'vidéo sportive', 'en': 'sports video', 'nl': 'sportvideo'},
  'motorsports': {'fr': 'vidéo sport automobile', 'en': 'motorsport video', 'nl': 'motorsportvideo'},
  'build':       {'fr': 'vidéo drone bâtiment', 'en': 'construction drone video', 'nl': 'dronevideo bouw'},
  'realestate':  {'fr': 'vidéo immobilière', 'en': 'real estate video', 'nl': 'vastgoedvideo'},
  'hospitality': {'fr': 'vidéo gastronomie', 'en': 'food & venue video', 'nl': 'horecavideo'},
  'corporate':   {'fr': 'vidéo d’entreprise', 'en': 'corporate video', 'nl': 'bedrijfsvideo'},
  'other':       {'fr': 'réalisation vidéo', 'en': 'video production', 'nl': 'videoproductie'},
  'personal':    {'fr': 'projet vidéo personnel', 'en': 'personal video project', 'nl': 'persoonlijk videoproject'},
}
cat_js = (SRC / 'Categorie-FR.dc.html').read_text()
PROJ = json.loads(re.search(r'const PROJ = (\[.*?\]);', cat_js, re.S).group(1))
CAT = {re.match(r'Projet-(.+)-FR\.dc\.html', p['href']).group(1): p['cat'] for p in PROJ}

def intro(text):
    body = text[text.index('</helmet>'):text.index('</x-dc>')]
    body = re.sub(r'<(script|style|svg|template)[^>]*>.*?</\1>', '', body, flags=re.S)
    for m in re.finditer(r'<p\b[^>]*>(.*?)</p>', body, re.S):
        t = html.unescape(re.sub(r'\s+', ' ', re.sub(r'<[^>]+>', '', m.group(1)))).strip()
        if len(t) > 60:
            return t
    return ''

TAIL = {'fr': ' Une réalisation CHRLS Production, vidéaste et pilote de drone dans le Hainaut.',
        'en': ' A CHRLS Production film, videographer and drone pilot in Hainaut, Belgium.',
        'nl': ' Een productie van CHRLS Production, videograaf en dronepiloot in Henegouwen.'}

def sentences(t):
    out, start = [], 0
    for m in re.finditer(r'[.!?…]\s+', t):
        if re.search(r'(?:^|[\s.])[A-Z]\.$', t[:m.start() + 1]):
            continue  # R.G.C.H. is not the end of a sentence
        out.append(t[start:m.start() + 1].strip()); start = m.end()
    out.append(t[start:].strip())
    return [x for x in out if x]

def clip(t, n=155, L='fr'):
    sents = sentences(t)
    out = ''
    for s in sents:
        if len(out) + len(s) + (1 if out else 0) <= n:
            out = (out + ' ' + s).strip()
        else:
            break
    if not out:
        out = t[:n - 1].rsplit(' ', 1)[0].rstrip(',;:—-') + '…'
    if len(out) < 100 and len(out) + len(TAIL[L]) <= 165:
        out += TAIL[L]
    return out

seo = {
 'home': {
  'fr': {'title': 'Vidéaste & pilote de drone dans le Hainaut — CHRLS Production',
         'desc': 'Aftermovies, vidéos d’entreprise, captations multicaméra et images de drone : CHRLS Production filme vos projets dans le Hainaut et partout en Belgique.',
         'h1': 'CHRLS Production, vidéaste et pilote de drone en Belgique, dans le Hainaut',
         'zone': 'Basé dans le Hainaut (Charleroi, Mons), je me déplace partout en Belgique et à l’étranger.'},
  'en': {'title': 'Videographer & drone pilot in Hainaut, Belgium — CHRLS Production',
         'desc': 'Aftermovies, corporate videos, multi-camera recordings and drone footage: CHRLS Production films your projects in Hainaut and all over Belgium.',
         'h1': 'CHRLS Production, videographer and drone pilot in Hainaut, Belgium',
         'zone': 'Based in Hainaut (Charleroi, Mons), I work all over Belgium and abroad.'},
  'nl': {'title': 'Videograaf & dronepiloot in Henegouwen — CHRLS Production',
         'desc': 'Aftermovies, bedrijfsvideo’s, multicamera-opnames en dronebeelden: CHRLS Production filmt uw projecten in Henegouwen en in heel België.',
         'h1': 'CHRLS Production, videograaf en dronepiloot in Henegouwen, België',
         'zone': 'Vanuit Henegouwen (Charleroi, Bergen) werk ik in heel België en in het buitenland.'},
 },
 'projects': {
  'fr': {'title': 'Projets vidéo, drone & photo — CHRLS Production',
         'desc': 'Festivals, multicaméra, sport, sports mécaniques, immobilier, gastronomie, entreprises : les projets vidéo et drone de CHRLS Production en Belgique.'},
  'en': {'title': 'Video, drone & photo projects — CHRLS Production',
         'desc': 'Festivals, multi-camera, sport, motorsport, real estate, food and corporate: the video and drone projects of CHRLS Production in Belgium.'},
  'nl': {'title': 'Video-, drone- & fotoprojecten — CHRLS Production',
         'desc': 'Festivals, multicamera, sport, motorsport, vastgoed, horeca en bedrijven: de video- en droneprojecten van CHRLS Production in België.'},
 },
 'legal': {
  'fr': {'title': 'Mentions légales & confidentialité — CHRLS Production', 'desc': 'Mentions légales, données personnelles et cookies du site CHRLS Production.'},
  'en': {'title': 'Legal notice & privacy — CHRLS Production', 'desc': 'Legal notice, personal data and cookies of the CHRLS Production website.'},
  'nl': {'title': 'Wettelijke vermeldingen & privacy — CHRLS Production', 'desc': 'Wettelijke vermeldingen, persoonsgegevens en cookies van de website van CHRLS Production.'},
 },
 '404': {
  'fr': {'title': 'Page introuvable — CHRLS Production', 'desc': 'Cette page a été coupée au montage.'},
  'en': {'title': 'Page not found — CHRLS Production', 'desc': 'This page ended up on the cutting room floor.'},
  'nl': {'title': 'Pagina niet gevonden — CHRLS Production', 'desc': 'Deze pagina is weggeknipt bij de montage.'},
 },
 'project': {},
}
for code, cat in CAT.items():
    seo['project'][code] = {}
    for L in ('fr', 'en', 'nl'):
        t = (SRC / f'Projet-{code}-{L.upper()}.dc.html').read_text()
        name = html.unescape(re.search(r'<title>(.*?) — CHRLS Production</title>', t).group(1))
        seo['project'][code][L] = {'title': f'{name} — {KW[cat][L]} | CHRLS Production', 'desc': clip(intro(t), L=L), 'cat': cat, 'name': name}
json.dump(seo, open('/tmp/site_build/src/seo.json', 'w'), ensure_ascii=False, indent=1)
for code in list(CAT):
    for L in ('fr','en','nl'):
        d = seo['project'][code][L]
        if code in ('RGCH','MDA','ECL','RQ','PAS') or L=='fr': print(f"{code:6} {L} {len(d['title']):3d} {d['title']}\n            {len(d['desc']):3d} {d['desc']}")
