"""Tattoos: the ones the tattoo parlours sell and the ones the characters wear,
as transparent pictures the app draws over the skin.

base.py exports the body with all of them (SixNG patch: SIXNG_DECORATIONS,
SIXNG_DECO_OVERLAYS). The skin textures come out bare, laid out as the game
lays tattoos out (the upper body and the legs in their second UV set), and
each tattoo comes out alone, cropped, in <raw>/<char>/tattoos/ with an
index.jsonl. This script converts them for the app (<data>/<char>/tattoos/),
works out where each one sits on the body from the bones under it, and writes
<raw>/<char>/tattoos.json for catalog.py.

    python3 -I tattoos.py [jason|lucia ...]
"""
import concurrent.futures as cf
import json
import math
import os
import re
import struct
import subprocess
import sys
from collections import defaultdict

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import export
import grooms

WORK = export.WORK
RAW = export.RAW
DATA = export.DATA

# the shop's slot -> the body part the tattoo is drawn on
SLOT_PART = {'Head': 'head', 'Upper': 'upper', 'Lower': 'lower'}
# the look's part slot -> the same
LOOK_PART = {'head': 'head', 'body upper': 'upper', 'body lower': 'lower'}
def mask_step(crop):
    """Coverage is read from the picture at 1/step of its size: about 64 cells
    across the long side, so a small picture is read at full detail."""
    return max(1, min(8, math.ceil(max(crop[2], crop[3]) / 64)))
# the UV set tattoos are laid out in, per part (the textures repeat)
UV_SET = {'head': 0, 'upper': 1, 'lower': 1}


def part_drawables(char):
    """App part -> the drawable SixNG bakes it on."""
    fit = grooms.CHARS[char]['fit']
    return {'head': grooms.CHARS[char]['head'], 'upper': f'hand_{fit}_000_nude_cull', 'lower': f'feet_{fit}_000_nude_cull'}


def sold():
    """Record name (hex) -> shop record, for every tattoo a tattoo parlour sells
    (a few decorations have a price but no shop: make-up looks, skin marks)."""
    shop = json.load(open(WORK / 'index' / 'shops_v1.json'))
    parlours = {i for i, t in enumerate(shop['shop_types']) if t['label'].startswith('Tattoo Parlor')}
    return {i['id']: i for i in shop['items']
            if i.get('kind') == 'tattoo' and i.get('price') and parlours & set(i.get('shop_types') or [])}


def own(char):
    """The tattoos of the character's default look: record name -> app part."""
    p = subprocess.run([str(export.SIXNG), '--quiet', 'ped-look', grooms.CHARS[char]['model']], env=export.ENV,
                       capture_output=True, text=True, check=True)
    look = json.loads(p.stdout)['look']['outfits'][0]
    return {n: LOOK_PART[x['slot']] for x in look['parts'] if x.get('slot') in LOOK_PART for n in x.get('decorations') or []}


def decoration_spec(char):
    """SIXNG_DECORATIONS for base.py: every sold tattoo on its part."""
    drawables = part_drawables(char)
    by = defaultdict(list)
    for name, it in sorted(sold().items()):
        by[drawables[SLOT_PART[it['slot']]]].append(name)
    return ','.join(f"{d}={'+'.join(v)}" for d, v in by.items())


# --- the body mesh -------------------------------------------------------

COMP = {5120: 'b', 5121: 'B', 5122: 'h', 5123: 'H', 5125: 'I', 5126: 'f'}
NCOMP = {'SCALAR': 1, 'VEC2': 2, 'VEC3': 3, 'VEC4': 4, 'MAT4': 16}


def accessor(js, blob, i):
    a = js['accessors'][i]
    bv = js['bufferViews'][a['bufferView']]
    fmt, n = COMP[a['componentType']], NCOMP[a['type']]
    size = struct.calcsize(fmt) * n
    stride = bv.get('byteStride') or size
    off = 8 + bv.get('byteOffset', 0) + a.get('byteOffset', 0)  # 8: the BIN chunk header
    f = struct.Struct('<' + fmt * n)
    out = [f.unpack_from(blob, off + k * stride) for k in range(a['count'])]
    if a.get('normalized'):
        scale = float((1 << (8 * struct.calcsize(fmt) - (fmt.islower()))) - 1)
        out = [tuple(x / scale for x in v) for v in out]
    return out


def sub(a, b): return (a[0] - b[0], a[1] - b[1], a[2] - b[2])
def dot(a, b): return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]
def cross(a, b): return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


