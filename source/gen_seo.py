# Builds seo.json: page titles and descriptions in FR / EN / NL (project ones from each page's own intro).
#   python3 gen_seo.py      (reads pages/*.dc.html, writes seo.json next to this file)
import html, json, re
from pathlib import Path
HERE = Path(__file__).resolve().parent
SRC = HERE / 'pages'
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
# Project titles naming the town of the shoot (validated with Dario, 15 Dec 2026). Projects not listed keep
# their category's words (no town for Boulangerie Louise, SBG, Mona Ilsa, BIV Team; 12h de Spa, WEC, RCF
# and Ronquières already say where they are).
TITLE_KW = {
  'MC-KRO': {'fr': 'captation multicaméra à Anvers', 'en': 'multi-camera recording in Antwerp', 'nl': 'multicamera-opname in Antwerpen'},
  'MC-PAS': {'fr': 'captation multicaméra à Charleroi', 'en': 'multi-camera recording in Charleroi', 'nl': 'multicamera-opname in Charleroi'},
  'RGCH':   {'fr': 'vidéo de golf près de Mons', 'en': 'golf video near Mons', 'nl': 'golfvideo bij Bergen'},
  'SSS':    {'fr': 'vidéo de festival à Thuin', 'en': 'festival video in Thuin', 'nl': 'festivalvideo in Thuin'},
  'EN':     {'fr': 'vidéo de festival à Mons', 'en': 'festival video in Mons', 'nl': 'festivalvideo in Bergen'},
  'MC-STV': {'fr': 'captation multicaméra à Mons', 'en': 'multi-camera recording in Mons', 'nl': 'multicamera-opname in Bergen'},
  'MDA':    {'fr': 'vidéo gastronomie à Mons', 'en': 'food & venue video in Mons', 'nl': 'horecavideo in Bergen'},
  'CSB':    {'fr': 'vidéo sportive à Gerpinnes', 'en': 'sports video in Gerpinnes', 'nl': 'sportvideo in Gerpinnes'},
  'SER':    {'fr': 'vidéo d’un salon de tatouage à Ciney', 'en': 'tattoo studio video in Ciney', 'nl': 'video van een tattooshop in Ciney'},
  'DUC':    {'fr': 'vidéo moto au circuit de Mettet', 'en': 'motorcycle video at the Mettet circuit', 'nl': 'motorvideo op het circuit van Mettet'},
  'CAM':    {'fr': 'vidéo immobilière à Villers-Perwin', 'en': 'real estate video in Villers-Perwin', 'nl': 'vastgoedvideo in Villers-Perwin'},
  'KIM':    {'fr': 'vidéos immobilières à Charleroi et Thuin', 'en': 'real estate videos in Charleroi and Thuin', 'nl': 'vastgoedvideo’s in Charleroi en Thuin'},
  'LV':     {'fr': 'vidéo d’un salon de beauté à Walcourt', 'en': 'beauty salon video in Walcourt', 'nl': 'video van een schoonheidssalon in Walcourt'},
  'ELX':    {'fr': 'vidéo gastronomie à Genval', 'en': 'food & venue video in Genval', 'nl': 'horecavideo in Genval'},
}
# video names for Google: the project's words, plus the country where no town is named (not for personal projects)
IN_BE = {'fr': ' en Belgique', 'en': ' in Belgium', 'nl': ' in België'}

