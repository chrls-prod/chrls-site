# chrls-site

Site de CHRLS Production (FR / EN / NL) : https://chrlsproduction.com
Hébergé sur Netlify. Chaque envoi sur la branche `main` est mis en ligne automatiquement.

## Ce qu'il y a ici

- `site/` : le site publié, déjà prêt. Les pages sont en HTML statique, lisibles sans JavaScript (bon pour Google).
  - `/fr/`, `/en/`, `/nl/` : accueil ; `/fr/projets/…`, `/en/projects/…`, `/nl/projecten/…` : projets ; mentions légales ; pages 404.
  - `assets/` : images (WebP), vidéo d'accueil, polices (hébergées ici, aucun appel à Google Fonts), script `dc-lite`.
  - `_redirects` : `/` ouvre la bonne langue (langue du navigateur, ou celle choisie sur le site : cookie `nf_lang`) ; `.be` et `www` renvoient vers chrlsproduction.com ; 404 dans la bonne langue.
  - `_headers` : en-têtes de sécurité et mise en cache des fichiers.
  - `sitemap.xml`, `robots.txt`, icônes.
- `netlify/functions/submission-created.mjs` : après chaque message du formulaire, l'envoie à Dario et envoie au visiteur une copie de son message (variables `SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASS` réglées dans Netlify).
- `netlify/functions/check-email.mjs` : vérifie qu'un domaine d'adresse e-mail peut recevoir des messages (formulaire).
- `netlify/functions/deploy-succeeded.mjs` : après chaque mise en ligne, signale à Bing (IndexNow) les pages modifiées ce jour-là (date `lastmod` du plan du site).
- `site/llms.txt` : résumé du site pour les assistants IA ; `site/<clé>.txt` : la clé IndexNow (publique).
- `source/` : de quoi reconstruire le site depuis les pages du canvas Claude Design.
  - `pages/*.dc.html` : les pages du canvas au moment de la mise en ligne.
  - `build.py` : prépare les pages (liens propres, images, formulaire, SEO), les fait rendre une fois par Chrome sans écran, puis écrit `site/`.
  - `dc-lite.js` : le petit moteur qui fait vivre les pages (menu, intro, formulaire, onglets de projets, easter eggs, effet élastique).
  - `seo.json` (généré par `gen_seo.py`) : titres et descriptions Google de chaque page dans les 3 langues.
  - `seo_extra.py` : lecteurs Bunny chargés au clic, données structurées (entreprise, services, vidéos), `llms.txt`, dates du plan du site.
  - `videos.json` : pour chaque vidéo Bunny, date d'envoi et durée (fiches vidéo Google) ; à compléter quand une vidéo est ajoutée (la page d'intégration Bunny les donne).
  - `img_names.json` / `img_alts.json` : noms de fichiers et textes alternatifs (FR / EN / NL) des photos.
  - `lastmod.json` : empreinte et date de dernière modification de chaque page (le plan du site ne change de date que si la page change).

## Modifier le site

- **Un texte** : le changer dans la page concernée de `site/`. Si le texte fait partie d'un bloc qui change d'état (formulaire, message de remerciement, liste des projets d'une catégorie), il existe aussi dans un `<template data-dc-b="…">` en bas de la même page : changer les deux.
- **Une vidéo** : l'envoyer sur Bunny Stream (bibliothèque 822183), ajouter l'iframe `https://iframe.mediadelivery.net/embed/822183/<id de la vidéo>?autoplay=false&loop=false&muted=false&preload=false&responsive=true` dans la page du canvas, ajouter la vidéo à `source/videos.json`, puis reconstruire (le build la transforme en image + bouton play et écrit sa fiche Google).
- **Gros changements** : les faire dans le canvas, puis relancer `source/build.py` et remplacer `site/`.

## Formulaire de contact

Netlify Forms (formulaire « contact »), avec filtre anti-spam et champ piège invisible. Les messages arrivent dans Netlify (Forms) et par e-mail via la notification réglée dans Netlify.
