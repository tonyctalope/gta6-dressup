import re

TYPES = [
    ('tshirt', 'top', 'T-shirt'), ('tanktop', 'top', 'Débardeur'), ('shirt', 'top', 'Chemise'),
    ('sweatshirt', 'top', 'Sweat'), ('hoodie', 'top', 'Sweat à capuche'), ('basetops', 'top', 'Haut de base'),
    ('bodice', 'top', 'Bustier'), ('vestnolapel', 'outer', 'Gilet de costume'),
    ('jacket', 'outer', 'Veste'), ('gilet', 'outer', 'Gilet'),
    ('pants', 'bottom', 'Pantalon'), ('shorts', 'bottom', 'Short'), ('skirt', 'bottom', 'Jupe'),
    ('basebottoms', 'bottom', 'Bas de base'),
    ('dress', 'full', 'Robe'), ('fullbody', 'full', 'Combinaison'), ('swimsuit', 'full', 'Maillot une pièce'),
    ('bodysuit', 'full', 'Body'), ('costume', 'full', 'Costume'), ('capehero', 'misc', 'Cape de super-héros'),
    ('lingerie', 'underwear', 'Lingerie'), ('undies', 'underwear', 'Culotte'), ('bra', 'underwear', 'Soutien-gorge'),
    ('tapepasties', 'underwear', 'Cache-tétons'),
    ('boots', 'shoes', 'Bottes'), ('shoes', 'shoes', 'Chaussures'), ('socks', 'shoes', 'Chaussettes'),
    ('hat', 'hats', 'Chapeau'), ('helmet', 'hats', 'Casque'), ('camerahelmet', 'hats', 'Casque caméra'),
    ('fittedshowercap', 'hats', 'Bonnet de douche'),
    ('shades', 'eyes', 'Lunettes de soleil'), ('specs', 'eyes', 'Lunettes'), ('goggles', 'eyes', 'Lunettes de protection'),
    ('masks', 'face', 'Masque'), ('wrap', 'face', 'Foulard'), ('bandana', 'face', 'Bandana'),
    ('necklace', 'jewellery', 'Collier'), ('bracelet', 'jewellery', 'Bracelet'), ('rings', 'jewellery', 'Bagues'),
    ('piercing', 'jewellery', 'Piercing'), ('piercings', 'jewellery', 'Boucles d’oreilles'), ('anklets', 'jewellery', 'Bracelet de cheville'),
    ('bodychains', 'jewellery', 'Chaîne de corps'),
    ('watch', 'watches', 'Montre'),
    ('bag', 'bags', 'Sac'), ('backpack', 'bags', 'Sac à dos'), ('belt', 'bags', 'Ceinture'),
    ('holsters', 'bags', 'Holster'), ('gunstraps', 'bags', 'Sangle d’arme'),
    ('gloves', 'gloves', 'Gants'),
    ('armor', 'misc', 'Protection'), ('apron', 'misc', 'Tablier'), ('towel', 'misc', 'Serviette'),
    ('headphones', 'misc', 'Écouteurs'), ('tagname', 'misc', 'Badge'), ('medicaldressing', 'misc', 'Pansement'),
    ('neckwear', 'misc', 'Cravate'), ('lights', 'misc', 'Lampe'),
]

