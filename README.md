# chrls-site

Site de CHRLS Production (FR / EN / NL) : https://chrlsproduction.com
Hébergé sur Netlify. Chaque envoi sur la branche `main` est mis en ligne automatiquement.

## Ce qu'il y a ici

- `site/` : le site publié, déjà prêt. Les pages sont en HTML statique, lisibles sans JavaScript (bon pour Google).
  - `/fr/`, `/en/`, `/nl/` : accueil (avec la FAQ sous le formulaire) ; `/fr/projets/<catégorie>/` (`/en/projects/…`, `/nl/projecten/…`) : une page par catégorie (Musique, Multicaméra…) ; `/fr/projets/<projet>/` : projets ; mentions légales ; pages 404.
  - `assets/` : images (WebP), vidéo d'accueil, polices (hébergées ici, aucun appel à Google Fonts), script `dc-lite`.
  - `_redirects` : `/` ouvre la bonne langue (langue du navigateur, ou celle choisie sur le site : cookie `nf_lang` ; français et néerlandais → leur accueil, anglais et autres langues courantes → anglais ; sans langue, comme Google, → accueil français en 301, pour que Google indexe chaque accueil à sa propre adresse) ; `.be` et `www` renvoient vers chrlsproduction.com ; l'ancienne liste `/fr/projets/` ouvre la première catégorie (un ancien lien `#catégorie` est renvoyé vers la page de sa catégorie) ; 404 dans la bonne langue.
  - `_headers` : en-têtes de sécurité et mise en cache des fichiers.
  - `sitemap.xml`, `robots.txt`, icônes.
- `netlify/functions/submission-created.mjs` : après chaque message du formulaire, l'envoie à Dario et envoie au visiteur une copie de son message (variables `SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASS` réglées dans Netlify).
- `netlify/functions/check-email.mjs` : vérifie qu'un domaine d'adresse e-mail peut recevoir des messages (formulaire).
- `netlify/functions/deploy-succeeded.mjs` : après chaque mise en ligne, signale à Bing (IndexNow) les pages modifiées ce jour-là (date `lastmod` du plan du site).
- `site/llms.txt` : résumé du site pour les assistants IA ; `site/<clé>.txt` : la clé IndexNow (publique).
- `source/extra/` : pages ajoutées à la main, hors canvas (ex. la ressource gratuite `/fr/ressources/recap-2026/`, non indexée, liens courts `/recap` et `/fusion`). `build.py` les recopie telles quelles dans `site/` : les modifier aux deux endroits.
- `source/` : de quoi reconstruire le site depuis les pages du canvas Claude Design.
  - `pages/*.dc.html` : les pages du canvas au moment de la mise en ligne.
  - `build.py` : prépare les pages (liens propres, images, formulaire, SEO), les fait rendre une fois par Chrome sans écran, puis écrit `site/`. La page Projets du canvas (`Categorie-XX`) est rendue une fois par catégorie. Réglages dans `config.json` (modèle : `config.example.json`).
  - `blob_outputs.json` : le fichier du site que chaque image du canvas est devenue. Avec `reuse_dir` (une copie de `site/`) dans `config.json`, le site se reconstruit sans les fichiers d'origine : les images déjà converties sont reprises telles quelles.
  - `dc-lite.js` : le petit moteur qui fait vivre les pages (menu, intro, formulaire, onglets de projets, easter eggs, effet élastique).
  - `seo.json` (généré par `gen_seo.py`) : titres et descriptions Google de chaque page dans les 3 langues (pages catégories et villes de tournage dans les titres des projets : voir `gen_seo.py`).
  - `seo_extra.py` : lecteurs Bunny chargés au clic, données structurées (entreprise, services, vidéos nommées avec leur type et leur lieu, FAQ reprise telle qu'écrite sur la page), `llms.txt`, dates du plan du site.
  - `videos.json` : pour chaque vidéo Bunny, date d'envoi et durée (fiches vidéo Google) ; à compléter quand une vidéo est ajoutée (la page d'intégration Bunny les donne).
  - `img_names.json` / `img_alts.json` : noms de fichiers et textes alternatifs (FR / EN / NL) des photos.
  - `lastmod.json` : empreinte et date de dernière modification de chaque page (le plan du site ne change de date que si la page change). Le style, les scripts et le pied de page (©, TVA, adresse) ne comptent pas : un nouveau © n'est pas une mise à jour importante pour Google. Changer cette règle change toutes les empreintes : migrer `lastmod.json` avant (mêmes dates, nouvelles empreintes).
  - Année du © : celle du build. `BUILD_DATE=AAAA-MM-JJ` (variable d'environnement) construit pour un autre jour, par exemple la veille d'une mise en ligne programmée : il donne l'année du © et la date des pages qui changent. `python3 build.py finalize` seul suffit tant que les rendus de Chrome (`*.pre` dans `work_dir`) sont à jour.

## Modifier le site

- **Un texte** : le changer dans la page concernée de `site/`. Si le texte fait partie d'un bloc qui change d'état (formulaire, message de remerciement, liste des projets d'une catégorie), il existe aussi dans un `<template data-dc-b="…">` en bas de la même page : changer les deux.
- **Une vidéo** : l'envoyer sur Bunny Stream (bibliothèque 822183), ajouter l'iframe `https://iframe.mediadelivery.net/embed/822183/<id de la vidéo>?autoplay=false&loop=false&muted=false&preload=false&responsive=true` dans la page du canvas, ajouter la vidéo à `source/videos.json`, puis reconstruire (le build la transforme en image + bouton play et écrit sa fiche Google).
- **Gros changements** : les faire dans le canvas, puis relancer `source/build.py` et remplacer `site/`.

## Formulaire de contact

Netlify Forms (formulaire « contact »), avec filtre anti-spam et champ piège invisible. Les messages arrivent dans Netlify (Forms) et par e-mail via la notification réglée dans Netlify.
