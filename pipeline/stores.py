"""Shop names: the named shops that sell each store's stock.

The game's data lists the stores (a stock: Lucia's rails and Jason's in a
clothes shop, two per barber or tattoo parlour, a sunglasses stand) and,
apart, the named places of the map; nothing on disk says which store a
shop opens. The link is made when the map loads: each shop then has a
small PSO in memory with its stores and the label of its name. This script
reads those from the running game, read-only through /proc/<pid>/mem (Wine
lets the user's own processes read it). The PSO's hash fields are 16 bytes
(field name, value, index, 0x105); the name is in clothingShopName,
barberShopName, tattooShopName or weaponStoreName, the stores in fields
whose value is a store's hash.

Most chains share one stock between their shops (every This / That sells
the same things); a few have one per shop (each 247 its own masks). Those
need the branch: the game also keeps a table of its places, (label, 0x15,
x, y, z), whose labels name the branches ("247 - Bayside"), and each shop's
PSO holds positions inside the shop.

It writes <work>/index/store_names.json for catalog.py:

    {"table": <text table>, "stores": {<store hash>: {"shops": [...], "generic": bool}}}

where a shop is {"name": "Eris"}, {"name": "This / That", "every": true}
(all the shops of that name), {"name": "247 - Bayside"} (one branch) or
{"name": "247", "oneOf": 8} (a branch not found). A store found in most
shops (the sunglasses stands) is generic.

Start the game and load a story save first: the shops are all in memory
once the map is up. Without the file, the app says "Vendu en magasin".

    python3 -I stores.py [--pid PID]
"""
import argparse
import collections
import json
import math
import os
import struct
import subprocess
import sys
import tempfile
from array import array
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import export
import settings

WORK = export.WORK
OUT = WORK / 'index' / 'store_names.json'
CHUNK = 64 << 20


def joaat(text):
    """The game's name hash (Jenkins one-at-a-time on the lowercase text)."""
    h = 0
    for c in text.lower().encode():
        h = (h + c) & 0xffffffff
        h = (h + (h << 10)) & 0xffffffff
        h ^= h >> 6
    h = (h + (h << 3)) & 0xffffffff
    h ^= h >> 11
    return (h + (h << 15)) & 0xffffffff


# a hash field of the shop's PSO: field name, value, field index, type 0x105
HASH_FIELD = 0x105
# the fields that hold the label of the shop's name
NAME_FIELDS = {joaat(x) for x in ('clothingShopName', 'barberShopName', 'tattooShopName', 'weaponStoreName')}
# a store in more shops than this is a stand found nearly everywhere
GENERIC = 20
# a place record: label, 0x15, position
PLACE = b'\x15\x00\x00\x00'
# a branch is the nearest place of the chain within this many metres of a position in the shop
NEAR = 60


def game_pid():
    """The process running the game's executable (Wine names it in its command line)."""
    exes = {p.name.lower() for p in Path(settings.GAME).glob('*.exe')}
    best = None
    for d in Path('/proc').iterdir():
        if not d.name.isdigit():
            continue
        try:
            cmd = (d / 'cmdline').read_bytes().replace(b'\0', b' ').decode(errors='ignore').lower()
            rss = next((int(x.split()[1]) for x in (d / 'status').read_text().splitlines() if x.startswith('VmRSS:')), 0)
        except OSError:
            continue
        if any(e in cmd for e in exes) and (best is None or rss > best[1]):
            best = (int(d.name), rss)
    return best and best[0]


def regions(pid):
    for line in open(f'/proc/{pid}/maps'):
        f = line.split()
        name = f[5] if len(f) > 5 else ''
        if not f[1].startswith('r') or name.startswith('/dev/') or name.startswith('[v'):
            continue
        a, b = (int(x, 16) for x in f[0].split('-'))
        yield a, b


def on_map(x, y, z):
    return all(map(math.isfinite, (x, y, z))) and 1 < max(abs(x), abs(y)) < 20000 and -200 < z < 1000


def scan(pid):
    """One pass over the process: (address, size) of every PSO data block, and
    label -> position of every word followed by 0x15 and a position on the map
    (the place records among them; the others are dropped once the labels are known)."""
    mem = open(f'/proc/{pid}/mem', 'rb', buffering=0)
    buf = bytearray(CHUNK + 16)
    blocks, places = set(), {}
    for a, b in regions(pid):
        p = a
        while p < b:
            n = min(CHUNK + 16, b - p)
            try:
                got = os.preadv(mem.fileno(), [memoryview(buf)[:n]], p)
            except OSError:
                got = 0
            i = buf.find(b'PSIN', 0, got)
            while 0 <= i and i + 8 <= got:
                size = int.from_bytes(buf[i + 4:i + 8], 'big')
                if 64 <= size <= 1 << 20:
                    blocks.add((p + i, size))
                i = buf.find(b'PSIN', i + 4, got)
            i = buf.find(PLACE, 4, got)
            while 0 <= i and i + 16 <= got:
                if not i % 4:
                    pos = struct.unpack_from('<3f', buf, i + 4)
                    if on_map(*pos):
                        places.setdefault(int.from_bytes(buf[i - 4:i], 'little'), pos)
                i = buf.find(PLACE, i + 1, got)
            p += CHUNK
    return mem, sorted(blocks), places