QUAL = {
    'crewneck': 'col rond', 'vneck': 'col V', 'scoop': 'col échancré', 'henley': 'tunisien', 'polo': 'polo',
    'raglan': 'raglan', 'crop': 'court', 'cropped': 'court', 'offshoulder': 'épaules dénudées', 'sports': 'de sport',
    'scrubs': 'médical', 'casual': 'décontracté', 'blouse': 'blouse', 'cuban': 'cubaine', 'dress': 'habillé',
    'duty': 'd’uniforme', 'tactical': 'tactique', 'pullover': 'enfilable', 'zip': 'zippé', 'turtleneck': 'col roulé',
    'zipneck': 'col zippé', 'crew': 'col rond', 'tights': 'moulant', 'baseball': 'teddy', 'biker': 'motard',
    'blazer': 'blazer', 'blouson': 'blouson', 'bomber': 'bomber', 'cardigan': 'cardigan', 'chore': 'de travail',
    'coaching': 'coach', 'denim': 'en jean', 'field': 'de terrain', 'fur': 'fourrure', 'harrington': 'Harrington',
    'racer': 'racer', 'robe': 'peignoir', 'shacket': 'surchemise', 'suit': 'de costume', 'track': 'de survêtement',
    'hivis': 'haute visibilité', 'cargo': 'cargo', 'chinos': 'chino', 'leggings': 'legging', 'jeans': 'jean',
    'work': 'de travail', 'board': 'de surf', 'hotpants': 'mini-short', 'swim': 'de bain', 'boho': 'bohème',
    'pencil': 'crayon', 'tube': 'tube', 'cocktail': 'de cocktail', 'hospital': 'd’hôpital', 'jumpsuit': 'combinaison',
    'mini': 'mini', 'playsuit': 'combishort', 'sun': 'd’été', 'tunic': 'tunique', 'boilersuit': 'de travail',
    'flightsuit': 'de vol', 'overalls': 'salopette', 'romper': 'combishort', 'scuba': 'de plongée', 'sport': 'de sport',
    'halter': 'dos nu', 'plunge': 'décolleté', 'teddy': 'body', 'animal': 'd’animal', 'bondage': 'cuir',
    'boxers': 'boxer', 'briefs': 'slip', 'gstring': 'string', 'swimming': 'de bain', 'tanga': 'tanga', 'thong': 'string',
    'balcony': 'balconnet', 'bikini': 'de bikini', 'bustier': 'bustier', 'fullcup': 'emboîtant', 'strapless': 'bandeau',
    'triangle': 'triangle', 'ankle': 'bottines', 'chelsea': 'Chelsea', 'combat': 'de combat', 'cowboy': 'de cow-boy',
    'hiking': 'de randonnée', 'kneehigh': 'hautes', 'logger': 'de bûcheron', 'long': 'longues', 'motorcross': 'de motocross',
    'boat': 'bateau', 'brogues': 'richelieu', 'canvas': 'en toile', 'clogs': 'sabots', 'courts': 'escarpins',
    'derby': 'derby', 'flipflops': 'tongs', 'flippers': 'palmes', 'loafers': 'mocassins', 'moccasin': 'mocassins souples',
    'monk': 'à boucle', 'novelty': 'fantaisie', 'oxford': 'oxford', 'sandals': 'sandales', 'slippers': 'chaussons',
    'sneakers': 'baskets', 'beanie': 'bonnet', 'boater': 'canotier', 'bucket': 'bob', 'campaign': 'de campagne',
    'caparmy': 'casquette militaire', 'capcasual': 'casquette', 'fedora': 'fedora', 'flatcap': 'casquette plate',
    'tophat': 'haut-de-forme', 'uniform': 'd’uniforme', 'visor': 'visière', 'cycle': 'de vélo', 'football': 'de football',
    'motor': 'de moto', 'safety': 'de chantier', 'aviators': 'aviateur', 'butterfly': 'papillon', 'cateye': 'œil de chat',
    'rectangle': 'rectangulaires', 'round': 'rondes', 'shield': 'écran', 'square': 'carrées', 'wrap': 'enveloppantes',
    'tech': 'tech', 'diving': 'de plongée', 'dust': 'anti-poussière', 'masquerade': 'de bal masqué', 'respirator': 'respiratoire',
    'surgical': 'chirurgical', 'balaclava': 'cagoule', 'neckgaiter': 'tour de cou', 'headband': 'bandeau', 'pirate': 'pirate',
    'bead': 'de perles', 'chain': 'chaîne', 'custom': 'personnalisé', 'multi': 'multiple', 'pendant': 'pendentif',
    'riviere': 'rivière', 'bangle': 'jonc', 'beaded': 'de perles', 'disposable': 'jetable', 'prison': 'de prison',
    'woven': 'tressé', 'assort': 'assorties', 'signet': 'chevalière', 'jeweled': 'bijou', 'smart': 'connectée',
    'crowex': 'Crowex', 'medici': 'Medici', 'novak': 'Novak', 'blancgiroux': 'Blanc Giroux', 'sling': 'bandoulière',
    'tank': 'réservoir', 'strapbackpack': 'à dos', 'strapcanvas': 'en toile', 'straptote': 'cabas',
    'attachmentfannypack': 'banane', 'attachmentharness': 'harnais', 'attachmentmilitary': 'militaire',
    'attachmentnovelty': 'fantaisie', 'attachmentpolice': 'de police', 'legtactical': 'de cuisse',
    'chemical': 'chimiques', 'bib': 'à bavette', 'waist': 'de taille', 'neck': 'de cou', 'shower': 'de bain',
    'inner': 'intra-auriculaires', 'over': 'casque audio', 'armmotorcross': 'de bras motocross', 'armswat': 'de bras SWAT',
    'legfootball': 'de jambe football', 'legswat': 'de jambe SWAT', 'loadoutswat': 'équipement SWAT',
    'torsobase': 'gilet de base', 'torsolaw': 'gilet pare-balles police', 'torsomilitary': 'gilet militaire',
    'torsomotorcross': 'plastron motocross', 'torsoswat': 'gilet SWAT', 'scrubs_': 'médical', 'dangle': 'pendants',
    'drop': 'gouttes', 'bar': 'barre', 'bandana': 'bandana', 'corset': 'corset', 'bodysuit': 'body', 'hoop': 'anneaux', 'stud': 'clous', 'compression': 'de compression', 'tie': '',
}

