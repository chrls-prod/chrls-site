"""Search engines and AI assistants (SEO / GEO) — the extras build.py adds when it finalizes the site:

  facades()        Bunny players become a picture + play button; the player itself loads on the first click
                   (much lighter pages; the video then starts at once).
  video_objects()  structured data for each video (Google video results, AI answers); each video is named
                   with what it is and where it was filmed (« Kromatiek — captation multicaméra à Anvers (Clip 01) »).
  business_graph() richer business description for the home pages (services, area served, founder, networks).
  faq_page()       the home page's questions and answers, as written in the page (FAQPage).
  Lastmod          the date each page last changed, for the sitemap (only bumped when the page really changes).
  llms_txt()       a plain summary of the site for AI assistants (https://llmstxt.org).
  INDEXNOW_KEY     the IndexNow key (public by design): Bing and the other IndexNow engines are told
                   which pages changed after each publish (netlify/functions/deploy-succeeded.mjs).
"""
import datetime, hashlib, html, json, os, re
from pathlib import Path

HERE = Path(__file__).resolve().parent


def build_date():
    """The day the build is for (YYYY-MM-DD): BUILD_DATE if set (a build made the day before it goes live), else today.
    It gives the sitemap date of the pages that change and the year of the © line."""
    return os.environ.get('BUILD_DATE') or datetime.date.today().isoformat()


def copyright_year(text):
    """« © 2026 CHRLS Production » -> the year of the build, on every page."""
    return re.sub(r'© 20\d\d CHRLS Production', f'© {build_date()[:4]} CHRLS Production', text)
SITE = 'https://chrlsproduction.com'
LIB = '822183'
THUMB = 'https://vz-4afc2b74-393.b-cdn.net/{g}/thumbnail.jpg'
EMBED = f'https://iframe.mediadelivery.net/embed/{LIB}/{{g}}'
INDEXNOW_KEY = '45e58d813144566115dff70915123f32'
VIDEOS = json.load(open(HERE / 'videos.json'))   # guid -> [file name, upload date (UTC), ISO duration]

PLAY = {'fr': 'Lire la vidéo', 'en': 'Play the video', 'nl': 'Video afspelen'}

FACADE_CSS = (
    '.bv-fac{position:absolute;inset:0;width:100%;height:100%;margin:0;padding:0;border:0;background:#000;cursor:pointer;display:block;overflow:hidden}'
    '.bv-fac img{position:absolute;inset:0;width:100%;height:100%;object-fit:cover;display:block;transition:transform .7s cubic-bezier(.2,.8,.2,1)}'
    '.bv-fac:hover img{transform:scale(1.03)}'
    '.bv-pl{position:absolute;left:50%;top:50%;width:56px;height:56px;margin:-28px 0 0 -28px;border-radius:50%;background:rgba(140,140,140,.85);'
    'box-shadow:0 6px 24px rgba(0,0,0,.3);transition:transform .3s ease,background .3s ease}'
    '.bv-pl::after{content:"";position:absolute;left:22px;top:18px;border-style:solid;border-width:10px 0 10px 16px;border-color:transparent transparent transparent #fff}'
    '.bv-fac:hover .bv-pl{transform:scale(1.08);background:#8C8C8C}'
    '.bv-fac:focus-visible{outline:2px solid #fff;outline-offset:-4px}'
)
# Bunny's player will not lay out narrower than 200 px (Plyr min-width). In a narrower box (two videos side by
# side on a phone) it overflows: the picture sits off-centre, with a black strip on the left and its right edge cut.
# So in such a box the player keeps 200 px and is scaled down to fit the box exactly.
FACADE_JS = (
    "(function(){var M=200;"
    "function fit(f){var p=f.parentNode;if(!p)return;var c=getComputedStyle(p),w=parseFloat(c.width),h=parseFloat(c.height),s=f.style;"
    "if(w&&w<M){var k=w/M;s.width=M+'px';s.height=(h/k)+'px';s.transform='scale('+k+')';s.transformOrigin='0 0'}"
    "else{s.width=s.height=s.transform=s.transformOrigin=''}}"
    "document.addEventListener('click',function(e){var b=e.target&&e.target.closest?e.target.closest('.bv-fac'):null;if(!b)return;"
    "var f=document.createElement('iframe');f.src=b.getAttribute('data-src');f.title=b.getAttribute('data-title')||'';"
    "f.setAttribute('allow','accelerometer; gyroscope; autoplay; encrypted-media; picture-in-picture');f.setAttribute('allowfullscreen','');"
    "b.parentNode.replaceChild(f,b);fit(f);try{f.focus()}catch(x){}});"
    "var t;addEventListener('resize',function(){clearTimeout(t);t=setTimeout(function(){"
    "var l=document.querySelectorAll('.bv-box iframe');for(var i=0;i<l.length;i++)fit(l[i])},150)})})();"
)
IFRAME = re.compile(r'<iframe src="https://iframe\.mediadelivery\.net/embed/' + LIB + r'/([0-9a-f-]{36})\?[^"]*"([^>]*)></iframe>')


