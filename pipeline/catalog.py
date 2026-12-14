import concurrent.futures as cf
import functools
import json
import os
import re
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import export
import names
import tattoos

WORK = export.WORK
RAW = export.RAW
DATA = export.DATA
SIXNG = export.SIXNG

CHARS = {
    'jason': {
        'label': 'Jason', 'model': 'player_story000_01', 'fit': 'mr1', 'body': 'male',
        'clips': [
            ('gameplay@locomotion@male_character@jason@normal@standing@idle_var@stance_neutral/idle_var01', 'Attente'),
            ('gameplay@locomotion@male_character@jason@normal@standing@idle_waiting@stance_neutral/var_a', 'Attente 2'),
            ('gameplay@locomotion@male_character@jason@normal@standing@idle_var@stance_neutral/idle_var03', 'Attente 3'),
            ('gameplay@locomotion@male_character@raul@normal@standing@walk@stance_neutral/move', 'Marche'),
        ],
        'underwear': ['^undiesboxers_'],
    },
    'lucia': {
        'label': 'Lucia', 'model': 'player_story000_00', 'fit': 'fr1', 'body': 'female',
        'clips': [
            ('gameplay@locomotion@female_character@lucia@normal@standing@idle_scanning@stance_neutral/var_01', 'Attente'),
            ('gameplay@locomotion@female_character@lucia@normal@standing@idle_fidget@stance_neutral/var_02', 'Attente 2'),
            ('gameplay@locomotion@female_character@lucia@normal@standing@idle_scanning@stance_neutral/var_06', 'Attente 3'),
            ('gameplay@locomotion@female_character@kat@normal@standing@walk@stance_neutral/move', 'Marche'),
        ],
        'underwear': ['^undiesbriefs_', '^brafullcup_'],
    },
}


def glb_with_webp(src, dst, char):
    js, rest = export.read_glb(src)
    src_dir = Path(src).parent
    mats = export.material_textures(js)
    slot_of = {}
    for slots in mats:
        for s, uri in slots.items():
            slot_of.setdefault(uri, s)
    for img in js.get('images', []):
        uri = img.get('uri')
        if not uri:
            continue
        p = (src_dir / uri).resolve()
        if p.exists():
            h = export.convert(p, slot_of.get(uri, 'b'))
            img['uri'] = f'../tex/{h}.webp'
    for m in js.get('materials', []):
        m.pop('extras', None)
    export.write_glb(dst, js, rest)


def histogram(tex_hash):
    p = DATA / 'tex' / f'{tex_hash}.webp'
    r = subprocess.run(['magick', str(p), '-resize', '48x48!', '-alpha', 'off', '-fuzz', '4%', '-transparent', 'black',
                        '-colors', '4', '-format', '%c', 'histogram:info:'], capture_output=True, text=True)
    out = []
    for line in r.stdout.splitlines():
        m = re.match(r'\s*(\d+):\s*\(([^)]*)\)', line)
        if not m:
            continue
        v = [float(x) for x in m[2].split(',')]
        if len(v) >= 4 and v[3] < 128:
            continue
        out.append((int(m[1]), tuple(int(round(x)) for x in v[:3])))
    tot = sum(n for n, _ in out)
    if not tot:
        return [(1.0, (17, 17, 17))]
    return [(n / tot, c) for n, c in out]


def see_through(tex_hash):
    """True for a voile: most of the picture's covered texels (alpha above 6 %) are
    neither clear nor solid (alpha 15 to 85 %). A cut-out fabric uses its alpha as
    coverage, which the game dithers: about one half on a sheer skirt."""
    p = DATA / 'tex' / f'{tex_hash}.webp'
    r = subprocess.run(['magick', str(p), '-alpha', 'extract', '-resize', '64x64!', '-depth', '8', 'gray:-'],
                       capture_output=True)
    covered = [a for a in r.stdout if a > 15]
    return bool(covered) and sum(38 <= a <= 217 for a in covered) > len(covered) / 2


