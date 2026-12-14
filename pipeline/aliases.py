import concurrent.futures as cf
import json
import shutil
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import export

NOT_LOOK = {'item', 'guid', 'found_by', 'category', 'colour_tag', 'hides', 'hides_sub', 'drawable', 'slot', 'layer',
            'rig_asset_guids', 'strands', 'skins'}


def look_sig(part):
    return json.dumps({k: v for k, v in (part or {}).items() if k not in NOT_LOOK}, sort_keys=True)


def run(char, names, catalog, bid):
    out = export.RAW / char / 'alias' / f'b{bid:04d}'
    shutil.rmtree(out, ignore_errors=True)
    pat = '^(' + '|'.join(names) + ')$'
    env = dict(export.ENV, SIXNG_VARIANTS_ONLY='1')
    subprocess.run([str(export.SIXNG), 'extract', 'packs', '--name', pat, '--all-variants', '--lod', '0', '-o', str(out)],
                   env=env, capture_output=True, text=True)
    done = 0
    for n in names:
        vp = out / n / 'variants.json'
        pp = export.DATA / char / 'parts' / f'{n}.json'
        if not vp.exists() or not pp.exists():
            continue
        listed = {v['variant']: v.get('part') or {} for v in json.loads(vp.read_text())['variants'] if v['variant'] > 0}
        rec = json.loads(pp.read_text())
        kept = {v['k']: v for v in rec['variants']}
        by_sig = {}
        for k in kept:
            if k in listed:
                by_sig.setdefault(look_sig(listed[k]), k)
        for v in rec['variants']:
            v['items'] = v.get('items') or ([v['item']] if v.get('item') else [])
        for k, part in listed.items():
            if k in kept:
                continue
            kk = by_sig.get(look_sig(part))
            if kk is None:
                continue
            v = kept[kk]
            item = part.get('item')
            if item and item not in v['items']:
                v['items'].append(item)
            ci = catalog.get(item) or {}
            if ci.get('shop_types'):
                v['sold'] = True
                if ci.get('price') and (not v.get('price') or ci['price'] < v['price']):
                    v['price'] = ci['price']
        rec['aliased'] = 2
        pp.write_text(json.dumps(rec, separators=(',', ':')))
        done += 1
    shutil.rmtree(out, ignore_errors=True)
    return done


def main():
    chars = sys.argv[1:] or ['jason', 'lucia']
    cat = json.load(open(export.WORK / 'index' / 'shops_v1.json'))
    catalog = {i['id']: i for i in cat['items']}
    jobs = []
    for char in chars:
        todo = []
        for f in sorted((export.DATA / char / 'parts').glob('*.json')):
            if json.loads(f.read_text()).get('aliased') != 2:
                todo.append(f.stem)
        for i in range(0, len(todo), 40):
            jobs.append((char, todo[i:i + 40]))
    total = 0
    with cf.ThreadPoolExecutor(3) as ex:
        for n in ex.map(lambda j: run(j[0], j[1], catalog, jobs.index(j)), jobs):
            total += n
    print('aliased', total, 'drawables', file=sys.stderr)


if __name__ == '__main__':
    main()
