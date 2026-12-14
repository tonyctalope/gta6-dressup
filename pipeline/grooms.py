"""Hair styles, beards, brows and lashes a character can get in the game.

Obtainable means: worn by the character in one of their own looks, or listed
in the barbershop catalogue for their body (hair must also be stocked by a
barbershop; beards, brows and lashes have no stock or price in the data).

Each one is exported with `sixng outfit --hair --hair-ribbons` on the
character's head: the strands go to <data>/<char>/grooms/<drawable>.glb, the
painted under-layer (shaved scalp, hairline) to a transparent overlay in the
head's UV space, <data>/tex/<hash>.webp, which the viewer lays over the bare
head texture. Some short cuts have no strands at all, only the under-layer.

The under-layer of a given style needs the local SixNG patch
SIXNG_UNDER_SWAP (see README).

    python3 -I grooms.py [jason|lucia ...] [--jobs 3] [--limit N] [--force] [--collect]
"""
import argparse
import concurrent.futures as cf
import json
import os
import re
import shutil
import subprocess
import sys
import time
from collections import Counter
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import export

WORK, RAW, DATA, SIXNG = export.WORK, export.RAW, export.DATA, export.SIXNG

CHARS = {
    'jason': {'model': 'player_story000_01', 'fit': 'mr1', 'head': 'player_story000_01_head_mr1_cau_000_m'},
    'lucia': {'model': 'player_story000_00', 'fit': 'fr1', 'head': 'player_story000_00_head_fr1_lat_000_m'},
}
SLOTS = ('hair', 'beard', 'brows', 'lashes')
SHOP_SLOT = {'Hair': 'hair', 'Beards': 'beard', 'Brows': 'brows', 'Lashes': 'lashes'}
# Strands per piece and points per strand: 35 % / 8 points looks like the full
# groom at a tenth of the size (89 -> 10 MB for a mid-length cut).
DENSITY = {'hair': (0.35, 8), 'beard': (0.5, 6), 'brows': (0.5, 6), 'lashes': (1.0, 0)}

STYLE = {
    'afro': 'Afro', 'bob': 'Carré', 'boxbraid': 'Tresses africaines', 'bun': 'Chignon', 'buzzcut': 'Coupe rase',
    'caesar': 'Coupe César', 'cornrows': 'Nattes collées', 'crew': 'Coupe courte', 'curtains': 'Raie au milieu',
    'dreadlocks': 'Dreadlocks', 'dutchbraid': 'Tresse hollandaise', 'eartuck': 'Mèches derrière les oreilles',
    'flattop': 'Flat-top', 'flow': 'Mi-longs en arrière', 'fohawk': 'Fausse crête', 'frenchbraid': 'Tresse française',
    'halfbun': 'Demi-chignon', 'lob': 'Carré long', 'mohawk': 'Crête', 'mullet': 'Mulet', 'pigtails': 'Couettes',
    'pixie': 'Coupe courte pixie', 'pompadour': 'Pompadour', 'ponytail': 'Queue-de-cheval', 'quiff': 'Houppe',
    'spiky': 'Cheveux en pics', 'topknot': 'Chignon haut', 'accsband': 'Bandeau', 'bob@wigs': 'Perruque carré',
    'bandholz': 'Barbe longue Bandholz', 'box': 'Barbe taillée', 'ducktail': 'Barbe en pointe', 'full': 'Barbe pleine',
    'goatee': 'Bouc', 'imperial': 'Impériale', 'pencil': 'Moustache fine', 'stache': 'Moustache',
    'stubble': 'Barbe de quelques jours', 'vandyke': 'Barbe Van Dyke',
    'angle': 'Sourcils arqués', 'flat': 'Sourcils droits', 'round': 'Sourcils arrondis',
    'cat': 'Cils œil de chat', 'doll': 'Cils de poupée', 'natural': 'Cils naturels', 'open': 'Cils recourbés',
}
TEXTURE = {'straight': 'raides', 'wavy': 'ondulés', 'curly': 'bouclés', 'braided': 'tressés', 'coily': 'crépus',
           'kinky': 'crépus'}