def triangles_per_material(glb):
    js, _ = export.read_glb(glb)
    w = {}
    for mesh in js.get('meshes', []):
        for pr in mesh['primitives']:
            if 'indices' in pr:
                w[pr.get('material', 0)] = w.get(pr.get('material', 0), 0) + js['accessors'][pr['indices']]['count'] // 3
    return w


def swatch(tex, weights, hist):
    tot = sum(weights.get(i, 0) for i, t in enumerate(tex) if t.get('b')) or 1
    acc = []
    for i, t in enumerate(tex):
        if not t.get('b') or t['b'] not in hist:
            continue
        share = weights.get(i, 0) / tot if weights else 1 / len(tex)
        for f, c in hist[t['b']]:
            for a in acc:
                if sum((x - y) ** 2 for x, y in zip(a[1], c)) < 28 ** 2:
                    a[0] += f * share
                    break
            else:
                acc.append([f * share, c])
    acc.sort(key=lambda a: -a[0])
    keep = [a for a in acc if a[0] >= 0.12][:3] or acc[:1]
    return ['#%02x%02x%02x' % tuple(a[1]) for a in keep]


def look_outfits(model):
    r = subprocess.run([str(SIXNG), 'ped-look', model], env=export.ENV, capture_output=True, text=True)
    return json.loads(r.stdout)['look']['outfits']


def variant_for(item, wardrobe_item):
    for v in item['variants']:
        if wardrobe_item and wardrobe_item in (v.get('items') or [v.get('item')]):
            return v['k']
    return item['variants'][0]['k']


@functools.cache
def shop_names():
    """Shop item id -> where it is sold: {'shops': [shop]} or {'most': True}, a shop
    being {'name'} plus 'every' (all the shops of that name) or 'oneOf' (one of
    them, unknown). stores.py names the stores; without it, nothing: the app
    says "en magasin"."""
    p = WORK / 'index' / 'store_names.json'
    if not p.exists():
        return {}
    named = json.loads(p.read_text())['stores']
    cat = json.load(open(WORK / 'index' / 'shops_v1.json'))
    stores = [named.get('%08x' % (s['hash'] & 0xffffffff)) for s in cat['stores']]
    out = {}
    for it in cat['items']:
        found = [stores[i] for i in it.get('stores') or [] if stores[i]]
        if any(x['generic'] for x in found):
            out[it['id']] = {'most': True}
        elif found:
            out[it['id']] = {'shops': [x for st in found for x in st['shops']]}
    return out


def sold_at(ids):
    """The shops selling any of these shop items, for a variant."""
    shops = shop_names()
    found = [shops[i] for i in ids if i in shops]
    if any(x.get('most') for x in found):
        return {'most': True}
    seen = {json.dumps(x, sort_keys=True): x for f in found for x in f['shops']}
    return {'shops': list(seen.values())} if seen else {}


def barber_items():
    """(drawable, colour set) -> the barber's shop items for it."""
    cat = json.load(open(WORK / 'index' / 'shops_v1.json'))
    out = {}
    for it in cat['items']:
        if it.get('kind') == 'barbershop' and it.get('drawable'):
            key = (it['drawable'], (it.get('styling') or {}).get('hair_colour_set') or '')
            out.setdefault(key, []).append(it['id'])
    return out


GROOM_CATEGORIES = [('hair', 'Coiffure'), ('beard', 'Barbe'), ('brows', 'Sourcils'), ('lashes', 'Cils')]
GROOM_CATS = tuple(k for k, _ in GROOM_CATEGORIES)
TATTOO_CATS = tuple(k for k, _ in tattoos.CATS)
CAT_ORDER = [k for k, _ in names.CATEGORIES] + list(GROOM_CATS) + list(TATTOO_CATS)