def shops(mem, blocks, stores):
    """Each shop: its stores, the label of its name (None when the PSO has no
    name field) and the positions in it."""
    out = []
    for addr, size in blocks:
        try:
            data = os.pread(mem.fileno(), size & ~3, addr)
        except OSError:
            continue
        words = array('I', data[:len(data) & ~3])
        if sys.byteorder != 'little':
            words.byteswap()
        if stores.isdisjoint(words):
            continue
        fields = [(words[i - 1], w) for i, w in enumerate(words[:-2])
                  if i and words[i + 1] < 256 and words[i + 2] == HASH_FIELD]
        mine = [v for _, v in fields if v in stores]
        if mine:
            pos = [struct.unpack_from('<3f', data, j) for j in range(0, len(data) - 11, 4)]
            pos = [p for p in pos if on_map(*p)]
            out.append((list(dict.fromkeys(mine)), next((v for k, v in fields if k in NAME_FIELDS), None), pos))
    print(len(blocks), 'PSO blocks,', len(out), 'shops', file=sys.stderr)
    return out


def sixng(*args):
    r = subprocess.run([str(export.SIXNG), '--quiet', *args], env=export.ENV, capture_output=True, text=True, check=True)
    return r.stdout


def table_of(labels):
    """The text table most of these labels are in first: the game's tables start
    with American English, and the other languages copy most shop names."""
    first = collections.Counter()
    labels = sorted(labels)
    for i in range(0, len(labels), 6000):
        for x in json.loads(sixng('text', '--label', ','.join('0x%08x' % h for h in labels[i:i + 6000])))['labels']:
            if x['found']:
                first[x['found'][0]['table']] += 1
    return first.most_common(1)[0][0] if first else None


def strings(table):
    """label -> string of one text table."""
    archive, offset = table.split('@')
    with tempfile.TemporaryDirectory() as tmp:
        sixng('text', archive.removesuffix('.rpf'), '--plain', '--only', offset, '--out', tmp)
        doc = json.loads(next(Path(tmp).rglob(f'{offset}.json')).read_text())
    return {int(k, 16): v for k, v in doc['strings'].items()}


def words(text):
    return [w for w in text.lower().split() if w != '-']


def branch(name, pos, places):
    """The branch of a shop, (name, position): among the places near it, the one whose name starts
    with most of the shop's words ("247 Gas Station": "247 Gas - Millport"
    before "247 - Millport"), then the nearest."""
    mine = words(name)
    best = None
    for text, q in places:
        theirs = words(text)
        same = next((i for i, (x, y) in enumerate(zip(mine, theirs)) if x != y), min(len(mine), len(theirs)))
        if not same:
            continue
        d = min((math.dist(p, q) for p in pos), default=math.inf)
        if d < NEAR and (best is None or (-same, d) < best[0]):
            best = ((-same, d), (text, q))
    return best and best[1]


def main():
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('--pid', type=int, help='the game process (found by its executable by default)')
    a = ap.parse_args()
    pid = a.pid or game_pid()
    if not pid:
        sys.exit('the game is not running: start it and load a story save')
    cat = json.load(open(WORK / 'index' / 'shops_v1.json'))
    stores = {s['hash'] & 0xffffffff for s in cat['stores']}
    mem, blocks, candidates = scan(pid)
    found = shops(mem, blocks, stores)
    if not found:
        sys.exit('no shop in memory: load a story save and wait for the map')
    table = table_of({label for _, label, _ in found if label is not None})
    text = strings(table) if table else {}
    places = [(text[h], p) for h, p in candidates.items() if h in text]
    print(len(places), 'places', file=sys.stderr)
    named = [(mine, text[label], pos) for mine, label, pos in found if label in text]
    # the shops of each name: one per branch (a PSO can be in memory twice), with their stores
    of_name = collections.defaultdict(dict)
    for i, (mine, name, pos) in enumerate(named):
        b = branch(name, pos, places)
        of_name[name].setdefault(b or i, set()).update(mine)
    out = {}
    for s in sorted(stores):
        shops_ = []
        for name, its in of_name.items():
            have = [b for b, mine in its.items() if s in mine]
            if not have:
                continue
            if len(have) == len(its):
                shops_.append({'name': name, **({'every': True} if len(its) > 1 else {})})
            else:
                shops_ += [{'name': b[0]} if isinstance(b, tuple) else {'name': name, 'oneOf': len(its)} for b in have]
        if shops_:
            generic = len({x['name'] for x in shops_}) > GENERIC
            out['%08x' % s] = {'shops': [] if generic else shops_, 'generic': generic}
    OUT.write_text(json.dumps({'table': table, 'stores': out}, indent=1, ensure_ascii=False))
    print(f"{len(out)} of {len(stores)} stores named, {sum(v['generic'] for v in out.values())} generic -> {OUT}",
          file=sys.stderr)


if __name__ == '__main__':
    main()