LENGTH = {1: 'ras', 2: 'très courts', 3: 'courts', 4: 'courts', 5: 'mi-longs', 6: 'mi-longs', 7: 'longs',
          8: 'longs', 9: 'très longs'}
GROOM_WORD = re.compile(r'^(hair|beard|brows|lashes|wigs)(.*)$')


def describe(drawable, fit, slot):
    head, _, rest = drawable.partition(f'_{fit}_')
    toks = head.split('_')
    i = next((k for k, t in enumerate(toks) if GROOM_WORD.match(t)), len(toks) - 1)
    m = GROOM_WORD.match(toks[i]) or re.match(r'()(.*)', toks[i])
    kind, word = m[1], m[2]
    label = STYLE.get(f'{word}@{kind}') or STYLE.get(word) or (word or kind).capitalize()
    bits = rest.split('_')
    num = bits[0] if bits and bits[0].isdigit() else None
    desc = []
    if slot == 'hair':
        tex = next((TEXTURE[b] for b in bits if b in TEXTURE), None)
        ln = next((int(b[1:]) for b in bits if re.fullmatch(r'l\d\d', b)), None)
        desc = [x for x in (tex, LENGTH.get(ln)) if x]
    owner = None
    if drawable.startswith('player_story000_'):
        owner = 'perso'
    elif drawable.startswith('cs_'):
        owner = toks[1].capitalize()
    if owner:
        label += f' ({owner})'
    return label, num, ', '.join(desc)


def look_layers(char):
    """Strand drawable -> Counter of (layer set, hair preset) in the character's own looks (cached)."""
    cache = RAW / char / 'look_layers.json'
    if not cache.exists():
        p = subprocess.run([str(SIXNG), '--quiet', 'ped-look', CHARS[char]['model']], env=export.ENV,
                           capture_output=True, text=True, check=True)
        layers = {}
        for o in json.loads(p.stdout)['look']['outfits']:
            for part in o['parts']:
                if part.get('strands') and part.get('layer_set'):
                    k = f"{part['layer_set']}:{part.get('hair_preset') or ''}"
                    layers.setdefault(part['drawable'], Counter())[k] += 1
        cache.write_text(json.dumps(layers, indent=1, sort_keys=True))
    return {d: Counter({tuple((k.split(':') + [''])[:2]): n for k, n in v.items()})
            for d, v in json.loads(cache.read_text()).items()}