def body(char):
    """Per app part: triangles as (uv centroid in the tattoo layout, area, normal,
    joint), the joint the one with most weight on its corners; the character's
    forward direction; and the nearest SKEL_ bone of a joint."""
    js, blob = export.read_glb(RAW / char / 'base.glb')
    skin = js['skins'][0]
    joints = [js['nodes'][j]['name'] for j in skin['joints']]
    parent = {}
    for i, n in enumerate(js['nodes']):
        for c in n.get('children', []):
            parent[c] = i
    node_of = {js['nodes'][j]['name']: j for j in skin['joints']}
    # bind positions of the joints, from the inverse bind matrices (rigid)
    ibm = accessor(js, blob, skin['inverseBindMatrices'])
    pos = {}
    for name, m in zip(joints, ibm):
        t = (m[12], m[13], m[14])
        pos[name] = tuple(-dot((m[4 * c], m[4 * c + 1], m[4 * c + 2]), t) for c in range(3))
    fwd = sub(pos['SKEL_L_Toe0'], pos['SKEL_L_Foot'])
    fwd = (fwd[0], 0.0, fwd[2])
    n = math.hypot(fwd[0], fwd[2]) or 1.0
    fwd = (fwd[0] / n, 0.0, fwd[2] / n)

    def skel(name):
        """The nearest SKEL_ bone at or above a joint."""
        j = node_of.get(name)
        while j is not None and not js['nodes'][j]['name'].startswith('SKEL_'):
            j = parent.get(j)
        return js['nodes'][j]['name'] if j is not None else 'SKEL_ROOT'

    drawables = part_drawables(char)
    parts = {}
    for node in js['nodes']:
        if 'mesh' not in node:
            continue
        part = next((p for p, d in drawables.items() if node['name'].startswith(d + '/')), None)
        if not part:
            continue
        tris = parts.setdefault(part, [])
        tc = UV_SET[part]
        for prim in js['meshes'][node['mesh']]['primitives']:
            at = prim['attributes']
            P = accessor(js, blob, at['POSITION'])
            UV = accessor(js, blob, at[f'TEXCOORD_{tc}'])
            J = accessor(js, blob, at['JOINTS_0'])
            W = accessor(js, blob, at['WEIGHTS_0'])
            idx = [i[0] for i in accessor(js, blob, prim['indices'])]
            vj = [joints[j[max(range(4), key=lambda k: w[k])]] for j, w in zip(J, W)]
            region = [round(r[0] * 255) for r in accessor(js, blob, at['_REGION'])] if '_REGION' in at else None
            shared = shared_regions(UV, idx, region) if region else set()
            for t in range(0, len(idx), 3):
                a, b, c = idx[t:t + 3]
                nrm = cross(sub(P[b], P[a]), sub(P[c], P[a]))
                area = math.sqrt(dot(nrm, nrm)) / 2
                if area <= 0:
                    continue
                uv = ((UV[a][0] + UV[b][0] + UV[c][0]) / 3 % 1.0, (UV[a][1] + UV[b][1] + UV[c][1]) / 3 % 1.0)
                names = [vj[a], vj[b], vj[c]]
                joint = max(names, key=names.count)  # ties: the first corner, the same every run
                tris.append((uv, area, (nrm[0] / (2 * area), nrm[1] / (2 * area), nrm[2] / (2 * area)), joint,
                             bool(region) and region[a] in shared))
    return parts, fwd, skel


def shared_regions(UV, idx, region, G=512, share=0.25):
    """The body regions laid out over another one in the tattoo layout (a
    quarter of their texels or more): a tattoo drawn there lands on both, and
    such a small band (waist, wrists) does not say where it is."""
    owner = defaultdict(set)
    for t in range(0, len(idx), 3):
        a, b, c = idx[t:t + 3]
        r = region[a]
        xs = [UV[i][0] % 1.0 * G for i in (a, b, c)]
        ys = [UV[i][1] % 1.0 * G for i in (a, b, c)]
        for X in range(int(min(xs)), int(max(xs)) + 1):
            for Y in range(int(min(ys)), int(max(ys)) + 1):
                px, py = X + 0.5, Y + 0.5
                d = [(xs[j] - xs[i]) * (py - ys[i]) - (ys[j] - ys[i]) * (px - xs[i]) for i, j in ((0, 1), (1, 2), (2, 0))]
                if (d[0] > 0 and d[1] > 0 and d[2] > 0) or (d[0] < 0 and d[1] < 0 and d[2] < 0):
                    owner[X, Y].add(r)
    size, over = defaultdict(int), defaultdict(int)
    for rs in owner.values():
        for r in rs:
            size[r] += 1
            if len(rs) > 1:
                over[r] += 1
    return {r for r in size if over[r] >= share * size[r]}


