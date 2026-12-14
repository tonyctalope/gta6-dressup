import json
import struct
import sys
import os
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from settings import DATA, RAW
KEEP_NODE = ('name', 'children', 'translation', 'rotation', 'scale', 'matrix')


def read_json(glb):
    b = glb.read_bytes()
    n = struct.unpack('<I', b[12:16])[0]
    return json.loads(b[20:20 + n])


def write_glb(path, doc):
    js = json.dumps(doc, separators=(',', ':')).encode()
    js += b' ' * (-len(js) % 4)
    out = struct.pack('<III', 0x46546C67, 2, 12 + 8 + len(js)) + struct.pack('<II', len(js), 0x4E4F534A) + js
    path.write_bytes(out)


def rig(char):
    src = read_json(RAW / char / 'base.glb')
    nodes = [{k: v for k, v in n.items() if k in KEEP_NODE} for n in src['nodes']]
    doc = {'asset': {'version': '2.0', 'generator': 'gta6-dressup rig.py'},
           'scene': src.get('scene', 0), 'scenes': src['scenes'], 'nodes': nodes}
    write_glb(DATA / char / 'rig.glb', doc)
    return nodes


def quat_rot(q, v):
    x, y, z, w = q
    tx, ty, tz = 2 * (y * v[2] - z * v[1]), 2 * (z * v[0] - x * v[2]), 2 * (x * v[1] - y * v[0])
    return [v[0] + w * tx + (y * tz - z * ty), v[1] + w * ty + (z * tx - x * tz), v[2] + w * tz + (x * ty - y * tx)]


def quat_mul(a, b):
    ax, ay, az, aw = a
    bx, by, bz, bw = b
    return [aw * bx + ax * bw + ay * bz - az * by, aw * by - ax * bz + ay * bw + az * bx,
            aw * bz + ax * by - ay * bx + az * bw, aw * bw - ax * bx - ay * by - az * bz]


def world_positions(nodes, roots):
    out = {}

    def walk(i, pos, rot):
        n = nodes[i]
        t = n.get('translation', [0, 0, 0])
        r = n.get('rotation', [0, 0, 0, 1])
        p = [a + b for a, b in zip(pos, quat_rot(rot, t))]
        q = quat_mul(rot, r)
        out[n.get('name', str(i))] = p
        for c in n.get('children', []):
            walk(c, p, q)
    for r in roots:
        walk(r, [0, 0, 0], [0, 0, 0, 1])
    return out


def main():
    chars = [a for a in sys.argv[1:] if not a.startswith('--')] or ['jason', 'lucia']
    for char in chars:
        nodes = rig(char)
        print(char, len(nodes), 'nodes ->', DATA / char / 'rig.glb')
        if '--print' in sys.argv:
            src = read_json(RAW / char / 'base.glb')
            wp = world_positions(nodes, src['scenes'][src.get('scene', 0)]['nodes'])
            for k in sorted(wp):
                if k.startswith('SKEL_') and not any(f in k for f in ('Finger', 'Toe1', 'Twist')):
                    print('  %-22s %7.3f %7.3f %7.3f' % (k, *wp[k]))


if __name__ == '__main__':
    main()