PIERCING = {'brow': 'sourcil', 'earlobe': 'lobe', 'lip': 'lèvre', 'nose': 'nez', 'upear': 'haut de l’oreille'}


FEM = {'Chemise', 'Veste', 'Jupe', 'Robe', 'Combinaison', 'Ceinture', 'Montre', 'Cravate', 'Serviette',
       'Protection', 'Lampe', 'Culotte', 'Chaîne de corps', 'Sangle d’arme', 'Cape de super-héros', 'Lingerie'}
FEM_PL = {'Bottes', 'Chaussures', 'Chaussettes', 'Lunettes', 'Lunettes de soleil', 'Lunettes de protection', 'Bagues', 'Boucles d’oreilles',
          'Baskets', 'Sandales', 'Tongs', 'Palmes'}
MASC_PL = {'Gants', 'Écouteurs', 'Mocassins'}
IRREG = {'médical': ('médicale', 'médicaux', 'médicales')}
AGREE = {'court', 'moulant', 'rond'}


def agree(base, adj):
    fem, pl = base in FEM or base in FEM_PL, base in FEM_PL or base in MASC_PL
    if ' ' in adj or '’' in adj or not (fem or pl):
        return adj
    if pl and adj in ('tactique', 'jetable', 'militaire', 'multiple'):
        return adj + 's'
    if adj in IRREG:
        f, mp, fp = IRREG[adj]
        return fp if fem and pl else f if fem else mp
    if adj.endswith('é') or adj in AGREE:
        return adj + ('e' if fem else '') + ('s' if pl else '')
    return adj


RENAME = {
    'Bagues chevalière': 'Chevalière', 'Bandana bandeau': 'Bandana en bandeau', 'Bottes bottines': 'Bottines',
    'Boucles d’oreilles anneaux': 'Créoles', 'Boucles d’oreilles clous': 'Puces d’oreilles',
    'Boucles d’oreilles pendants': 'Pendants d’oreilles', 'Bracelet de cheville de prison': 'Bracelet électronique',
    'Bustier bustier': 'Bustier', 'Bustier corset': 'Corset', 'Chaîne de corps bijou': 'Chaîne de corps',
    'Chemise blouse': 'Blouse', 'Combinaison body': 'Body', 'Combinaison combishort': 'Combishort',
    'Combinaison salopette': 'Salopette', 'Robe combinaison': 'Combinaison', 'Robe combishort': 'Combishort',
    'Robe blouson': 'Robe blousante', 'Robe mini': 'Mini-robe', 'Costume cuir': 'Costume en cuir',
    'Culotte de bain': 'Bas de maillot', 'Culotte string': 'String', 'Culotte tanga': 'Tanga',
    'Foulard bandana': 'Bandana','Foulard cagoule': 'Cagoule', 'Foulard tour de cou': 'Tour de cou',
    'Lingerie body': 'Body en dentelle', 'Pantalon court': 'Pantacourt', 'Pantalon jean': 'Jean',
    'Pantalon legging': 'Legging', 'Pantalon chino': 'Chino', 'Short mini-short': 'Mini-short', 'Short jean': 'Short en jean',
    'Protection de bras SWAT': 'Protège-bras SWAT', 'Protection de bras motocross': 'Protège-bras motocross',
    'Protection de jambe SWAT': 'Protège-jambes SWAT', 'Protection de jambe football': 'Protège-jambes de football',
    'Protection gilet SWAT': 'Gilet pare-balles SWAT', 'Protection gilet de base': 'Gilet pare-balles',
    'Protection gilet militaire': 'Gilet pare-balles militaire', 'Protection gilet pare-balles police': 'Gilet pare-balles police',
    'Protection plastron motocross': 'Plastron motocross', 'Protection équipement SWAT': 'Équipement SWAT',
    'Sac à dos bandoulière': 'Sac bandoulière', 'Sac à dos réservoir': 'Sac d’hydratation',
    'Soutien-gorge de bikini': 'Haut de bikini', 'T-shirt polo': 'Polo', 'T-shirt médical': 'Haut médical',
    'T-shirt tunisien': 'T-shirt col tunisien', 'Veste peignoir': 'Peignoir', 'Veste cardigan': 'Cardigan',
    'Veste blazer': 'Blazer', 'Veste bomber': 'Bomber', 'Veste blouson': 'Blouson', 'Veste teddy': 'Teddy',
    'Veste surchemise': 'Surchemise', 'Veste fourrure': 'Veste en fourrure', 'Écouteurs casque audio': 'Casque audio',
    'Bagues multiple': 'Bagues multiples', 'Boucles d’oreilles multiple': 'Boucles d’oreilles multiples',
    'Bracelet multiple': 'Bracelet multiple', 'Lunettes de chantier': 'Lunettes de sécurité',
    'Lunettes de soleil de chantier': 'Lunettes de sécurité teintées', 'Haut de base col rond': 'Sous-pull col rond',
    'Haut de base de sport': 'Haut de compression', 'Haut de base moulant': 'Haut moulant',
    'Bas de base de sport': 'Collant de sport', 'Bas de base moulant': 'Collant moulant',
}