# --- where a tattoo sits ---------------------------------------------------

# (key, label, gender)
PLACES = {
    'hand': ('Main', 'f'), 'forearm': ('Avant-bras', 'm'), 'arm': ('Bras', 'm'), 'shoulder': ('Épaule', 'f'),
    'chest': ('Poitrine', 'f'), 'belly': ('Ventre', 'm'), 'neck': ('Cou', 'm'), 'nape': ('Nuque', 'f'),
    'upper_back': ('Haut du dos', 'm'), 'lower_back': ('Bas du dos', 'm'), 'buttocks': ('Fesses', 'fp'),
    'hip': ('Hanche', 'f'), 'thigh': ('Cuisse', 'f'), 'leg': ('Jambe', 'f'), 'foot': ('Pied', 'm'),
    'face': ('Visage', 'm'), 'scalp': ('Crâne', 'm'),
}
# the app's categories, in the order of the menu
CATS = [('t_head', 'Tête et cou'), ('t_torso', 'Torse'), ('t_back', 'Dos'), ('t_arms', 'Bras'), ('t_legs', 'Jambes')]
CAT_OF = {'hand': 't_arms', 'forearm': 't_arms', 'arm': 't_arms', 'shoulder': 't_arms', 'chest': 't_torso',
          'belly': 't_torso', 'neck': 't_head', 'nape': 't_head', 'upper_back': 't_back', 'lower_back': 't_back',
          'buttocks': 't_legs', 'hip': 't_legs', 'thigh': 't_legs', 'leg': 't_legs', 'foot': 't_legs',
          'face': 't_head', 'scalp': 't_head'}


def place(part, joint, skel_name, front):
    """(place key, side) of a triangle."""
    side = 'L' if '_L_' in joint or '_L_' in skel_name else 'R' if '_R_' in joint or '_R_' in skel_name else None
    if part == 'head':
        if re.search(r'Neck', skel_name):
            return ('neck' if front else 'nape'), None
        return ('face' if front else 'scalp'), None
    if 'Butt' in joint:
        # the upper body only reaches the top of the buttocks
        return ('lower_back' if part == 'upper' else 'buttocks'), None
    if re.search(r'HipSide|Hip$', joint):
        return 'hip', side
    s = skel_name
    if re.search(r'_(Finger\d+|Hand)$', s):
        return 'hand', side
    if s.endswith('_Forearm'):
        return 'forearm', side
    if s.endswith('_UpperArm'):
        return ('shoulder' if re.search(r'Shoulder0[13]|Deltoid', joint) else 'arm'), side
    if s.endswith('_Clavicle'):
        return ('chest' if front else 'upper_back'), side
    if re.search(r'_(Foot|Toe\d+)$', s):
        return 'foot', side
    if s.endswith('_Calf'):
        return 'leg', side
    if s.endswith('_Thigh'):
        return 'thigh', side
    if re.search(r'Neck|Head', s):
        return ('neck' if front else 'nape'), None
    m = re.search(r'Spine(\d)', s)
    if m and int(m[1]) >= 3:
        return ('chest' if front else 'upper_back'), None
    return ('belly' if front else 'lower_back'), None


def adjective(gender, side):
    word = 'gauche' if side == 'L' else 'droite' if gender.startswith('f') else 'droit'
    return word + 's' if gender.endswith('p') else word


def label(areas):
    """French name of the place from the covered area per (place, side)."""
    total = sum(areas.values())
    ranked = sorted(areas.items(), key=lambda kv: -kv[1])
    (k1, s1), a1 = ranked[0]
    name, g = PLACES[k1]
    # both sides of the same place (a pair of sleeves)
    other = next(((k, s) for (k, s), a in ranked[1:] if k == k1 and s and s != s1 and a >= 0.3 * total), None)
    if other:
        return f'{name} (des deux côtés)', CAT_OF[k1]
    text = f'{name} {adjective(g, s1)}' if s1 else name
    second = next(((k, s) for (k, s), a in ranked[1:] if k != k1 and a >= 0.3 * total), None)
    if second:
        text += ' et ' + PLACES[second[0]][0].lower()
    return text, CAT_OF[k1]


