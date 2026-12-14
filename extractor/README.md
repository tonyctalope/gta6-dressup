# SixNG, avec les ajouts de la garde-robe

La garde-robe lit le jeu avec [SixNG](https://github.com/holdmysocks/SixNG)
(GPLv3), version 0.49.0, plus quelques ajouts. Ils sont dans
`sixng-v0.49.0-dressup.patch`, sous la même licence que SixNG.

```sh
git clone https://github.com/holdmysocks/SixNG.git
cd SixNG
git checkout v0.49.0          # ec47169
git apply ../extractor/sixng-v0.49.0-dressup.patch
cargo build --release -p sixng-cli
# la version Windows (voir plus bas), depuis Linux :
rustup target add x86_64-pc-windows-gnu    # et le paquet mingw-w64-gcc
cargo build --release -p sixng-cli --target x86_64-pc-windows-gnu
```

Les binaires sont alors `SixNG/target/release/sixng` et
`SixNG/target/x86_64-pc-windows-gnu/release/sixng.exe`, les emplacements que
les scripts prennent par défaut (sinon : `"sixng"` et `"sixng_exe"` dans
`settings.json`).

## Pourquoi aussi la version Windows

Une partie des données n'est lisible qu'avec la table des matières de
l'archive, que SixNG ne sait ouvrir que dans sa version Windows x64 (avec
l'exécutable du jeu). Sous Linux, elle tourne sous Wine. `prepare.py` s'en
sert pour trois index, une seule fois :

| Index | Ce qu'il donne | Sans lui |
|---|---|---|
| `hair_links.json` | les fichiers de mèches de chaque coupe, barbe, sourcils | appariement deviné : près de la moitié des coupes prennent les mèches d'une autre |
| `hair_tables.json` | les dégradés de couleur des cheveux et des teintures | couleurs approchées, pas de teintures |
| `shops_v1.json` | prix, magasins, rayons, couleurs vendues | catalogue sans prix ; « obtenables en jeu » ne garde que ce que le personnage porte |

La version Linux relit ensuite ces fichiers.

## Ce que le patch ajoute

| Ajout | Pour quoi |
|---|---|
| `extract --all-variants` | Exporte un vêtement dans chacune de ses couleurs (`<sortie>/<vêtement>/vNNN/`) avec un `variants.json` qui décrit chaque couleur : article, étiquette de couleur, PNJ qui la portent, zones du corps cachées. |
| `SIXNG_VARIANTS_ONLY=1` | Avec `--all-variants` : écrit seulement les `variants.json`, sans rien exporter (sert à `aliases.py`). |
| `SIXNG_UNDER_SWAP="hair=<coupe>[:<jeu>[:<préréglage>]],beard=none,…"` | Pour `outfit --hair` : peint sur la tête le dessous (crâne rasé, implantation) de la coupe, de la barbe ou des sourcils demandés, au lieu de ceux de la tenue par défaut. `<jeu>` est le jeu de couches de l'article de garde-robe (étiquette `023e5a2f`), la clé sous laquelle le jeu range ce dessous ; `none` retire celui d'un emplacement. Sert à `grooms.py`. |
| `SIXNG_HAIR_COLOUR="hair=<jeu de couleurs>"` | Pour `outfit --hair` : teint les mèches de cet emplacement, et leur dessous peint, avec ce jeu de couleurs (une teinture du barbier) au lieu de celui de la tenue. Sert à `grooms.py`. |
| `shops` : `styling.layer_set` | Le jeu de couches de chaque article du barbier (voir `SIXNG_UNDER_SWAP`). |
| `SIXNG_DECORATIONS="<pièce>=<nom>+<nom>,…"` | Pour `outfit` : ajoute ces décorations (tatouages, en hexadécimal) à la pièce du corps nommée (`hand_mr1_000_nude_cull`, la tête…), en plus de celles de la tenue. Sert à `base.py` pour avoir tous les tatouages vendus. |
| `SIXNG_DECO_OVERLAYS=<dossier>` | Pour `outfit` : ne cuit pas les décorations dans la peau, qui garde sa texture et son jeu d'UV. Chaque décoration va seule dans `<dossier>/<nom>.png`, découpée à ce qu'elle couvre, dans la disposition où le jeu la cuit (haut du corps et jambes : second jeu d'UV), avec une couleur choisie pour que la poser par-dessus la peau nue (« source over » en sRGB) redonne la cuisson du jeu, quel que soit son mode de mélange. `index.jsonl` donne pour chacune la pièce, l'espace, la taille de la disposition et la découpe. Sert à `base.py` et `tattoos.py`. |
| `SIXNG_PRINT_BODY_SHAPE=1` | `outfit --look N` écrit `BODY_SHAPE=…`, la morphologie de la tenue (sert à `base.py`). |
| `SIXNG_DUMP_TIERB=<fichier>` | Débogage : vide les tables brutes des magasins. |