def word_of(drawable, fit):
    return drawable.split('_' + fit + '_')[0].split('_')[-1]


def describe(drawable, fit):
    w = word_of(drawable, fit)
    rest = drawable.split('_' + fit + '_', 1)[1] if ('_' + fit + '_') in drawable else ''
    num = (re.match(r'(\d{3})', rest) or [None, None])[1]
    best = max((t for t in TYPES if w.startswith(t[0])), key=lambda t: len(t[0]), default=None)
    if not best:
        return 'misc', w, num
    pre, cat, base = best
    q = w[len(pre):]
    if pre == 'piercing':
        q2 = q.removeprefix('inv')
        part = next((v for k, v in PIERCING.items() if q2.startswith(k)), '')
        mid = re.sub(r'(hoop|stud|bar|multi)$', '', q2)[len(next((k for k in PIERCING if q2.startswith(k)), '')):]
        side = ' gauche' if mid.startswith('lt') else (' droit' if mid.startswith('rt') else '')
        kind = next((QUAL[k] for k in ('hoop', 'stud', 'bar', 'multi', 'dangle', 'drop') if q2.endswith(k) and k in QUAL), '')
        label = ' '.join(x for x in [base, part and f'({part}{side})', kind] if x)
    elif q in QUAL:
        label = f'{base} {agree(base, QUAL[q])}'.strip()
    elif pre in ('bag', 'belt') and ('strap' + q in QUAL or q in QUAL):
        label = f'{base} {QUAL.get(q) or QUAL.get("strap" + q)}'
    else:
        label = base if not q else f'{base} {q}'
    if pre == 'shoes' and q in ('sneakers', 'sandals', 'flipflops', 'loafers', 'moccasin', 'slippers', 'clogs', 'courts', 'brogues', 'flippers'):
        label = QUAL[q].capitalize()
    if pre == 'hat' and q in ('beanie', 'bucket', 'capcasual', 'caparmy', 'flatcap', 'visor', 'fedora', 'boater', 'tophat'):
        label = QUAL[q].capitalize()
    if pre == 'undies' and q in ('boxers', 'briefs'):
        label = QUAL[q].capitalize()
    label = RENAME.get(label, label)
    if drawable.startswith('player_story000_'):
        label += ' (perso)'
    if drawable.startswith('cs_'):
        who = drawable.split('_')[1].capitalize()
        label += f' ({who})'
    return cat, label, num


CATEGORIES = [
    ('top', 'Hauts'), ('outer', 'Vestes'), ('bottom', 'Bas'), ('full', 'Tenues'), ('shoes', 'Chaussures'),
    ('underwear', 'Sous-vêtements'), ('hats', 'Chapeaux'), ('eyes', 'Lunettes'), ('face', 'Masques'),
    ('jewellery', 'Bijoux'), ('watches', 'Montres'), ('bags', 'Sacs & ceintures'), ('gloves', 'Gants'),
    ('misc', 'Divers'),
]

