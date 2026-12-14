import argparse
import concurrent.futures as cf
import hashlib
import json
import os
import re
import shutil
import struct
import subprocess
import sys
import threading
import time
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from settings import DATA, RAW, SIXNG, WORK, sixng_env

ENV = sixng_env()
LOG = RAW / 'export.log'

lock = threading.Lock()
tex_done = {}
tex_lock = threading.Lock()
CONV = cf.ThreadPoolExecutor(int(os.environ.get('CONV_JOBS', '8')))


def log(*a):
    line = time.strftime('%H:%M:%S ') + ' '.join(str(x) for x in a)
    with lock:
        print(line, flush=True)
        with open(LOG, 'a') as f:
            f.write(line + '\n')


def read_glb(p):
    b = Path(p).read_bytes()
    magic, ver, _ = struct.unpack_from('<III', b, 0)
    assert magic == 0x46546C67, p
    jlen, jtype = struct.unpack_from('<II', b, 12)
    assert jtype == 0x4E4F534A
    return json.loads(b[20:20 + jlen]), b[20 + jlen:]


def write_glb(p, js, rest):
    jb = json.dumps(js, separators=(',', ':')).encode()
    jb += b' ' * (-len(jb) % 4)
    body = struct.pack('<II', len(jb), 0x4E4F534A) + jb + rest
    Path(p).write_bytes(struct.pack('<III', 0x46546C67, 2, 12 + len(body)) + body)


SLOTS = {'baseColorTexture': 'b', 'normalTexture': 'n', 'metallicRoughnessTexture': 'mr',
         'occlusionTexture': 'o', 'emissiveTexture': 'e'}


def material_textures(js):
    out = []
    for m in js.get('materials', []):
        slots = {}
        pbr = m.get('pbrMetallicRoughness', {})
        for key, short in SLOTS.items():
            ref = pbr.get(key) or m.get(key)
            if ref is None:
                continue
            img = js['textures'][ref['index']].get('source')
            if img is not None and 'uri' in js['images'][img]:
                slots[short] = js['images'][img]['uri']
        out.append(slots)
    return out


