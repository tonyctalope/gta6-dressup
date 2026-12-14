import json
import re
import sys
import os
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from settings import RAW, WORK

CHARS = {
    'jason': {'model': 'player_story000_01', 'fit': 'mr1', 'catalog_fit': 'male'},
    'lucia': {'model': 'player_story000_00', 'fit': 'fr1', 'catalog_fit': 'female'},
}

SKIP = re.compile(
    r'^(mannequin|legacy|scextrahiddenpoly|scupperaccsgeneric|armpithair|chesthair|genitalhair|leghair|'
    r'chingoatee|chopsmutton|mustache|stubble|beard|fingernails|toenails|teethaccs)'
)


def word(drawable, fit):
    w = drawable.split('_' + fit + '_')[0]
    return re.sub(r'^(player_story000_0[01]|cs_[a-z]+|u_[a-z_]+|s01|navarro|tipdollaz)_', '', w)


def main():
    cat = json.load(open(WORK / 'index' / 'shops_v1.json'))
    plan = {}
    for name, c in CHARS.items():
        fit = c['fit']
        drs = set()
        for it in cat['items']:
            d = it.get('drawable') or ''
            if it['kind'] != 'clothing' or f'_{fit}_' not in d:
                continue
            if SKIP.match(word(d, fit)):
                continue
            drs.add(d)
        own = json.load(open(WORK / 'explore' / f"{c['model']}.parts.json"))['set']['parts']
        for p in own:
            d = p['drawable']
            if p['kind'] in ('clothing', 'accessory') and not p.get('strands') and f'_{fit}_' in d and not SKIP.match(word(d, fit)):
                drs.add(d)
        body_shape = (RAW / name / 'body_shape.txt').read_text().strip()
        plan[name] = {'model': c['model'], 'fit': fit, 'body_shape': body_shape, 'drawables': sorted(drs)}
        print(name, len(drs), file=sys.stderr)
    (RAW / 'plan.json').write_text(json.dumps(plan, indent=1))


if __name__ == '__main__':
    main()