COLOUR_FR = {
    'black': 'noir', 'white': 'blanc', 'grey': 'gris', 'gray': 'gris', 'blue': 'bleu', 'navy': 'marine', 'red': 'rouge',
    'green': 'vert', 'yellow': 'jaune', 'orange': 'orange', 'pink': 'rose', 'purple': 'violet', 'brown': 'marron',
    'beige': 'beige', 'khaki': 'kaki', 'olive': 'olive', 'cream': 'crème', 'tan': 'fauve', 'teal': 'bleu canard',
    'gold': 'doré', 'silver': 'argenté', 'multi': 'multicolore', 'camo': 'camouflage',
}


ONE_PER_CAT = {'top', 'outer', 'bottom', 'full', 'hats', 'eyes', 'face', 'gloves', 'watches'}

LAYER_SLOT = {'basetops': 'base-top', 'tshirt': 'tee', 'tanktop': 'tee', 'shirt': 'shirt',
              'sweatshirt': 'sweat', 'hoodie': 'sweat', 'basebottoms': 'base-bottom'}
RANK = {'bra': 0, 'lingerie': 0, 'undies': 0, 'base-top': 1, 'base-bottom': 1, 'tee': 2, 'top': 2, 'bottom': 2,
        'shirt': 3, 'sweat': 4, 'full': 4, 'outer': 5}
OPEN_FULL = re.compile(r'overalls|boilersuit|flightsuit')


def blocks_of(drawable, fit):
    if describe(drawable, fit)[0] != 'full':
        return []
    if OPEN_FULL.search(word_of(drawable, fit)):
        return ['bottom', 'sweat']
    return ['bottom', 'sweat', 'tee', 'shirt']


def slot_of(drawable, fit):
    cat, _, _ = describe(drawable, fit)
    w = word_of(drawable, fit)
    best = max((t for t in TYPES if w.startswith(t[0])), key=lambda t: len(t[0]), default=None)
    pre = best[0] if best else w
    if pre in LAYER_SLOT and cat in ('top', 'bottom'):
        return LAYER_SLOT[pre]
    if cat in ONE_PER_CAT:
        return cat
    if cat == 'shoes':
        return 'socks' if pre == 'socks' else 'shoes'
    if cat == 'underwear':
        return 'bra' if pre in ('bra', 'tapepasties') else ('lingerie' if pre == 'lingerie' else 'undies')
    if pre == 'piercing':
        q = re.sub(r'(hoop|stud|bar|multi)$', '', w[len(pre):].removeprefix('inv'))
        return 'piercing-' + q
    if pre == 'armor':
        q = w[len(pre):]
        return 'armor-' + next((k for k in ('arm', 'leg', 'torso', 'loadout') if q.startswith(k)), q)
    return pre


BODY = re.compile(r'^(hair|brows|lashes|beard|nails)|^(head|eyes|teeth|hand|feet)$')


# Ways of wearing one garment. The game keeps them as states of one wardrobe item (a shop item
# bought once), each state its own drawable; the names differ by these words:
# shirtcasual_mr1_017_regular_c_oc_tu_short_full / _h_oc_un_ / _o_oc_un_ (closed, half open, open).
STYLE_WORDS = {
    'c': 'fermé', 'h': 'entrouvert', 'o': 'ouvert',
    'cc': 'col fermé', 'oc': 'col ouvert',
    'hd': 'capuche baissée', 'hu': 'capuche relevée',
    'tu': 'rentré', 'ht': 'à moitié rentré', 'ft': 'rentré devant', 'un': 'sorti', 'tied': 'noué',
    'long': 'manches longues', 'mid': 'manches mi-longues', 'short': 'manches courtes',
    'roll': 'manches retroussées', 'non': 'sans manches', 'holsterright': 'étui à droite',
    'slim': 'ajusté', 'regular': 'coupe normale', 'loose': 'ample', 'disheveled': 'débraillé',
}
LEG_WORDS = {'long': 'bas déroulés', 'mid': 'bas retroussés'}
# wsNN have no meaning of their own: per garment, read from the pictures
WORN_WAYS = {
    'hatcap': {'ws00': 'visière devant', 'ws01': 'visière derrière'},
    'wrapbandana': {'ws00': 'sur le visage', 'ws01': 'autour du cou'},
    'wrapneckgaiter': {'ws00': 'remonté', 'ws01': 'baissé'},
    'helmetmotor': {'ws00': 'sans écran', 'ws01': 'avec écran'},
}
STYLE_ORDER = list(STYLE_WORDS) + ['ws00', 'ws01', 'ws02', 'ws03']
NOUN_FIRST = {'col', 'capuche', 'manches', 'bas', 'visière', 'étui', 'sans', 'avec', 'sur', 'autour'}
AGREEING = {'fermé', 'entrouvert', 'ouvert', 'rentré', 'sorti', 'noué', 'ajusté', 'débraillé', 'remonté', 'baissé'}