def candidates(char):
    c = CHARS[char]
    fit = c['fit']
    shop = json.load(open(WORK / 'index' / 'shops_v1.json'))
    out = {}
    for it in shop['items']:
        slot = SHOP_SLOT.get(it.get('slot')) if it['kind'] == 'barbershop' else None
        d = it.get('drawable') or ''
        if not slot or f'_{fit}_' not in d:
            continue
        r = out.setdefault(d, {'d': d, 'slot': slot, 'listed': True, 'sold': False, 'price': None, 'own': False,
                               'names': set(), 'layers': Counter()})
        st = it.get('styling') or {}
        if st.get('layer_set'):
            r['layers'][(st['layer_set'], st.get('hair_preset'))] += 1
        # each item sells the cut in one colour set (none: the character's own colour)
        cs = r.setdefault('sets', {}).setdefault(st.get('hair_colour_set') or '', {'sold': False, 'price': None})
        if it.get('shop_types'):
            cs['sold'] = True
            if it.get('price') and (cs['price'] is None or it['price'] < cs['price']):
                cs['price'] = it['price']
        if it.get('shop_types'):
            r['sold'] = True
            if it.get('price') and (r['price'] is None or it['price'] < r['price']):
                r['price'] = it['price']
        if re.search('[A-Z]', it.get('label') or ''):
            r['names'].add(it['label'])
    parts = json.load(open(WORK / 'explore' / f"{c['model']}.parts.json"))['set']['parts']
    for p in parts:
        if p['kind'] == 'hair' and p['slot'] in SLOTS:
            r = out.setdefault(p['drawable'], {'d': p['drawable'], 'slot': p['slot'], 'listed': False, 'sold': False,
                                               'price': None, 'own': False, 'names': set(), 'layers': Counter()})
            r['own'] = True
    for d, ls in look_layers(char).items():
        if d in out and not out[d]['layers']:
            out[d]['layers'].update(ls)
    keep = []
    for r in out.values():
        # hair has to be stocked somewhere; the rest is listed at the barber without stock data
        if r['own'] or r['sold'] or (r['listed'] and r['slot'] != 'hair'):
            label, num, desc = describe(r['d'], fit, r['slot'])
            if r['names']:
                label = sorted(r['names'])[0]
            # the painted under-layer: the set its wardrobe items name (shop first, then looks)
            layer = r.pop('layers').most_common(1)
            r.update(label=label, num=num, desc=desc, names=sorted(r['names']),
                     layer_set=layer[0][0][0] if layer else None, preset=layer[0][0][1] if layer else None)
            keep.append(r)
    keep.sort(key=lambda r: (SLOTS.index(r['slot']), r['label'], r['num'] or '', r['d']))
    return keep


def compact_strands(src, dst):
    """Strands without their root UVs, buffer compacted."""
    js, b = export.read_glb(src)
    for m in js['meshes']:
        for p in m['primitives']:
            p['attributes'].pop('TEXCOORD_0', None)
    used_acc = set()
    for m in js['meshes']:
        for p in m['primitives']:
            used_acc |= set(p['attributes'].values())
            if 'indices' in p:
                used_acc.add(p['indices'])
    for s in js.get('skins', []):
        if 'inverseBindMatrices' in s:
            used_acc.add(s['inverseBindMatrices'])
    used_bv = sorted({js['accessors'][i]['bufferView'] for i in used_acc if 'bufferView' in js['accessors'][i]})
    blob = b[8:8 + int.from_bytes(b[0:4], 'little')]
    new = bytearray()
    remap = {}
    for i in used_bv:
        bv = js['bufferViews'][i]
        start = bv.get('byteOffset', 0)
        new += b'\0' * (-len(new) % 4)
        remap[i] = len(new)
        new += blob[start:start + bv['byteLength']]
        bv['byteOffset'] = remap[i]
    acc_map = {}
    accs = []
    for i in sorted(used_acc):
        acc_map[i] = len(accs)
        accs.append(js['accessors'][i])
    bv_map = {old: k for k, old in enumerate(used_bv)}
    for a in accs:
        if 'bufferView' in a:
            a['bufferView'] = bv_map[a['bufferView']]
    js['bufferViews'] = [js['bufferViews'][i] for i in used_bv]
    js['accessors'] = accs
    for m in js['meshes']:
        for p in m['primitives']:
            p['attributes'] = {k: acc_map[v] for k, v in p['attributes'].items()}
            if 'indices' in p:
                p['indices'] = acc_map[p['indices']]
    for s in js.get('skins', []):
        if 'inverseBindMatrices' in s:
            s['inverseBindMatrices'] = acc_map[s['inverseBindMatrices']]
    js['buffers'] = [{'byteLength': len(new)}]
    new += b'\0' * (-len(new) % 4)
    export.write_glb(dst, js, len(new).to_bytes(4, 'little') + (0x004E4942).to_bytes(4, 'little') + bytes(new))