def facades(s, L):
    """Swaps each Bunny player for a lightweight picture + play button. Returns (page, [(guid, title)])."""
    found = []

    def rep(m):
        g, rest = m.group(1), m.group(2)
        t = re.search(r'\btitle="([^"]*)"', rest)
        title = html.unescape(t.group(1)) if t else ''
        found.append((g, title))
        src = EMBED.format(g=g) + '?autoplay=true&amp;loop=false&amp;muted=false&amp;preload=true&amp;responsive=true'
        label = html.escape(f'{PLAY[L]} : {title}' if L == 'fr' else f'{PLAY[L]}: {title}', quote=True) if title else PLAY[L]
        return (f'<button type="button" class="bv-fac" data-src="{src}" data-title="{html.escape(title, quote=True)}" aria-label="{label}">'
                f'<img src="{THUMB.format(g=g)}" alt="" loading="lazy" decoding="async"><span class="bv-pl" aria-hidden="true"></span></button>')

    s = IFRAME.sub(rep, s)
    if found:
        s = s.replace('</head>', f'<style>{FACADE_CSS}</style>\n</head>', 1)
        s = s.replace('</body>', f'<script>{FACADE_JS}</script>\n</body>', 1)
    return s, found


def video_objects(found, project, desc, url, kw=''):
    """schema.org VideoObject for each video of a project page (Google needs name, thumbnail and upload date).
    kw: what kind of video and where (seo.json « vkw »), added to each name."""
    out, seen = [], set()
    for g, title in found:
        if g in seen:
            continue
        seen.add(g)
        v = VIDEOS.get(g)
        if not v:
            print('  (no video details for', g, '— add it to videos.json)')
            continue
        base = f'{project} — {kw}' if kw else project
        name = base if not title or title.strip().lower() == project.strip().lower() else f'{base} ({title})'
        out.append({
            '@type': 'VideoObject', 'name': name, 'description': desc,
            'thumbnailUrl': [THUMB.format(g=g)], 'uploadDate': v[1] + '+00:00', 'duration': v[2],
            'embedUrl': EMBED.format(g=g), 'url': SITE + url,
            'creator': {'@id': SITE + '/#business'}, 'publisher': {'@id': SITE + '/#business'},
        })
    return out


