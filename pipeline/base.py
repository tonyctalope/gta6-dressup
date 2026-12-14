"""The character without clothes: body shape, skin meshes and animation clips.

Writes, per character, into <work>/dressup-raw/<char>/:
  body_shape.txt  the body-shape controls of the character's default look
                  (every clothing export is posed with them)
  base.glb        head, eyes, teeth, upper body + hands, lower body + feet,
                  skinned to the full skeleton, with textures/ beside it; the
                  skin bare, laid out for tattoos (upper body and legs in
                  their second UV set, as the game does)
  tattoos/        every sold tattoo and the character's own, one cropped
                  picture each and index.jsonl (tattoos.py takes it from there)
  anims.glb       the idle and walk clips of catalog.py, skeleton only, in place

    python3 -I base.py [jason|lucia ...] [-o other/folder]
"""
import argparse
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import catalog
import export
import grooms
import tattoos


def sixng(*args, env=None):
    p = subprocess.run([str(export.SIXNG), '--quiet', *args], env=env or export.ENV, capture_output=True, text=True)
    if p.returncode != 0:
        raise SystemExit(f'sixng {" ".join(args[:3])}… failed: {p.stderr[-800:]}')
    return p


def body_parts(char):
    c = grooms.CHARS[char]
    fit = c['fit']
    return [c['head'], c['head'] + '_eyes', f'teethmodular_{fit}_000_regular_ws00_full',
            f'hand_{fit}_000_nude_cull', f'feet_{fit}_000_nude_cull']


def build(char, out):
    c = catalog.CHARS[char]
    out.mkdir(parents=True, exist_ok=True)
    clips = ','.join(n for n, _ in c['clips'])
    env = dict(export.ENV, SIXNG_PRINT_BODY_SHAPE='1')
    p = sixng('outfit', c['model'], '--look', '0', '--anim-only', '--clip', clips.split(',')[0],
              '-o', str(out / 'look0.anim.glb'), env=env)
    m = re.search(r'^BODY_SHAPE=(.*)$', p.stderr, re.M)
    if not m or not m[1]:
        raise SystemExit(f'{char}: no body shape in the default look')
    shape = m[1].strip()
    (out / 'body_shape.txt').write_text(shape + '\n')
    (out / 'look0.anim.glb').unlink(missing_ok=True)
    parts = []
    for name in body_parts(char):
        parts += ['--parts', f'^{name}$']
    # tattoos as separate pictures over a bare skin (SixNG patch), baked at 2048 so they stay sharp
    shutil.rmtree(out / 'tattoos', ignore_errors=True)
    env = dict(export.ENV, SIXNG_DECO_OVERLAYS=str(out / 'tattoos'), SIXNG_DECORATIONS=tattoos.decoration_spec(char))
    sixng('outfit', c['model'], '--bake-res', '2048', *parts, '--body-shape', shape, '--lod', '0',
          '-o', str(out / 'base.glb'), env=env)
    # on the head's skeleton (Jason 561 joints), not the default look's (clothing helpers: 878)
    sixng('outfit', c['model'], *parts[:2], '--anim-only', '--in-place', '--clip', clips, '-o', str(out / 'anims.glb'))
    print(char, 'body shape', shape[:60] + '…', file=sys.stderr)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('chars', nargs='*', default=list(catalog.CHARS))
    ap.add_argument('-o', '--out', type=Path, help='instead of <work>/dressup-raw (one sub-folder per character)')
    a = ap.parse_args()
    for char in a.chars:
        build(char, (a.out or export.RAW) / char)


if __name__ == '__main__':
    main()
