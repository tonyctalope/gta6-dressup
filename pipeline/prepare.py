"""SixNG indexes the other steps read. Each is skipped when its file is there.

    index          anim, common, data, packs and textures archives (long: run once)
    texture-users  which material uses which texture (clothing variants)
    materials      layered-material presets (colours of garment presets)
    hair links     which strand groom files make each hair style       } Windows build:
    hair tables    the colour ramps of hair and dyes                   } exact only with
    shops          clothing, barber and tattoo catalogues, prices      } the archive's TOC
    ped-parts      every part Jason and Lucia wear in their own looks

The Windows build of SixNG (settings: sixng_exe; under Wine on Linux) is the
only one that reads the archive's table of contents. Without it the hair
styles are matched to their strands by guesswork, hair colours fall back to
rough presets, and the catalogue has no prices or stores.

    python3 -I prepare.py
"""
import json
import os
import shutil
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import catalog
import export
import settings

INDEX = export.WORK / 'index'
ARCHIVES = ['anim', 'common', 'data', 'packs', 'textures']


def sixng(*args, out=None):
    print('sixng', *args, file=sys.stderr, flush=True)
    with open(out, 'w') if out else open(os.devnull, 'w') as f:
        subprocess.run([str(export.SIXNG), *args], env=export.ENV, check=True, stdout=f)


def sixng_windows(*args):
    cmd, env = settings.windows_cmd()
    print(*cmd[-1:], *args, file=sys.stderr, flush=True)
    full = [*cmd, '--quiet', '--game', settings.windows_path(settings.GAME), '--work', settings.windows_path(export.WORK), *args]
    subprocess.run(full, env=dict(os.environ, **env), check=True, stdout=subprocess.DEVNULL)


def read(name):
    p = INDEX / name
    try:
        return json.loads(p.read_text())
    except (OSError, ValueError):
        return None


def windows_steps():
    tmp = export.WORK / 'tmp-prepare'
    tmp.mkdir(exist_ok=True)
    try:
        if not (read('hair_links.json') or {}).get('exact'):
            sixng_windows('grooms', 'packs', '--list', '--out', settings.windows_path(tmp))
        if not (INDEX / 'hair_tables.json').exists():
            # any export with strand hair builds the tables
            model = catalog.CHARS['jason']['model']
            sixng_windows('outfit', model, '--hair', '--hair-ribbons', '--hair-density', '0.01', '-o', settings.windows_path(tmp / 'x.glb'))
        shops = read('shops_v1.json') or {}
        layered = any((i.get('styling') or {}).get('layer_set') for i in shops.get('items', []))
        if not shops.get('has_stores') or not layered:
            sixng_windows('shops', '--build')
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def main():
    missing = [a for a in ARCHIVES if not (INDEX / f'{a}.json').exists()]
    if missing:
        sixng('index', *missing)
    if not (INDEX / 'texture_users.jsonl.gz').exists():
        sixng('texture-users')
    if not (INDEX / 'material_presets.json').exists():
        sixng('materials')
    if settings.windows_cmd():
        windows_steps()
    else:
        print(f'No Windows build of SixNG at {settings.SIXNG_EXE}: hair links guessed, rough hair colours, '
              'no prices or stores (see extractor/README.md)', file=sys.stderr)
        if not (INDEX / 'shops_v1.json').exists():
            sixng('shops', '--build')
    explore = export.WORK / 'explore'
    explore.mkdir(exist_ok=True)
    for c in catalog.CHARS.values():
        p = explore / f"{c['model']}.parts.json"
        if not p.exists():
            sixng('ped-parts', c['model'], out=p)


if __name__ == '__main__':
    main()