SERVICES = {
    'fr': [('Aftermovies de festival', 'Le film souvenir d’un festival ou d’un événement, avec ses temps forts et son public.'),
           ('Captation multicaméra', 'Le live d’un DJ ou d’un artiste filmé à plusieurs caméras, monté et étalonné.'),
           ('Vidéos d’entreprise', 'Présentations, interviews et portraits d’équipe.'),
           ('Vidéos pour les réseaux sociaux', 'Formats courts et verticaux pour Instagram, TikTok et Facebook.'),
           ('Images de drone', 'Vues aériennes de lieux, d’événements, de chantiers et de paysages.'),
           ('Reportages photo', 'Sport automobile, événements, coulisses et lieux.')],
    'en': [('Festival aftermovies', 'The film that sums up a festival or an event, its highlights and its crowd.'),
           ('Multi-camera recording', 'A DJ or artist’s live set filmed with several cameras, edited and colour graded.'),
           ('Corporate videos', 'Presentations, interviews and team portraits.'),
           ('Social media videos', 'Short vertical formats for Instagram, TikTok and Facebook.'),
           ('Drone footage', 'Aerial views of venues, events, building sites and landscapes.'),
           ('Photo reportage', 'Motorsport, events, behind the scenes and venues.')],
    'nl': [('Aftermovies van festivals', 'De film die een festival of evenement samenvat, met de hoogtepunten en het publiek.'),
           ('Multicamera-opnames', 'De liveset van een dj of artiest, gefilmd met meerdere camera’s, gemonteerd en kleurgecorrigeerd.'),
           ('Bedrijfsvideo’s', 'Presentaties, interviews en teamportretten.'),
           ('Video’s voor sociale media', 'Korte verticale formaten voor Instagram, TikTok en Facebook.'),
           ('Dronebeelden', 'Luchtbeelden van locaties, evenementen, werven en landschappen.'),
           ('Fotoreportages', 'Motorsport, evenementen, achter de schermen en locaties.')],
}
SAME_AS = ['https://www.instagram.com/chrls.prod/', 'https://www.youtube.com/@CHRLS.PRODUCTION',
           'https://www.linkedin.com/in/dario-charles-692b383a6/',
           'https://www.facebook.com/61582064405156',                    # page Facebook « CHRLS PROD » (by id: survives a rename)
           'https://www.google.com/maps?cid=6111148595611115535']        # fiche Google CHRLS PRODUCTION
JOB = {'fr': 'Vidéaste et pilote de drone', 'en': 'Videographer and drone pilot', 'nl': 'Videograaf en dronepiloot'}
REGION = {'fr': 'Hainaut', 'en': 'Hainaut', 'nl': 'Henegouwen'}
COUNTRY = {'fr': 'Belgique', 'en': 'Belgium', 'nl': 'België'}
INLANG = {'fr': 'fr-BE', 'en': 'en', 'nl': 'nl-BE'}
SLOGAN = {'fr': 'Des images qui marquent, des vidéos qui font parler de vous.',
          'en': 'Images that leave a mark, videos that get people talking about you.',
          'nl': 'Beelden die bijblijven, video’s die mensen over u doen praten.'}


def business_graph(L, url, desc, og, slogan=None):
    """Home pages: the business, its services, area served and founder, plus the website itself."""
    biz = {
        '@type': 'ProfessionalService', '@id': SITE + '/#business', 'name': 'CHRLS Production',
        'alternateName': ['CHRLS Prod'],
        'url': SITE + url, 'image': SITE + og, 'logo': SITE + '/icon-512.png', 'description': desc,
        'slogan': slogan or SLOGAN[L], 'foundingDate': '2025-10',
        'founder': {'@type': 'Person', '@id': SITE + '/#founder', 'name': 'Dario Charles', 'jobTitle': JOB[L],
                    'sameAs': ['https://www.linkedin.com/in/dario-charles-692b383a6/']},
        'address': {'@type': 'PostalAddress', 'addressRegion': REGION[L], 'addressCountry': 'BE'},
        'areaServed': [{'@type': 'AdministrativeArea', 'name': REGION[L]}, {'@type': 'Country', 'name': COUNTRY[L]}],
        'knowsAbout': [n for n, _ in SERVICES[L]],
        'hasOfferCatalog': {'@type': 'OfferCatalog', 'name': {'fr': 'Services', 'en': 'Services', 'nl': 'Diensten'}[L],
                            'itemListElement': [{'@type': 'Offer', 'itemOffered': {'@type': 'Service', 'name': n, 'description': d}}
                                                for n, d in SERVICES[L]]},
        'sameAs': SAME_AS,
    }
    site = {'@type': 'WebSite', '@id': SITE + '/#website', 'name': 'CHRLS Production', 'alternateName': ['CHRLS'],
            'url': SITE + '/',
            'inLanguage': INLANG[L], 'publisher': {'@id': SITE + '/#business'}}
    return {'@context': 'https://schema.org', '@graph': [biz, site]}


FAQ_ITEM = re.compile(r'<details class="faq-item[^"]*">\s*<summary class="faq-q">(.*?)</summary>\s*<p class="faq-a"[^>]*>(.*?)</p>\s*</details>', re.S)