# One page per category of projects: titles worded like a search, descriptions naming the projects
CATS_SEO = {
 'music': {
  'fr': ('Vidéos de festival et aftermovies en Belgique', 'Aftermovies et vidéos de festivals de musique : Ronquières Festival, Energy, Scène sur Sambre. Vidéaste et pilote de drone dans le Hainaut, en Belgique.'),
  'en': ('Festival videos and aftermovies in Belgium', 'Aftermovies and music festival videos: Ronquières Festival, Energy, Scène sur Sambre. Videographer and drone pilot based in Hainaut, Belgium.'),
  'nl': ('Festivalvideo’s en aftermovies in België', 'Aftermovies en video’s van muziekfestivals: Ronquières Festival, Energy, Scène sur Sambre. Videograaf en dronepiloot uit Henegouwen, België.')},
 'multicam': {
  'fr': ('Captation multicaméra de DJ sets et concerts', 'Des DJ sets filmés à plusieurs caméras, montés et étalonnés : STV, Kromatiek, PASSSHØK. Captation multicaméra en Belgique par CHRLS Production.'),
  'en': ('Multi-camera recording of DJ sets and concerts', 'DJ sets filmed with several cameras, edited and colour graded: STV, Kromatiek, PASSSHØK. Multi-camera recording in Belgium by CHRLS Production.'),
  'nl': ('Multicamera-opnames van dj-sets en concerten', 'Dj-sets gefilmd met meerdere camera’s, gemonteerd en kleurgecorrigeerd: STV, Kromatiek, PASSSHØK. Multicamera-opnames in België door CHRLS Production.')},
 'sports': {
  'fr': ('Vidéo sportive pour clubs et événements', 'Clubs, terrains et événements sportifs filmés au sol et au drone : Rugby Club Frameries, Centre Sportif du Bertransart, Royal Golf Club du Hainaut.'),
  'en': ('Sports videos for clubs and events', 'Clubs, grounds and sports events filmed on the ground and from the air: Rugby Club Frameries, Centre Sportif du Bertransart, Royal Golf Club du Hainaut.'),
  'nl': ('Sportvideo’s voor clubs en evenementen', 'Clubs, terreinen en sportevenementen gefilmd vanaf de grond en vanuit de lucht: Rugby Club Frameries, Centre Sportif du Bertransart, Royal Golf Club du Hainaut.')},
 'motorsports': {
  'fr': ('Vidéo et photo de sport automobile et moto', 'Endurance à Spa-Francorchamps (WEC, 12h de Spa) et Ducati Days à Mettet : les vidéos et photos de sports mécaniques de CHRLS Production.'),
  'en': ('Motorsport video and photography', 'Endurance racing at Spa-Francorchamps (WEC, Spa 12 Hours) and Ducati Days in Mettet: motorsport videos and photos by CHRLS Production.'),
  'nl': ('Motorsportvideo en -fotografie', 'Endurance op Spa-Francorchamps (WEC, 12 Uur van Spa) en Ducati Days in Mettet: motorsportvideo’s en -foto’s door CHRLS Production.')},
 'build': {
  'fr': ('Vidéo drone : bâtiment, terrassement et jardins', 'Chantiers, terrassement, parcs et jardins filmés au sol et au drone pour SBG Concept et Natur’Arbor. Des vidéos pour les entreprises du bâtiment en Belgique.'),
  'en': ('Drone video for construction and landscaping', 'Building sites, earthworks, parks and gardens filmed on the ground and by drone for SBG Concept and Natur’Arbor. Videos for construction companies in Belgium.'),
  'nl': ('Dronevideo voor bouw en buitenaanleg', 'Werven, grondwerken, parken en tuinen gefilmd vanaf de grond en met de drone voor SBG Concept en Natur’Arbor. Video’s voor bouwbedrijven in België.')},
 'realestate': {
  'fr': ('Vidéo immobilière et drone dans le Hainaut', 'Des visites vidéo de biens à vendre ou à louer, au sol et au drone, pour Kimmo et Camimax : vidéos immobilières pour les réseaux sociaux dans le Hainaut.'),
  'en': ('Real estate video and drone in Hainaut', 'Video tours of properties for sale or rent, on the ground and by drone, for Kimmo and Camimax: real estate videos for social media in Hainaut, Belgium.'),
  'nl': ('Vastgoedvideo en drone in Henegouwen', 'Videorondleidingen van panden te koop of te huur, vanaf de grond en met de drone, voor Kimmo en Camimax: vastgoedvideo’s voor sociale media in Henegouwen.')},
 'hospitality': {
  'fr': ('Vidéo pour restaurants, domaines et réceptions', 'Restaurant, boulangerie, domaine viticole, décoration de mariage : des vidéos qui donnent envie, pour L’élixir des sens, le Domaine Mont des Anges et d’autres.'),
  'en': ('Videos for restaurants, wineries and events', 'A restaurant, a bakery, a wine estate, wedding decoration: mouth-watering videos for L’élixir des sens, Domaine Mont des Anges and more.'),
  'nl': ('Video’s voor restaurants, wijndomeinen en recepties', 'Een restaurant, een bakkerij, een wijndomein, huwelijksdecoratie: video’s die zin geven, voor L’élixir des sens, Domaine Mont des Anges en meer.')},
 'corporate': {
  'fr': ('Vidéo d’entreprise et interviews en Belgique', 'Interviews, portraits d’équipe et vidéos pour les réseaux sociaux : les vidéos d’entreprise de CHRLS Production, comme pour BIV Team.'),
  'en': ('Corporate videos and interviews in Belgium', 'Interviews, team portraits and social media videos: the corporate work of CHRLS Production, as for BIV Team.'),
  'nl': ('Bedrijfsvideo’s en interviews in België', 'Interviews, teamportretten en video’s voor sociale media: het bedrijfswerk van CHRLS Production, zoals voor BIV Team.')},
 'other': {
  'fr': ('Vidéos pour commerces et indépendants', 'Salon de tatouage, salon de beauté : des vidéos courtes et soignées pour les commerces et les indépendants, comme La Serre et LV Atelier.'),
  'en': ('Videos for shops and independent businesses', 'A tattoo studio, a beauty salon: short, polished videos for shops and independent businesses, such as La Serre and LV Atelier.'),
  'nl': ('Video’s voor winkels en zelfstandigen', 'Een tattooshop, een schoonheidssalon: korte, verzorgde video’s voor winkels en zelfstandigen, zoals La Serre en LV Atelier.')},
 'personal': {
  'fr': ('Projets personnels : éclipse, montagne et moto', 'Une éclipse, une randonnée sur le plateau d’Emparis et la moto : les projets personnels de CHRLS Production, vidéaste et pilote de drone.'),
  'en': ('Personal projects: eclipse, mountains and motorcycle', 'An eclipse, a hike on the Emparis plateau and motorcycle rides: the personal projects of CHRLS Production, videographer and drone pilot.'),
  'nl': ('Persoonlijke projecten: zonsverduistering, bergen en motor', 'Een zonsverduistering, een trektocht op het plateau van Emparis en motorritten: de persoonlijke projecten van CHRLS Production, videograaf en dronepiloot.')},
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
 'cats': {cid: {L: {'title': f'{t} | CHRLS Production', 'desc': d} for L, (t, d) in v.items()} for cid, v in CATS_SEO.items()},
}
for code, cat in CAT.items():
    seo['project'][code] = {}
    for L in ('fr', 'en', 'nl'):
        t = (SRC / f'Projet-{code}-{L.upper()}.dc.html').read_text()
        name = html.unescape(re.search(r'<title>(.*?) — CHRLS Production</title>', t).group(1))
        kw = TITLE_KW.get(code, KW[cat])[L]
        vkw = kw if code in TITLE_KW or cat == 'personal' else kw + IN_BE[L]
        seo['project'][code][L] = {'title': f'{name} — {kw} | CHRLS Production', 'desc': clip(intro(t), L=L), 'cat': cat, 'name': name, 'vkw': vkw}
json.dump(seo, open(HERE / 'seo.json', 'w'), ensure_ascii=False, indent=1)
for code in list(CAT):
    for L in ('fr','en','nl'):
        d = seo['project'][code][L]
        if code in ('RGCH','MDA','ECL','RQ','PAS') or L=='fr': print(f"{code:6} {L} {len(d['title']):3d} {d['title']}\n            {len(d['desc']):3d} {d['desc']}")