def groom_items(char):
    """Hair styles, beards, brows and lashes exported by grooms.py."""
    p = RAW / char / 'grooms.json'
    recs = json.loads(p.read_text()) if p.exists() else []
    bare = next((r['bare'] for r in recs if r.get('bare')), None)
    barber = barber_items()
    items = []
    for r in recs:
        # hair has to be stocked to be had; the rest is listed at the barber without stock data
        sold = r.get('base_sold', r['sold'])
        listed = sold if r['slot'] == 'hair' else r['listed']
        where = ('Vendu chez le barbier' if sold else 'Proposé chez le barbier' if listed else None)
        variants = [{'k': 0, 'sold': sold, 'own': r['own'], 'listed': listed, 'price': r.get('base_price', r['price']),
                     'where': where, 'sw': [r['colour']] if r.get('colour') else [], 'tex': [], 'peds': [], 'npc': 0,
                     **sold_at(barber.get((r['d'], ''), []) + barber.get((r['d'], r.get('colour_set')), []))}]
        # barber dyes: the same strands, other colours (and the scalp paint in that colour)
        for k, x in enumerate(r.get('dyes', []), 1):
            variants.append({'k': k, 'sold': x['sold'], 'own': False, 'listed': x['sold'], 'price': x['price'],
                             'where': 'Vendu chez le barbier' if x['sold'] else None, 'sw': [x['colour']],
                             'tex': [], 'peds': [], 'npc': 0, 'dye': x['label'], 'colours': x['colours'],
                             'meshes': x['meshes'], 'overlay': x['overlay'], **sold_at(barber.get((r['d'], x['set']), []))})
        items.append({
            'id': r['d'], 'cat': r['slot'], 'label': r['label'], 'num': r['num'], 'desc': r['desc'],
            'slot': r['slot'], 'groom': True, 'under': True, 'glb': r['strands'], 'overlay': r['overlay'],
            'sold': r['sold'], 'variants': variants,
        })
    return items, bare


def tattoo_items(char):
    """Tattoos from tattoos.py: one item each, worn alongside any other."""
    p = RAW / char / 'tattoos.json'
    recs = json.loads(p.read_text()) if p.exists() else []
    recs.sort(key=lambda r: ([k for k, _ in tattoos.CATS].index(r['cat']), r['label'], r['price'] or 0, r['name']))
    items, n = [], {}
    for r in recs:
        k = (r['cat'], r['label'])
        n[k] = n.get(k, -1) + 1
        where = 'Vendu au salon de tatouage' if r['sold'] else None
        items.append({
            'id': 'tattoo_' + r['name'], 'cat': r['cat'], 'label': r['label'], 'num': f'{n[k]:03d}',
            'slot': 'tattoo_' + r['name'], 'under': True,
            'tattoo': {'part': r['part'], 'url': f"tattoos/{r['name']}.webp", 'crop': r['crop'], 'W': r['W'], 'H': r['H']},
            'sold': r['sold'],
            'variants': [{'k': 0, 'sold': r['sold'], 'own': r['own'], 'listed': r['sold'], 'price': r['price'],
                          'where': where, 'sw': [], 'tex': [], 'peds': [], 'npc': 0, **sold_at([r['name']])}],
        })
    return items, [r for r in recs if r['own']]


def game_outfits(model, by_id):
    out, seen = [], set()
    for o in look_outfits(model):
        parts = []
        for p in o['parts']:
            it = by_id.get(p['drawable'])
            if it and not any(x['id'] == it['id'] for x in parts):
                parts.append({'id': it['id'], 'k': variant_for(it, p.get('item'))})
        key = tuple(sorted((x['id'], x['k']) for x in parts))
        if not parts or key in seen:
            continue
        seen.add(key)
        main = sorted((by_id[x['id']] for x in parts), key=lambda i: CAT_ORDER.index(i['cat']))
        label = ', '.join(dict.fromkeys(i['label'].split(' (')[0] for i in main if i['cat'] not in ('underwear',) + GROOM_CATS))
        out.append({'label': label or 'Sous-vêtements', 'parts': parts})
    return out