def style_words(drawable, fit):
    """The words after the number: ['regular', 'c', 'oc', 'tu', 'short', 'full']."""
    rest = drawable.split('_' + fit + '_', 1)[1] if ('_' + fit + '_') in drawable else ''
    return rest.split('_')[1:]


def _style_text(words, drawable, fit):
    cat = describe(drawable, fit)[0]
    w = word_of(drawable, fit)
    best = max((t for t in TYPES if w.startswith(t[0])), key=lambda t: len(t[0]), default=None)
    base = best[2] if best else ''
    fem, pl = base in FEM or base in FEM_PL, base in FEM_PL or base in MASC_PL
    ways = next((v for k, v in WORN_WAYS.items() if w.startswith(k)), {})
    parts = []
    for x in words:
        s = ways.get(x) or (LEG_WORDS.get(x) if cat == 'bottom' else None) or STYLE_WORDS.get(x)
        if not s:
            continue
        if s.split(' ')[0] not in NOUN_FIRST:  # « col fermé » stays as it is
            s = ' '.join(t + ('e' if fem else '') + ('s' if pl else '') if t in AGREEING else t for t in s.split(' '))
        if s not in parts:
            parts.append(s)
    return ', '.join(parts)


def worn_way(drawable, fit):
    """How a garment alone in its group is worn, when its name says it (a bandana on the face)."""
    w = word_of(drawable, fit)
    ways = next((v for k, v in WORN_WAYS.items() if w.startswith(k)), {})
    return next((ways[x] for x in style_words(drawable, fit) if x in ways), None)


def styles(ids, fit):
    """Style names of the drawables of one garment (same word and number), in display order:
    the words that differ between them; alternative meshes with no such word (alt_00, ws03)
    are numbered."""
    words = {d: style_words(d, fit) for d in ids}
    common = set.intersection(*(set(t) for t in words.values()))
    own = {d: [x for x in t if x not in common] for d, t in words.items()}
    rank = lambda d: ('alt' in own[d], [STYLE_ORDER.index(x) if x in STYLE_ORDER else 99 for x in own[d]], d)
    order = sorted(ids, key=rank)
    text = {d: _style_text(own[d], d, fit) for d in ids}
    out = {}
    for d in order:
        same = [e for e in order if text[e] == text[d]]
        n = f'version {same.index(d) + 1}' if len(same) > 1 else ''
        out[d] = ', '.join(x for x in (text[d], n) if x) or 'standard'
    return out


# Colour families of the colour filter: the game's colour tag, else the swatch's hue.
FAMILY = {'black': 'noir', 'grey': 'gris', 'gray': 'gris', 'silver': 'argenté', 'white': 'blanc',
          'cream': 'beige', 'beige': 'beige', 'khaki': 'beige', 'brown': 'marron', 'red': 'rouge',
          'pink': 'rose', 'orange': 'orange', 'yellow': 'jaune', 'gold': 'doré', 'green': 'vert',
          'olive': 'vert', 'blue': 'bleu', 'navy': 'bleu', 'teal': 'bleu', 'purple': 'violet'}


def colour_family(tag, sw):
    if tag in FAMILY:
        return FAMILY[tag]
    if not sw:
        return None
    import colorsys
    r, g, b = (int(sw[0][i:i + 2], 16) / 255 for i in (1, 3, 5))
    h, l, s = colorsys.rgb_to_hls(r, g, b)
    h *= 360
    if l < 0.16:
        return 'noir'
    if l > 0.9 or s < 0.14 or (l < 0.3 and s < 0.25):
        return 'blanc' if l > 0.8 else 'gris'
    if h < 15 or h >= 345:
        return 'rose' if l > 0.7 else 'marron' if l < 0.3 else 'rouge'
    if h < 45:
        return 'beige' if l > 0.62 or (s < 0.35 and l > 0.45) else 'marron' if l < 0.45 else 'orange'
    if h < 70:
        return 'beige' if s < 0.4 else 'jaune' if l > 0.4 else 'vert'
    if h < 185:  # a teal leans green on the thumbnails
        return 'vert'
    if h < 255:
        return 'bleu'
    if h < 290:
        return 'violet'
    return 'rose'
