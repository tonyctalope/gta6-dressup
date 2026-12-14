# Garde-robe GTA VI (3D)

Habiller Jason et Lucia en 3D avec ce qu'on peut obtenir dans le jeu :
vêtements dans toutes leurs couleurs, coupes de cheveux et teintures, barbes,
sourcils et cils du barbier, tatouages des salons, tenues portées dans
l'histoire. Avec le prix en magasin.

*A 3D dress-up viewer for GTA VI's Jason and Lucia. Everything is built
locally from your own copy of the game: this repository holds code only,
no model, texture or other game data.*

Le dépôt ne contient que du code. Les modèles, textures et catalogues sont
extraits de **ta** copie du jeu, sur ton disque, et n'en sortent pas : la page
n'écoute que sur 127.0.0.1. Ne publie pas le dossier de travail.

## Lancer

```sh
cd app && npm install      # three.js, une fois
app/serve.sh               # http://127.0.0.1:8766
```

- Gauche : personnage, catégories (vêtements, puis Barbier : coiffure, barbe,
  sourcils, cils, puis Tatouages : tête et cou, torse, dos, bras, jambes),
  tenue portée et son prix, les tenues du jeu, tes tenues enregistrées.
- Centre : le personnage. Glisser pour tourner, molette pour zoomer.
  Animations en haut, cadrages en bas.
- Droite : les articles de la catégorie. Clic sur le nom pour le mettre ou
  l'enlever, clic sur un aperçu pour la couleur (survol : grand aperçu, prix,
  qui le porte dans le jeu, sans nommer les personnages de l'histoire). Le
  point orange signale un article vendu.