def alpha(png, crop):
    """The picture's alpha at 1/mask_step of its size, as rows of bytes."""
    S = mask_step(crop)
    w, h = max(1, math.ceil(crop[2] / S)), max(1, math.ceil(crop[3] / S))
    raw = subprocess.run(['magick', str(png), '-alpha', 'extract', '-resize', f'{w}x{h}!', '-depth', '8', 'gray:-'],
                         capture_output=True, check=True).stdout
    return w, h, raw


def locate(rec, png, tris, fwd, skel):
    """Covered area per (place, side)."""
    x0, y0, cw, ch = rec['crop']
    W, H = rec['W'], rec['H']
    mw, mh, a = alpha(png, rec['crop'])
    # first the regions that are the tattoo's alone, then those shared with another
    for wanted in (False, True):
        found = coverage(rec, tris, a, mw, mh, fwd, skel, wanted)
        if found:
            return found
    # too small for the triangles' centres: the nearest triangle to the picture's centre
    cx, cy = (x0 + cw / 2) / W, (y0 + ch / 2) / H
    uv, area, nrm, joint, _ = min(tris, key=lambda t: (t[4], (t[0][0] - cx) ** 2 + (t[0][1] - cy) ** 2))
    return {place(rec['part'], joint, skel(joint), dot(nrm, fwd) > 0): area}


def coverage(rec, tris, a, mw, mh, fwd, skel, shared):
    """Covered area per (place, side), on the triangles of shared regions or not,
    whose middle the picture covers (alpha `a`, mw x mh)."""
    x0, y0, cw, ch = rec['crop']
    W, H = rec['W'], rec['H']
    S = mask_step(rec['crop'])
    areas = defaultdict(float)
    for uv, area, nrm, joint, sh in tris:
        if sh != shared:
            continue
        x, y = uv[0] * W - x0, uv[1] * H - y0
        if not (0 <= x < cw and 0 <= y < ch):
            continue
        if a[min(mh - 1, int(y / S)) * mw + min(mw - 1, int(x / S))] < 64:
            continue
        areas[place(rec['part'], joint, skel(joint), dot(nrm, fwd) > 0)] += area
    return areas


def webp(src, dst):
    if not dst.exists() or dst.stat().st_mtime < src.stat().st_mtime:
        tmp = dst.with_suffix('.tmp.webp')
        subprocess.run(['nice', '-n', '10', 'magick', str(src), '-quality', '82', '-define', 'webp:alpha-quality=80',
                        '-define', 'webp:method=4', str(tmp)], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        os.replace(tmp, dst)


def build(char):
    src = RAW / char / 'tattoos'
    recs = [json.loads(x) for x in (src / 'index.jsonl').read_text().splitlines() if x.strip()]
    part_of = {d: p for p, d in part_drawables(char).items()}
    shop, mine = sold(), own(char)
    parts, fwd, skel = body(char)
    out = DATA / char / 'tattoos'
    out.mkdir(parents=True, exist_ok=True)
    seen, todo = set(), []
    for r in recs:
        if r['name'] in seen or 'crop' not in r:
            continue
        seen.add(r['name'])
        r['part'] = part_of[r['part']]
        if r['name'] in shop or r['name'] in mine:
            todo.append(r)

    def one(r):
        png = src / f"{r['name']}.png"
        webp(png, out / f"{r['name']}.webp")
        areas = locate(r, png, parts[r['part']], fwd, skel)
        text, cat = label(areas)
        it = shop.get(r['name'])
        return {'name': r['name'], 'part': r['part'], 'cat': cat, 'label': text, 'crop': r['crop'], 'W': r['W'], 'H': r['H'],
                'sold': bool(it), 'price': it and it['price'], 'own': r['name'] in mine}

    with cf.ThreadPoolExecutor(os.cpu_count()) as ex:
        res = list(ex.map(one, todo))
    keep = {r['name'] for r in res}
    for f in out.glob('*.webp'):  # no longer listed
        if f.stem not in keep:
            f.unlink()
    missing = sorted((set(shop) | set(mine)) - seen)
    (RAW / char / 'tattoos.json').write_text(json.dumps(res, indent=1, ensure_ascii=False))
    by = defaultdict(int)
    for r in res:
        by[r['cat']] += 1
    print(char, len(res), 'tattoos', dict(by), f'{len(missing)} without a picture' if missing else '', file=sys.stderr)


def main():
    for char in sys.argv[1:] or list(grooms.CHARS):
        build(char)


if __name__ == '__main__':
    main()