def build(char):
    c = CHARS[char]
    out = DATA / char
    out.mkdir(parents=True, exist_ok=True)
    raw = RAW / char
    for name in ('base.glb', 'base.hair.glb'):
        src, dst = raw / name, out / name
        if not dst.exists() or dst.stat().st_mtime < src.stat().st_mtime:
            glb_with_webp(src, dst, char)
    js, rest = export.read_glb(raw / 'anims.glb')
    export.write_glb(out / 'anims.glb', js, rest)
    cache_p = DATA / 'hist_cache.json'
    cache = json.loads(cache_p.read_text()) if cache_p.exists() else {}
    recs = [json.loads(f.read_text()) for f in sorted((out / 'parts').glob('*.json'))]
    todo = {t['b'] for r in recs for v in r.get('variants', []) for t in v['tex'] if t.get('b')} - set(cache)
    with cf.ThreadPoolExecutor(12) as ex:
        for h, res in zip(todo, ex.map(histogram, todo)):
            cache[h] = res
    cache_p.write_text(json.dumps(cache))
    sheer_p = DATA / 'sheer_cache.json'
    sheer = json.loads(sheer_p.read_text()) if sheer_p.exists() else {}
    todo = {t['b'] for r in recs for v in r.get('variants', []) for t in v['tex'] if t.get('b')} - set(sheer)
    with cf.ThreadPoolExecutor(12) as ex:
        for h, res in zip(todo, ex.map(see_through, todo)):
            sheer[h] = res
    sheer_p.write_text(json.dumps(sheer))
    items = []
    for rec in recs:
        if not rec.get('variants'):
            continue
        if names.BODY.match(names.word_of(rec['d'], c['fit'])):
            continue
        cat, label, num = names.describe(rec['d'], c['fit'])
        weights = triangles_per_material(out / 'parts' / f"{rec['d']}.glb")
        for v in rec['variants']:
            for t in v['tex']:
                if sheer.get(t.get('b')):
                    t['sheer'] = True
            if not v.get('mul'):
                v['sw'] = swatch(v['tex'], weights, cache) or v['sw']
            v['tagfr'] = names.COLOUR_FR.get(v.get('tag') or '', v.get('tag'))
            v['fam'] = names.colour_family(v.get('tag'), v['sw'])
            if v['sold']:
                v.update(sold_at(v.get('items') or [v.get('item')]))
        items.append({
            'id': rec['d'], 'cat': cat, 'label': label, 'num': num,
            'slot': names.slot_of(rec['d'], c['fit']),
            'blocks': names.blocks_of(rec['d'], c['fit']),
            'rank': names.RANK.get(names.slot_of(rec['d'], c['fit'])),
            'under': cat == 'underwear',
            'hides': rec['hides'], 'layer': rec.get('layer'), 'glb': f"parts/{rec['d']}.glb",
            'sold': any(v['sold'] for v in rec['variants']),
            'variants': rec['variants'],
        })
    items.sort(key=lambda i: ([k for k, _ in names.CATEGORIES].index(i['cat']), i['label'], i['num'] or '', i['id']))
    # the ways of wearing one garment (open, tucked, hood up …) share a card in the app
    stems = {}
    for it in items:
        m = re.match(rf"(.*_{c['fit']}_\d{{3}})_", it['id'])
        if m:
            stems.setdefault(m[1], []).append(it)
    for stem, its in stems.items():
        if len(its) > 1:
            for rank, (d, text) in enumerate(names.styles([i['id'] for i in its], c['fit']).items()):
                it = next(i for i in its if i['id'] == d)
                it.update(group=stem, style=text, styleRank=rank)
        elif names.worn_way(its[0]['id'], c['fit']):
            its[0]['style'] = names.worn_way(its[0]['id'], c['fit'])
    # other garments under one name and number (a character's own copy): numbered versions
    same = {}
    for it in items:
        if not it.get('group'):
            same.setdefault((it['cat'], it['label'], it['num']), []).append(it)
    for key, its in same.items():
        if len(its) > 1 and key[2]:
            its.sort(key=lambda i: (not i['id'].startswith(names.word_of(i['id'], c['fit'])), i['id']))
            for rank, it in enumerate(its):
                it.update(group=its[0]['id'], style=f'version {rank + 1}', styleRank=rank)
    items.sort(key=lambda i: ([k for k, _ in names.CATEGORIES].index(i['cat']), i['label'], i['num'] or '', i.get('group') or i['id'], i.get('styleRank', 0)))
    grooms, bare_head = groom_items(char)
    items += grooms
    tats, own_tats = tattoo_items(char)
    items += tats
    by_id = {i['id']: i for i in items}
    outfits = game_outfits(c['model'], by_id)
    outfit = {}
    for x in (outfits[0]['parts'] if outfits else []):
        it = by_id[x['id']]
        # kept by "Tout enlever": the barber's work and the underwear
        outfit[it['slot']] = dict(x, under=True) if it.get('groom') or it['cat'] == 'underwear' else dict(x)
    # the character's own tattoos stay on through "Tout enlever", as the barber's work does
    for r in own_tats:
        outfit['tattoo_' + r['name']] = {'id': 'tattoo_' + r['name'], 'k': 0, 'under': True}
    for pat in c['underwear']:
        it = next((i for i in items if re.match(pat, i['id'])), None)
        if it and it['slot'] not in outfit:
            outfit[it['slot']] = {'id': it['id'], 'k': it['variants'][0]['k'], 'under': True}
    hair_colours = [v['sw'][0] for i in grooms if i['slot'] == 'hair' for v in i['variants'] if v['sw']]
    default_hair = by_id.get((outfit.get('hair') or {}).get('id'))
    strand_colour = ((default_hair or {}).get('variants') or [{}])[0].get('sw', [None])[0] if default_hair else None
    strand_colour = strand_colour or (max(hair_colours, key=hair_colours.count) if hair_colours else None)
    group = {**{k: 'barber' for k in GROOM_CATS}, **{k: 'tattoo' for k in TATTOO_CATS}}
    cats = [{'id': k, 'label': lab, 'count': sum(1 for i in items if i['cat'] == k), 'group': group.get(k)}
            for k, lab in names.CATEGORIES + GROOM_CATEGORIES + tattoos.CATS]
    doc = {
        'id': char, 'label': c['label'],
        'base': 'base.glb', 'body': c['body'], 'anims': 'anims.glb',
        # without exported grooms, the default look's hair in one piece
        **({'head': {'bare': bare_head}} if grooms else {'hair': 'base.hair.glb'}),
        'strandColour': strand_colour,
        'clips': [{'name': n, 'label': lab} for n, lab in c['clips']],
        'categories': [x for x in cats if x['count']],
        'items': items,
        'outfit': outfit,
        'outfits': outfits,
    }
    (out / 'catalog.json').write_text(json.dumps(doc, separators=(',', ':'), ensure_ascii=False))
    nvar = sum(len(i['variants']) for i in items)
    print(char, len(items), 'items', nvar, 'variants', 'outfit', list(outfit), file=sys.stderr)
    return {'id': char, 'label': c['label'], 'items': len(items), 'variants': nvar}


def main():
    chars = sys.argv[1:] or list(CHARS)
    (DATA / 'tex').mkdir(parents=True, exist_ok=True)
    ip = DATA / 'index.json'
    have = {c['id']: c for c in (json.loads(ip.read_text())['characters'] if ip.exists() else [])}
    for ch in chars:
        have[ch] = build(ch)
    idx = [have[c] for c in CHARS if c in have and (have[c]['items'] or (DATA / c / 'rig.glb').exists())]
    ip.write_text(json.dumps({'characters': idx}, ensure_ascii=False))


if __name__ == '__main__':
    main()