def mean_colour(glb):
    js, b = export.read_glb(glb)
    blob = b[8:]
    s, n = [0, 0, 0], 0
    for m in js['meshes']:
        for p in m['primitives']:
            a = js['accessors'][p['attributes']['COLOR_0']]
            if a['componentType'] != 5121:
                continue
            bv = js['bufferViews'][a['bufferView']]
            off, st = bv.get('byteOffset', 0) + a.get('byteOffset', 0), bv.get('byteStride', 4)
            for i in range(0, a['count'], max(1, a['count'] // 500)):
                o = off + i * st
                s[0] += blob[o]; s[1] += blob[o + 1]; s[2] += blob[o + 2]
                n += 1
    return '#%02x%02x%02x' % tuple(round(x / n) for x in s) if n else None


def run_sixng(char, r, out_dir, body_shape, dye=None):
    c = CHARS[char]
    slot = r['slot']
    dens, pts = DENSITY[slot]
    own = ':'.join([r['d'], r.get('layer_set') or '', r.get('preset') or '']).rstrip(':')
    swap = ','.join(f"{s}={own if s == slot else 'none'}" for s in SLOTS)
    env = dict(export.ENV, SIXNG_UNDER_SWAP=swap)
    if dye:
        env['SIXNG_HAIR_COLOUR'] = f'{slot}={dye}'
    args = ['nice', '-n', '5', str(SIXNG), '--quiet', 'outfit', c['model'], '--parts', f"^{c['head']}$",
            '--parts', f"^{r['d']}$", '--body-shape', body_shape, '--hair', '--hair-ribbons',
            '--hair-slots', slot, '--hair-density', str(dens), '--hair-points', str(pts), '--lod', '0',
            '--bake-res', '2k',
            '-o', str(out_dir / 'x.glb')]
    p = subprocess.run(args, env=env, capture_output=True, text=True)
    txt = p.stdout
    if p.returncode != 0 or '{' not in txt:
        raise RuntimeError(f'sixng {p.returncode}: {p.stderr[-300:]}')
    res = json.loads(txt[txt.index('{'):])
    return res.get('result', res)


def export_one(char, r, body_shape, force=False):
    d = r['d']
    dst = DATA / char / 'grooms' / f'{d}.glb'
    meta_p = RAW / char / 'grooms' / f'{d}.json'
    if meta_p.exists() and not force:
        return json.loads(meta_p.read_text())
    tmp = RAW / char / 'grooms' / 'tmp' / d
    shutil.rmtree(tmp, ignore_errors=True)
    tmp.mkdir(parents=True)
    t = time.time()
    res = run_sixng(char, r, tmp, body_shape)
    pieces = [p for p in (res.get('hair') or {}).get('pieces', []) if p.get('placeholder') == d]
    strands = None
    if pieces and (tmp / 'x.hair.glb').exists():
        compact_strands(tmp / 'x.hair.glb', dst)
        strands = f'grooms/{d}.glb'
    under = res.get('hair_under_layers') or {}
    overlay = None
    if under.get('overlay_png') and (tmp / under['overlay_png']).exists():
        overlay = export.convert(tmp / under['overlay_png'], 'b')
    bare = None
    if under.get('original_diffuse') and (tmp / under['original_diffuse']).exists():
        bare = export.convert(tmp / under['original_diffuse'], 'b')
    meta = {'d': d, 'strands': strands, 'overlay': overlay, 'bare': bare,
            'colour': mean_colour(dst) if strands else None,
            'colour_set': next((p['colour_set'] for p in pieces if p.get('colour_set')), None),
            'pieces': len(pieces), 'bytes': dst.stat().st_size if strands else 0, 'seconds': round(time.time() - t, 1)}
    shutil.rmtree(tmp, ignore_errors=True)
    meta_p.write_text(json.dumps(meta))
    return meta


# Barber dyes: words of the game's colour set names (Color_S01_Platinum_Ombre_001,
# MultiColor_Dark_Brown_Gray_000), colours and the words that qualify them
DYE_COLOURS = {
    'black': 'noir', 'brown': 'châtain', 'blonde': 'blond', 'platinum': 'platine', 'red': 'rouge',
    'pink': 'rose', 'blue': 'bleu', 'green': 'vert', 'lilac': 'lilas', 'orange': 'orange', 'gray': 'gris',
    'grey': 'gris', 'copper': 'cuivré', 'lime': 'vert citron', 'purple': 'violet',
}
DYE_QUALIFIERS = {
    'jet': 'de jais', 'dark': 'foncé', 'light': 'clair', 'bleach': 'décoloré', 'ash': 'cendré',
    'golden': 'doré', 'warm': 'chaud', 'ombre': 'ombré', 'highlights': 'méché', 'pastel': 'pastel',
}
CHAR_COLOURS = {'player_story000_00': 'Lucia', 'player_story000_01': 'Jason'}


def colour_set_names():
    t = json.loads((WORK / 'index' / 'hair_tables.json').read_text())
    return {v['hash']: k for k, v in t['colour_sets'].items()}


def dye_label(name):
    """Color_S01_Blonde_Bleach_002 -> Blond décoloré 3, MultiColor_Dark_Brown_Gray_000 -> Châtain foncé et gris 1."""
    low = name.lower()
    for k, who in CHAR_COLOURS.items():
        if low.startswith(k):
            return f'Couleur de {who}'
    words = [w for w in low.split('_') if w not in ('color', 'multicolor', 's01')]
    num = words.pop() if words and words[-1].isdigit() else None
    groups, pending = [], []
    for w in words:
        if w in DYE_COLOURS:
            groups.append([DYE_COLOURS[w]] + pending)
            pending = []
        elif groups and not pending:
            groups[-1].append(DYE_QUALIFIERS.get(w, w))
        else:
            pending.append(DYE_QUALIFIERS.get(w, w))
    label = ' et '.join(' '.join(g) for g in groups + ([pending] if pending else [])).capitalize()
    return f'{label} {int(num) + 1}' if num else label


def strand_colours(glb):
    """[(mesh name, vertex count)] and the COLOR_0 bytes (u8 RGBA) of every mesh, in mesh order."""
    js, b = export.read_glb(glb)
    meshes, chunks = [], []
    for m in js['meshes']:
        a = js['accessors'][m['primitives'][0]['attributes']['COLOR_0']]
        bv = js['bufferViews'][a['bufferView']]
        assert a['componentType'] == 5121 and a['type'] == 'VEC4' and bv.get('byteStride', 4) == 4
        off = bv.get('byteOffset', 0) + a.get('byteOffset', 0)
        chunks.append(b[off:off + a['count'] * 4])
        meshes.append([m.get('name', ''), a['count']])
    return meshes, b''.join(chunks)


def export_dye(char, r, base, dye, body_shape, force=False):
    """The cut in one barber dye: only its strand colours (the geometry is the base export's) and its scalp paint."""
    d = r['d']
    key = f'{d}~{dye}'
    meta_p = RAW / char / 'grooms' / f'{key}.json'
    if meta_p.exists() and not force:
        return json.loads(meta_p.read_text())
    tmp = RAW / char / 'grooms' / 'tmp' / key
    shutil.rmtree(tmp, ignore_errors=True)
    tmp.mkdir(parents=True)
    res = run_sixng(char, r, tmp, body_shape, dye)
    meta = None
    if (tmp / 'x.hair.glb').exists():
        meshes, data = strand_colours(tmp / 'x.hair.glb')
        if meshes == strand_colours(DATA / char / base['strands'])[0]:
            (DATA / char / 'grooms' / f'{key}.bin').write_bytes(data)
            px = [data[i:i + 3] for i in range(0, len(data), 4 * 97)]
            mean = [sum(c[j] for c in px) // len(px) for j in range(3)]
            under = res.get('hair_under_layers') or {}
            overlay = None
            if under.get('overlay_png') and (tmp / under['overlay_png']).exists():
                overlay = export.convert(tmp / under['overlay_png'], 'b')
            meta = {'set': dye, 'colours': f'grooms/{key}.bin', 'meshes': meshes, 'overlay': overlay,
                    'colour': '#%02x%02x%02x' % tuple(mean)}
    shutil.rmtree(tmp, ignore_errors=True)
    meta_p.write_text(json.dumps(meta))
    return meta


def dyes_of(r, base, names):
    """Colour sets the barber lists this cut in, other than its own colour (white = a material map, not drawn here)."""
    own = base.get('colour_set')
    out = []
    for cs, st in (r.get('sets') or {}).items():
        if cs and cs != own and cs in names and not names[cs].startswith('Albedo_White'):
            out.append({'set': cs, 'name': names[cs], 'label': dye_label(names[cs]), **st})
    return sorted(out, key=lambda x: (not x['sold'], x['label']))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('chars', nargs='*', default=list(CHARS))
    ap.add_argument('--jobs', type=int, default=3)
    ap.add_argument('--limit', type=int, default=0)
    ap.add_argument('--force', action='store_true')
    ap.add_argument('--collect', action='store_true', help='only list what is already exported (no sixng)')
    a = ap.parse_args()
    (DATA / 'tex').mkdir(parents=True, exist_ok=True)
    for char in a.chars:
        (DATA / char / 'grooms').mkdir(parents=True, exist_ok=True)
        (RAW / char / 'grooms').mkdir(parents=True, exist_ok=True)
        body_shape = (RAW / char / 'body_shape.txt').read_text().strip()
        todo = candidates(char)
        if a.limit:
            todo = todo[:a.limit]
        if a.collect:
            todo = [r for r in todo if (RAW / char / 'grooms' / f"{r['d']}.json").exists()]
        export.log(char, 'grooms', len(todo), {s: sum(1 for r in todo if r['slot'] == s) for s in SLOTS})
        done = []
        with cf.ThreadPoolExecutor(a.jobs) as ex:
            futs = {ex.submit(export_one, char, r, body_shape, a.force): r for r in todo}
            for f in cf.as_completed(futs):
                r = futs[f]
                try:
                    meta = f.result()
                except Exception as e:
                    export.log(char, 'groom error', r['d'], repr(e)[:300])
                    continue
                if not meta['strands'] and not meta['overlay']:
                    export.log(char, 'groom empty', r['d'])
                    continue
                done.append({**r, **meta})
        # barber dyes of the hair styles
        names = colour_set_names()
        jobs = [(r, x) for r in done if r['slot'] == 'hair' and r['strands'] for x in dyes_of(r, r, names)]
        export.log(char, 'dyes', len(jobs))
        with cf.ThreadPoolExecutor(a.jobs) as ex:
            futs = {ex.submit(export_dye, char, r, r, x['set'], body_shape, a.force): (r, x) for r, x in jobs}
            for f in cf.as_completed(futs):
                r, x = futs[f]
                try:
                    meta = f.result()
                except Exception as e:
                    export.log(char, 'dye error', r['d'], x['name'], repr(e)[:300])
                    continue
                if meta:
                    r.setdefault('dyes', []).append({**x, **meta})
        for r in done:
            r.get('dyes', []).sort(key=lambda x: (not x['sold'], x['label']))
            # the cut in its own colour: items without a colour set or with the character's
            sets = r.pop('sets', None) or {}
            base = [sets[k] for k in ('', r.get('colour_set')) if k in sets]
            prices = [x['price'] for x in base if x['price']]
            r['base_sold'] = any(x['sold'] for x in base) if sets else r['sold']
            r['base_price'] = (min(prices) if prices else None) if sets else r['price']
        done.sort(key=lambda r: (SLOTS.index(r['slot']), r['label'], r['num'] or '', r['d']))
        (RAW / char / 'grooms.json').write_text(json.dumps(done, indent=1, ensure_ascii=False))
        export.log(char, 'grooms done', len(done), 'of', len(todo))


if __name__ == '__main__':
    main()