- Façons de porter : un même article du magasin se porte parfois de
  plusieurs façons (chemise ouverte ou fermée, rentrée ou sortie, capuche
  relevée, casquette à l'envers…). Elles sont réunies sur une carte, avec un
  bouton par façon ; en changer garde la couleur quand elle existe.
- Pastilles de couleur : ne garder que les vêtements de cette couleur (le nom
  de couleur du jeu, sinon la teinte de l'aperçu). Menu de tri : par nom, par
  prix croissant ou décroissant, vendus d'abord.
- ↶ ↷ à côté de « Tenue » (ou Ctrl+Z, Ctrl+Y) : annuler, rétablir.
- Tatouages : une carte par emplacement (« Bas du dos »), un aperçu par
  tatouage ; clic pour le mettre ou l'enlever, on en porte autant qu'on veut.
  La caméra se place devant le tatouage mis. Ils restent sous les vêtements.
- « Obtenables en jeu seulement » (coché) cache ce que seuls des PNJ portent.
- L'adresse de la page contient la tenue : on peut la mettre en favori.

## Ce qu'il faut

- Le jeu, version Xbox Series (archives RPF9 : `packs.rpf`, `anim.rpf`…).
- [SixNG](https://github.com/holdmysocks/SixNG) 0.49.0 compilé avec le patch
  de `extractor/` (voir `extractor/README.md`), Rust pour le compiler ; sa
  version Windows aussi, et Wine sous Linux, pour les prix, les teintures et
  l'appariement exact des mèches.
- Python 3.11+, ImageMagick 7 (`magick`), Chromium (aperçus), Node.js + npm.
- De la place : environ 15 Go pour les données de l'appli, 2 Go de fichiers
  intermédiaires et d'index, 2 Go pour compiler SixNG.

Réglages : copier `settings.example.json` en `settings.json` et y mettre le
dossier du jeu (`game`). Le dossier de travail (`work`) est `./work` par
défaut. Les variables `GTA6_GAME`, `DRESSUP_WORK`, `SIXNG`, `SIXNG_EXE` et
`WINEPREFIX` priment.

## Construire les données

Dans `pipeline/`, dans l'ordre. Chaque étape reprend où elle s'est arrêtée.

```sh
python3 -I prepare.py   # index SixNG, mèches, couleurs, magasins, pièces de Jason et Lucia
python3 -I base.py      # corps, morphologie et animations de chaque personnage ; tatouages à part
python3 -I plan.py      # liste des vêtements par personnage
python3 -I export.py    # chaque vêtement dans chaque couleur (plusieurs heures ; --redo REGEX pour en refaire)
python3 -I aliases.py   # articles fusionnés : prix et magasins
python3 -I grooms.py    # coiffures et teintures, barbes, sourcils, cils (environ 10 min)
python3 -I tattoos.py   # tatouages : images, emplacement et nom (moins d'une minute)
python3 -I stores.py    # noms des boutiques, lus dans le jeu lancé (facultatif, 15 s)
python3 -I catalog.py   # catalogue lu par l'appli
python3 -I thumbs.py    # aperçu de chaque article (GPU ; --cpu si la carte est prise)
```

`stores.py` demande que le jeu tourne avec une partie de l'histoire chargée :
les fichiers du jeu ne disent pas quelle boutique vend quel stock, ce lien
n'existe qu'en mémoire une fois la carte chargée. Le script la lit sans y
toucher (`/proc/<pid>/mem`). Sans cette étape, l'appli dit « Vendu en
magasin » au lieu du nom de la boutique.

`prepare.py` lance la version Windows de SixNG (sous Wine sur Linux) pour
les trois index qu'elle seule peut lire : voir `extractor/README.md`. Le
fonctionnement de chaque étape est expliqué dans `docs/fonctionnement.html`.

## Ce que fait chaque partie

| Fichier | Rôle |
|---|---|
| `pipeline/settings.py` | chemins du jeu, de SixNG et du dossier de travail |
| `pipeline/export.py` | export des vêtements (GLB + textures WebP dédoublonnées ; un GLB de plus par vêtement quand des couleurs n'ont pas le même modèle) |
| `pipeline/prepare.py` | index SixNG dont dépendent les autres étapes |
| `pipeline/base.py` | corps nu, morphologie et animations de chaque personnage ; chaque tatouage dans sa propre image, pas dans la peau |
| `pipeline/grooms.py` | coupes et pilosité : mèches + dessous peint sur le crâne ; teintures du barbier (couleurs des mèches seules) |
| `pipeline/tattoos.py` | tatouages vendus ou portés : image découpée, partie du corps, emplacement nommé (« Avant-bras gauche ») et catégorie |
| `pipeline/stores.py` | nom anglais de la boutique de chaque stock, lu dans la mémoire du jeu lancé |
| `pipeline/names.py` | noms français générés depuis les noms internes |
| `pipeline/catalog.py` | catégories, emplacements, couleurs, tenues du jeu, valeurs par défaut |
| `app/js/viewer.js` | three.js : squelette commun, masques du corps, recouvrements, tête |
| `app/js/app.js` | interface |
| `app/js/thumbs.js` | rendu des aperçus (lancé par `thumbs.py`) |
| `app/tools/shot.mjs` | capture d'écran d'une page de l'appli (tests) |

## Ce qui est obtenable

- **Vêtements** : une couleur est obtenable si un magasin la vend ou si le
  personnage la porte dans une de ses tenues.
- **Coiffures** : vendues par un barbier, ou portées par le personnage.
  Chaque coupe existe dans les teintures que le barbier vend pour elle (le
  jeu ne vend pas de teinture à part : chaque article est une coupe dans une
  couleur).
- **Barbes, sourcils, cils** : proposés au barbier pour le corps du
  personnage. Les données ne leur donnent ni stock ni prix.
- **Tatouages** : vendus par un des deux types de salon de tatouage, ou
  portés par le personnage (Jason en a deux). Six décorations ont un prix
  mais aucun salon : quatre maquillages et deux marques de peau ; elles ne
  sont pas proposées.

## Limites connues

- Boutiques : environ 220 couleurs par personnage (et quelques coupes) sont
  vendues par un type de magasin sans qu'aucune boutique les ait en stock ;
  elles restent « Vendu en magasin ». Les lunettes des présentoirs présents
  presque partout sont « vendues dans la plupart des magasins ».

- Les noms sont générés depuis les noms internes ; le jeu ne nomme presque
  aucun article dans ses tables (deux articles du barbier sur 876 ont un vrai
  nom).
- Teintures : celles dont la couleur vient d'une texture sur les mèches
  (`Albedo_White`, trois articles vendus) ne sont pas proposées.
- Maquillage : le jeu n'en vend pas dans ses tables de magasins (les seuls
  maquillages trouvés sont ces quatre décorations sans salon).
- Les noms d'emplacement des tatouages sont déduits des os sous l'image ;
  une image posée à cheval sur deux zones prend le nom des deux.
- Un vêtement porté sous un autre est masqué là où il est recouvert ; le
  jeu utilise des versions amincies (`_cull_00`) qui ne sont pas exportées.
- Façons de porter : dans le jeu, chaque couleur achetée se porte de toutes
  les façons de l'article. L'export ne contient que les couleurs vues dans
  chaque façon ; une chemise vendue en 54 couleurs n'en a que quelques-unes
  ouverte. Les noms des façons viennent des mots des noms internes (`c`,
  `o`, `tu`, `un`, `hu`…) ; ceux des casquettes, bandanas, tours de cou et
  casques ont été lus sur les aperçus. Les versions sans mot pour les
  distinguer (`alt_00`, `ws03`) sont numérotées.
- Tatouages : les données des salons et des décorations ne donnent ni limite
  par zone ni superpositions interdites ; l'appli n'en impose donc pas. Une
  règle éventuelle serait dans les scripts du jeu, non étudiés.
- Rendu three.js standard : les couleurs sont justes, pas les shaders du jeu.
  Les voilages (tissu découpé dont l'alpha est autour de la moitié, que le
  jeu trame) sont dessinés en transparence, une seule couche visible comme
  avec le tramage du jeu ; le nœud d'un paréo paraît donc moins opaque que
  dans le jeu.
- Trois articles de la jupe tube n° 3 ont un préréglage de couleur gris neutre :
  leur couleur vient de l'article (couleur unie, sinon ligne de palette de
  teinte). Le noir vendu n'a ni l'une ni l'autre : il prend celle d'un autre
  article du même vêtement, même préréglage et même étiquette de couleur.
  Le marron porté par des PNJ, dans le même cas sans voisin, reste gris.
- `export.py` lit la couleur d'une ligne de palette avec l'exemple `palrows`
  de SixNG (`cargo build --release --example palrows`) ; sans lui, ces
  articles prennent la couleur d'un voisin.

## Licence

GPLv3 (voir `LICENSE`), comme [SixNG](https://github.com/holdmysocks/SixNG)
et le patch de `extractor/`. Les données du jeu n'appartiennent pas à ce
dépôt et n'y entrent pas.