def convert(src, slot):
    with tex_lock:
        if src in tex_done:
            return tex_done[src]
    h = hashlib.sha1(Path(src).read_bytes()).hexdigest()[:20]
    dst = DATA / 'tex' / f'{h}.webp'
    if not dst.exists():
        args = ['nice', '-n', '10', 'magick', str(src)]
        if slot == 'mr' or slot == 'o':
            args += ['-resize', '50%']
        q = {'b': '84', 'n': '92'}.get(slot, '88')
        tmp = dst.with_name(f'{h}.{os.getpid()}.{threading.get_ident()}.tmp.webp')
        subprocess.run(args + ['-quality', q, '-define', 'webp:method=4', str(tmp)], check=True,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        os.replace(tmp, dst)
    with tex_lock:
        tex_done[src] = h
    return h


def colours(part):
    pc = [tuple(c) for c in (part.get('preset_colours') or []) if c]
    if pc:
        order = sorted(set(pc), key=lambda c: -pc.count(c))
        return ['#%02x%02x%02x' % c for c in order[:3]]
    c = part.get('colour')
    if c:
        return ['#%02x%02x%02x' % tuple(c[1:4])]
    return []


def find_tex(ddir, mdir, uri):
    p = (mdir / uri).resolve()
    if p.exists():
        return p
    rel = Path(uri).name
    for q in sorted(ddir.glob('v*/textures/*/' + rel)):
        return q
    raise FileNotFoundError(str(p))


def glb_key(js, rest):
    """What a variant's model is beyond its pictures: the mesh data and how its
    materials use the pictures (UV set, alpha). Variants differ there when SixNG
    bakes some colours into the first UV set and repeats others as a tile on a
    rescaled second one (stacked fringe cards)."""
    def use(m):
        pbr = m.get('pbrMetallicRoughness', {})
        uv = {s: (pbr.get(k) or m.get(k) or {}).get('texCoord', 0) for k, s in SLOTS.items() if pbr.get(k) or m.get(k)}
        # a picture more or less (a roughness map) is no other model; another UV set is
        return [{s: c for s, c in uv.items() if c}, m.get('alphaMode'), m.get('alphaCutoff')]
    mats = [use(m) for m in js.get('materials', [])]
    return hashlib.sha1(rest + json.dumps(mats, sort_keys=True).encode()).hexdigest()[:12]


GREY = [126, 126, 126]


def palette_mid(palette, row):
    """sRGB of a ped tint palette row at mid shade (SixNG's palrows tool), None without it."""
    tool = SIXNG.parent / 'examples' / 'palrows'
    if not tool.exists():
        return None
    r = subprocess.run([str(tool), ENV['SIXNG_GAME'], palette, str(row)], env=ENV, capture_output=True, text=True)
    for line in r.stdout.splitlines():
        if line.startswith(f'row {row}:'):
            return [int(x) for x in line.split('mid [')[1].split(']')[0].split(',')]
    return None


def own_colours(parts):
    """variant -> the item's own colour, for the items whose garment preset is
    the neutral mid grey on every sub-material: the game shows the item's
    colour there (its stored flat colour, else its tint palette row), and SixNG's
    bake keeps the grey. An item with neither takes that of an item of the same
    drawable with the same preset and colour tag (the tube skirt's black)."""
    out = {}
    for k, part in parts.items():
        pc = [c for c in part.get('preset_colours') or [] if c]
        if not pc or any(c != GREY for c in pc):
            continue
        c = part.get('colour')
        if c:
            out[k] = list(c[1:4])
        elif (part.get('tint') or {}).get('rows'):
            out[k] = palette_mid(part['tint']['palette'], part['tint']['rows'][0])
    for k, part in parts.items():
        if k in out or not part.get('preset') or [c for c in part.get('preset_colours') or [] if c and c != GREY]:
            continue
        same = [out[j] for j, q in sorted(parts.items(), key=lambda x: (not x[1].get('colour'), x[0]))
                if out.get(j) and q.get('preset') == part['preset'] and q.get('colour_tag') == part.get('colour_tag')]
        if same:
            out[k] = same[0]
    return {k: v for k, v in out.items() if v}


def multiplier(c):
    """The colour that turns the neutral grey into c, multiplied in linear light
    (as three.js multiplies a material's colour), as sRGB hex."""
    lin = lambda x: (x / 255 / 12.92) if x / 255 <= 0.04045 else ((x / 255 + 0.055) / 1.055) ** 2.4
    srgb = lambda v: 12.92 * v if v <= 0.0031308 else 1.055 * v ** (1 / 2.4) - 0.055
    return '#' + ''.join('%02x' % round(255 * srgb(min(1.0, lin(x) / lin(126)))) for x in c)


def postprocess(char, ddir, catalog):
    vj = json.loads((ddir / 'variants.json').read_text())
    name = vj['drawable']
    variants = []
    for v in vj['variants']:
        if v['status'] != 'ok':
            continue
        mdir = next((ddir / f"v{v['variant']:03d}" / 'models' / 'packs').glob('*/'), None)
        if not mdir or not (mdir / 'model.glb').exists():
            continue
        js, rest = read_glb(mdir / 'model.glb')
        mats = material_textures(js)
        tex = [{s: CONV.submit(convert, find_tex(ddir, mdir, uri), s) for s, uri in slots.items()} for slots in mats]
        variants.append((v, mdir, tex, glb_key(js, rest)))
    variants = [(v, mdir, [{s: f.result() for s, f in t.items()} for t in tex], key) for v, mdir, tex, key in variants]
    if not variants:
        return {'d': name, 'error': 'no variant exported'}
    styled = [x for x in variants if x[0]['variant'] > 0]
    tint = own_colours({v['variant']: v.get('part') or {} for v, *_ in styled})
    keep, seen, models = [], {}, {}
    for v, mdir, tex, key in (styled or variants):
        part = v.get('part') or {}
        users = v.get('users') or []
        mul = multiplier(tint[v['variant']]) if v['variant'] in tint else None
        sig = json.dumps([tex, key, mul], sort_keys=True)
        item = part.get('item')
        ci = catalog.get(item) or {}
        if sig in seen:
            # the same look: one colour in the app, sold if any of its items is
            r = seen[sig]
            r['peds'] = sorted(set(r['peds']) | {u['ped'] for u in users if u.get('named')})[:8]
            r['npc'] += sum(1 for u in users if not u.get('named'))
            if item and item not in r['items']:
                r['items'].append(item)
            if ci.get('shop_types'):
                r['sold'] = True
                if ci.get('price') and (not r['price'] or ci['price'] < r['price']):
                    r['price'] = ci['price']
            continue
        if key not in models:
            models[key] = (mdir / 'model.glb', tex, f'{name}.glb' if not models else f'{name}.{len(models)}.glb')
        rec = {
            'k': v['variant'],
            'item': item,
            'items': [item] if item else [],
            'tag': part.get('colour_tag'),
            'sw': colours(part),
            'price': ci.get('price'),
            'sold': bool(ci.get('shop_types')),
            'peds': sorted({u['ped'] for u in users if u.get('named')})[:8],
            'npc': sum(1 for u in users if not u.get('named')),
            'tex': tex,
        }
        if models[key][2] != f'{name}.glb':
            rec['glb'] = f'parts/{models[key][2]}'
        if mul:
            rec['mul'] = mul
            rec['sw'] = ['#%02x%02x%02x' % tuple(tint[v['variant']])]
        seen[sig] = rec
        keep.append(rec)
    first_part = next((x[0]['part'] for x in variants if x[0].get('part')), {}) or {}
    out = DATA / char / 'parts'
    for old in out.glob(f'{name}.*.glb'):
        old.unlink()
    for src, tex0, file in models.values():
        js, rest = read_glb(src)
        mats = material_textures(js)
        uri_map = {}
        for slots, t in zip(mats, tex0):
            for s, uri in slots.items():
                uri_map[uri] = f'../../tex/{t[s]}.webp'
        for img in js.get('images', []):
            if 'uri' in img:
                img['uri'] = uri_map.get(img['uri'], img['uri'])
        for m in js.get('materials', []):
            m.pop('extras', None)
        write_glb(out / file, js, rest)
    rec = {
        'd': name,
        'slot': first_part.get('slot'),
        'layer': first_part.get('layer'),
        'hides': first_part.get('hides') or [],
        'cat': first_part.get('category'),
        'variants': keep,
    }
    (out / f'{name}.json').write_text(json.dumps(rec, separators=(',', ':')))
    return rec


def run_batch(char, spec, names, catalog, bid):
    out = RAW / char / 'x' / f'b{bid:04d}'
    shutil.rmtree(out, ignore_errors=True)
    pat = '^(' + '|'.join(names) + ')$'
    t = time.time()
    r = subprocess.run(['nice', '-n', '5', str(SIXNG), 'extract', 'packs', '--name', pat, '--all-variants',
                        '--lod', '0', '--bake-res', '2k', '--body-shape', spec['body_shape'], '-o', str(out)],
                       env=ENV, capture_output=True, text=True)
    if r.returncode != 0:
        log(char, bid, 'sixng failed', r.returncode, r.stderr[-500:])
    nv = 0
    for n in names:
        ddir = out / n
        if not (ddir / 'variants.json').exists():
            log(char, bid, 'missing', n)
            continue
        try:
            rec = postprocess(char, ddir, catalog)
            nv += len(rec.get('variants', []))
        except Exception as e:
            log(char, bid, 'postprocess error', n, repr(e)[:300])
    shutil.rmtree(out, ignore_errors=True)
    log(char, f'batch {bid}', f'{len(names)} drawables, {nv} variants, {time.time() - t:.0f}s')


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('chars', nargs='*', default=['jason', 'lucia'])
    ap.add_argument('--jobs', type=int, default=3)
    ap.add_argument('--batch', type=int, default=6)
    ap.add_argument('--limit', type=int, default=0)
    ap.add_argument('--redo', metavar='REGEX', help='export these drawables again, even if done')
    a = ap.parse_args()
    plan = json.loads((RAW / 'plan.json').read_text())
    cat = json.load(open(WORK / 'index' / 'shops_v1.json'))
    catalog = {i['id']: i for i in cat['items']}
    (DATA / 'tex').mkdir(parents=True, exist_ok=True)
    jobs = []
    for char in a.chars:
        (DATA / char / 'parts').mkdir(parents=True, exist_ok=True)
        spec = plan[char]
        redo = re.compile(a.redo) if a.redo else None
        todo = [d for d in spec['drawables']
                if not (DATA / char / 'parts' / f'{d}.json').exists() or (redo and redo.search(d))]
        if a.limit:
            todo = todo[:a.limit]
        log(char, 'todo', len(todo))
        for i in range(0, len(todo), a.batch):
            jobs.append((char, spec, todo[i:i + a.batch]))
    with cf.ThreadPoolExecutor(a.jobs) as ex:
        futs = [ex.submit(run_batch, c, s, n, catalog, i) for i, (c, s, n) in enumerate(jobs)]
        for f in cf.as_completed(futs):
            f.result()
    log('done')


if __name__ == '__main__':
    main()