def _text(h):
    return html.unescape(re.sub(r'\s+', ' ', re.sub(r'<[^>]+>', '', h))).replace('\u00a0', ' ').strip()


def faq_items(page):
    """[(question, answer)] of the FAQ written in a built page."""
    return [(_text(q), _text(a)) for q, a in FAQ_ITEM.findall(page)]


def faq_page(page, url):
    """FAQPage for the questions and answers the page shows (the same words, so they always match)."""
    qa = faq_items(page)
    if not qa:
        return None
    return {'@type': 'FAQPage', '@id': SITE + url + '#faq', 'url': SITE + url + '#faq',
            'mainEntity': [{'@type': 'Question', 'name': q, 'acceptedAnswer': {'@type': 'Answer', 'text': a}} for q, a in qa]}


class Lastmod:
    """Remembers a fingerprint of every page; the sitemap date only changes when the page itself changes."""
    def __init__(self, path=HERE / 'lastmod.json'):
        self.path = path
        self.data = json.load(open(path)) if path.exists() else {}
        self.today = build_date()

    # Style and scripts are left out of the fingerprint: a design tweak is not new content for Google.
    # The footer too (© year, VAT number, address): it is the same on every page, and Google says a new
    # copyright year is not a significant update (https://developers.google.com/search/docs/crawling-indexing/sitemaps/build-sitemap).
    # Text, links, pictures and structured data (JSON-LD) still count.
    # Changing this pattern changes every fingerprint: migrate lastmod.json first (same dates, new fingerprints).
    NOISE = re.compile(r'<style\b[^>]*>.*?</style>|<script\b(?![^>]*application/ld\+json)[^>]*>.*?</script>|\sstyle="[^"]*"'
                       r'|<footer\b[^>]*>.*?</footer>', re.S | re.I)

    def stamp(self, url, text):
        h = hashlib.sha256(self.NOISE.sub('', text).encode()).hexdigest()[:16]
        old = self.data.get(url)
        if not old or old[0] != h:
            self.data[url] = [h, self.today]
        return self.data[url][1]

    def save(self):
        json.dump(self.data, open(self.path, 'w'), indent=1, sort_keys=True)


def llms_txt(projects, cats, faq=()):
    """projects: [(cat id, name, url, intro)] in site order; cats: [(id, label, url)] (French);
    faq: [(question, answer)] from the home page."""
    out = [
        '# CHRLS Production',
        '',
        '> Vidéaste et pilote de drone indépendant en Belgique. CHRLS Production réalise des aftermovies de festival, '
        'des captations multicaméra, des vidéos d’entreprise, des vidéos pour les réseaux sociaux, des images de drone '
        'et des reportages photo. Basé dans le Hainaut (Charleroi, Mons), il se déplace partout en Belgique et à l’étranger.',
        '',
        'Fondateur : Dario Charles. Site en français, en anglais et en néerlandais. '
        'Les demandes de devis passent par le formulaire de contact de la page d’accueil.',
        '',
        '## Pages principales',
        '',
        f'- [Accueil]({SITE}/fr/) : présentation, méthode, références, formulaire de contact et questions fréquentes',
        f'- [Contact]({SITE}/fr/#contact) : formulaire pour un devis ou une question',
        f'- Projets : une page par catégorie (liens ci-dessous)',
        f'- [Mentions légales et confidentialité]({SITE}/fr/mentions-legales/)',
        '',
        '## Services',
        '',
    ]
    out += [f'- {n} : {d}' for n, d in SERVICES['fr']]
    for cid, label, curl in cats:
        items = [p for p in projects if p[0] == cid]
        if not items:
            continue
        out += ['', f'## Projets — {label}', '', f'Page de la catégorie : {SITE}{curl}', '']
        out += [f'- [{name}]({SITE}{url}) : {intro}' for _, name, url, intro in items]
    if faq:
        out += ['', '## Questions fréquentes', '']
        for q, a in faq:
            out += [f'- {q} {a}']
    out += ['', '## Autres langues', '',
            f'- English: {SITE}/en/',
            f'- Nederlands: {SITE}/nl/',
            '', '## Réseaux', '']
    out += [f'- {u}' for u in SAME_AS]
    return '\n'.join(out) + '\n'
