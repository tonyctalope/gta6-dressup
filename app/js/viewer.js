import * as THREE from 'three';
import { OrbitControls } from 'three/addons/controls/OrbitControls.js';
import { GLTFLoader } from 'three/addons/loaders/GLTFLoader.js';
import { RoomEnvironment } from 'three/addons/environments/RoomEnvironment.js';

const loader = new GLTFLoader();
const texLoader = new THREE.TextureLoader();

const BLANK = 'data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNkYAAAAAYAAjCB0C8AAAAASUVORK5CYII=';
const partManager = new THREE.LoadingManager();
partManager.setURLModifier((url) => (/\/tex\/[0-9a-f]+\.webp$/.test(url) ? BLANK : url));
const partLoader = new GLTFLoader(partManager);
const GLB_KEEP = 24;

export function fourInfluences(geom) {
  if (geom.userData.fourInfluences) return;
  geom.userData.fourInfluences = true;
  const j0 = geom.getAttribute('skinIndex'), w0 = geom.getAttribute('skinWeight');
  if (!j0 || !w0) return;
  const j1 = geom.getAttribute('joints_1'), w1 = geom.getAttribute('weights_1');
  const n = j0.count;
  const J = new Uint16Array(n * 4), W = new Float32Array(n * 4);
  const pj = new Array(8), pw = new Array(8);
  for (let i = 0; i < n; i++) {
    let k = 0;
    for (let c = 0; c < 4; c++) { pj[k] = j0.getComponent(i, c); pw[k++] = w0.getComponent(i, c); }
    if (j1 && w1) for (let c = 0; c < 4; c++) { pj[k] = j1.getComponent(i, c); pw[k++] = w1.getComponent(i, c); }
    const order = [...Array(k).keys()].sort((a, b) => pw[b] - pw[a]).slice(0, 4);
    let s = 0;
    for (const o of order) s += pw[o];
    order.forEach((o, c) => { J[i * 4 + c] = pj[o]; W[i * 4 + c] = s > 0 ? pw[o] / s : (c === 0 ? 1 : 0); });
  }
  geom.setAttribute('skinIndex', new THREE.Uint16BufferAttribute(J, 4));
  geom.setAttribute('skinWeight', new THREE.Float32BufferAttribute(W, 4));
  geom.deleteAttribute('joints_1');
  geom.deleteAttribute('weights_1');
}

export function parseHides(list) {
  const out = {};
  for (const [layer, hex] of list || []) {
    const set = out[layer] ||= new Set();
    const v = BigInt('0x' + hex);
    for (let n = 1; n <= 256; n++) if ((v >> BigInt(n - 1)) & 1n) set.add(n);
  }
  return out;
}

function hideRegions(m, hidden, covered = [], coverKey = '') {
  const geom = m.geometry;
  if (!geom.index) return;
  const region = geom.getAttribute('_region');
  const full = (geom.userData.fullIndex ||= geom.index.array.slice());
  const hid = region && hidden && hidden.size ? hidden : null;
  const key = (hid ? [...hid].sort((a, b) => a - b).join(',') : '') + '|' + coverKey;
  if (geom.userData.hiddenKey === key) return;
  geom.userData.hiddenKey = key;
  if (!hid && !covered.length) { geom.setIndex(new THREE.BufferAttribute(full, 1)); return; }
  const n = geom.getAttribute('position').count;
  const r = new Uint8Array(n);
  if (hid) for (let i = 0; i < n; i++) if (hid.has(Math.round(region.getX(i) * 255))) r[i] = 1;
  for (const c of covered) for (let i = 0; i < n; i++) if (c[i]) r[i] = 1;
  const out = [];
  for (let i = 0; i < full.length; i += 3) {
    const a = full[i], b = full[i + 1], c = full[i + 2];
    if (r[a] && r[b] && r[c]) continue;
    out.push(a, b, c);
  }
  geom.setIndex(new THREE.BufferAttribute(full instanceof Uint32Array ? new Uint32Array(out) : new Uint16Array(out), 1));
}

// The game dithers a voile's coverage with one screen pattern, so its stacked layers
// (the cards of a knotted sarong) hide no more than one of them. A depth-only copy of
// the voile, drawn with the opaque things, keeps the nearest layer, the only one blended.
const DEPTH_ONLY = new THREE.MeshBasicMaterial({ colorWrite: false, side: THREE.DoubleSide });
const NOTHING = new THREE.MeshBasicMaterial({ visible: false });
function sheerDepth(m) {
  const mats = Array.isArray(m.material) ? m.material : [m.material];
  const any = mats.some((x) => x.userData.sheer);
  let twin = m.userData.sheerTwin;
  if (!any) { twin?.removeFromParent(); m.userData.sheerTwin = null; return; }
  const want = mats.map((x) => (x.userData.sheer ? DEPTH_ONLY : NOTHING));
  if (!twin) {
    twin = m.isSkinnedMesh ? new THREE.SkinnedMesh(m.geometry, want) : new THREE.Mesh(m.geometry, want);
    if (m.isSkinnedMesh) { twin.bindMode = m.bindMode; twin.bind(m.skeleton, m.bindMatrix); }
    twin.frustumCulled = false;
    twin.renderOrder = 1; // after the opaque things, which it must not hide
    twin.castShadow = twin.receiveShadow = false;
    twin.userData.helper = true;
    m.userData.sheerTwin = twin;
    m.add(twin);
  }
  twin.geometry = m.geometry;
  twin.material = Array.isArray(m.material) ? want : want[0];
}

const opaque = (m) => (Array.isArray(m.material) ? m.material : [m.material]).every((x) => !x.transparent && !(x.alphaTest > 0));

const CELL = 0.04;
function triangleGrid(meshes) {
  const tri = [];
  for (const m of meshes) {
    const g = m.geometry, p = g.getAttribute('position');
    const idx = g.userData.fullIndex || g.index?.array;
    if (!p || !idx) continue;
    for (let i = 0; i < idx.length; i += 3) {
      for (let k = 0; k < 3; k++) { const v = idx[i + k]; tri.push(p.getX(v), p.getY(v), p.getZ(v)); }
    }
  }
  const T = new Float32Array(tri), cells = new Map();
  const key = (x, y, z) => (x * 73856093) ^ (y * 19349663) ^ (z * 83492791);
  for (let t = 0; t < T.length / 9; t++) {
    let x0 = Infinity, y0 = Infinity, z0 = Infinity, x1 = -Infinity, y1 = -Infinity, z1 = -Infinity;
    for (let k = 0; k < 3; k++) {
      const x = T[t * 9 + k * 3], y = T[t * 9 + k * 3 + 1], z = T[t * 9 + k * 3 + 2];
      x0 = Math.min(x0, x); y0 = Math.min(y0, y); z0 = Math.min(z0, z);
      x1 = Math.max(x1, x); y1 = Math.max(y1, y); z1 = Math.max(z1, z);
    }
    for (let x = Math.floor(x0 / CELL); x <= Math.floor(x1 / CELL); x++)
      for (let y = Math.floor(y0 / CELL); y <= Math.floor(y1 / CELL); y++)
        for (let z = Math.floor(z0 / CELL); z <= Math.floor(z1 / CELL); z++) {
          const k = key(x, y, z);
          let a = cells.get(k);
          if (!a) cells.set(k, (a = []));
          a.push(t);
        }
  }
  const box = new THREE.Box3();
  for (let i = 0; i < T.length; i += 3) box.expandByPoint(new THREE.Vector3(T[i], T[i + 1], T[i + 2]));
  return { T, cells, key, box, stamp: new Uint32Array(T.length / 9), round: 0 };
}

function coverage(mesh, grid, { back = 0.04, front = 0.08, centre = null, wide = true } = {}) {
  const g = mesh.geometry, p = g.getAttribute('position'), nrm = g.getAttribute('normal');
  const out = new Uint8Array(p.count);
  const o = new THREE.Vector3(), d = new THREE.Vector3();
  const e1 = new THREE.Vector3(), e2 = new THREE.Vector3(), h = new THREE.Vector3(), s = new THREE.Vector3(), q = new THREE.Vector3();
  const { T, cells, key, stamp } = grid;
  const len = back + front, steps = Math.ceil(len / (CELL * 0.5));
  const near = grid.box.clone().expandByScalar(len);
  const R = wide ? 1 : 0;
  for (let i = 0; i < p.count; i++) {
    o.set(p.getX(i), p.getY(i), p.getZ(i));
    if (!near.containsPoint(o)) continue;
    if (centre) d.subVectors(o, centre); else if (nrm) d.set(nrm.getX(i), nrm.getY(i), nrm.getZ(i)); else continue;
    if (d.lengthSq() < 1e-12) continue;
    d.normalize();
    const start = o.clone().addScaledVector(d, -back);
    const round = ++grid.round;
    let hit = false;
    for (let st = 0; st <= steps && !hit; st++) {
      const t0 = (st / steps) * len;
      const cx = Math.floor((start.x + d.x * t0) / CELL), cy = Math.floor((start.y + d.y * t0) / CELL), cz = Math.floor((start.z + d.z * t0) / CELL);
      for (let dx = -R; dx <= R && !hit; dx++) for (let dy = -R; dy <= R && !hit; dy++) for (let dz = -R; dz <= R && !hit; dz++) {
        const list = cells.get(key(cx + dx, cy + dy, cz + dz));
        if (!list) continue;
        for (const t of list) {
          if (stamp[t] === round) continue;
          stamp[t] = round;
          const b = t * 9;
          e1.set(T[b + 3] - T[b], T[b + 4] - T[b + 1], T[b + 5] - T[b + 2]);
          e2.set(T[b + 6] - T[b], T[b + 7] - T[b + 1], T[b + 8] - T[b + 2]);
          h.crossVectors(d, e2);
          const a = e1.dot(h);
          if (Math.abs(a) < 1e-10) continue;
          const f = 1 / a;
          s.set(start.x - T[b], start.y - T[b + 1], start.z - T[b + 2]);
          const u = f * s.dot(h);
          if (u < 0 || u > 1) continue;
          q.crossVectors(s, e1);
          const v = f * d.dot(q);
          if (v < 0 || u + v > 1) continue;
          const tt = f * e2.dot(q);
          if (tt >= 0 && tt <= len) { hit = true; break; }
        }
      }
    }
    if (hit) out[i] = 1;
  }
  return out;
}

function styleMaterial(m) {
  for (const mat of Array.isArray(m.material) ? m.material : [m.material]) {
    if (mat.name === 'hair_ribbons' || /^(hair|brows|lashes|beard)_/.test(m.name)) {
      mat.vertexColors = true;
      mat.roughness = 0.7;
      mat.metalness = 0;
      mat.side = THREE.DoubleSide;
      mat.envMapIntensity = 0.3;
      if (mat.specularIntensity !== undefined) mat.specularIntensity = 0.25;
    }
  }
}

function meanVertexColour(m) {
  const c = m.geometry.getAttribute('color');
  if (!c) return null;
  const step = Math.max(1, Math.floor(c.count / 3000));
  let r = 0, g = 0, b = 0, n = 0;
  for (let i = 0; i < c.count; i += step) { r += c.getX(i); g += c.getY(i); b += c.getZ(i); n++; }
  return new THREE.Color(r / n, g / n, b / n);
}

const srgbToLinear = (c) => (c <= 0.04045 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4);
function linearStrandColours(meshes) {
  for (const m of meshes) {
    if (!/^(hair|brows|lashes|beard)_/.test(m.name)) continue;
    const c = m.geometry.getAttribute('color');
    if (!c || m.geometry.userData.linearColours) continue;
    m.geometry.userData.linearColours = true;
    for (let i = 0; i < c.count; i++) c.setXYZ(i, srgbToLinear(c.getX(i)), srgbToLinear(c.getY(i)), srgbToLinear(c.getZ(i)));
    (c.data || c).needsUpdate = true;
  }
}

// Tattoos on the upper body and legs are laid out in the second UV set, the
// skin texture in the first: the skin shader lays them over its colour at draw
// time, "source over" in sRGB as the game's bake does. The picture is
// premultiplied (clean edges once filtered); none is a blank pixel.
const NO_TATTOO = new THREE.DataTexture(new Uint8Array(4), 1, 1);
NO_TATTOO.needsUpdate = true;

function tattooable(mat) {
  if (mat.userData.tattoo) return mat.userData.tattoo;
  const map = (mat.userData.tattoo = { value: NO_TATTOO });
  mat.onBeforeCompile = (sh) => {
    sh.uniforms.tattooMap = map;
    sh.vertexShader = sh.vertexShader
      .replace('#include <uv_pars_vertex>', '#include <uv_pars_vertex>\n#ifndef USE_UV1\nattribute vec2 uv1;\n#endif\nvarying vec2 vTattooUv;')
      .replace('#include <uv_vertex>', '#include <uv_vertex>\n\tvTattooUv = uv1;');
    sh.fragmentShader = sh.fragmentShader
      .replace('#include <uv_pars_fragment>', '#include <uv_pars_fragment>\nuniform sampler2D tattooMap;\nvarying vec2 vTattooUv;')
      .replace('#include <map_fragment>', `#include <map_fragment>
	{
		vec4 ink = texture2D( tattooMap, vTattooUv );
		if ( ink.a > 0.0 ) diffuseColor.rgb = sRGBTransferEOTF( vec4( sRGBTransferOETF( vec4( diffuseColor.rgb, 1.0 ) ).rgb * ( 1.0 - ink.a ) + ink.rgb, 1.0 ) ).rgb;
	}`);
  };
  mat.customProgramCacheKey = () => 'tattoo';
  mat.needsUpdate = true;
  return map;
}

function tintFacialHair(meshes, fallback) {
  const hair = meshes.filter((m) => /^hair_/.test(m.name)).map(meanVertexColour).filter(Boolean);
  if (!hair.length && !fallback) return;
  const base = hair.length ? hair.reduce((a, c) => a.add(c), new THREE.Color(0, 0, 0)).multiplyScalar(1 / hair.length) : fallback.clone();
  for (const m of meshes) {
    if (!/^(brows|lashes|beard)_/.test(m.name)) continue;
    const own = meanVertexColour(m);
    if (own && own.r + own.g + own.b < 2.4) continue;
    m.material = m.material.clone();
    m.material.color.copy(base).multiplyScalar(/^lashes/.test(m.name) ? 0.45 : /^brows/.test(m.name) ? 0.9 : 1.1);
  }
}

export class Viewer {
  constructor(canvas, opts = {}) {
    this.canvas = canvas;
    this.thumbs = !!opts.thumbs;
    this.texSize = opts.texSize || 0;
    this.renderer = new THREE.WebGLRenderer({ canvas, antialias: true, preserveDrawingBuffer: true, alpha: this.thumbs });
    this.renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));
    this.renderer.outputColorSpace = THREE.SRGBColorSpace;
    this.renderer.toneMapping = THREE.ACESFilmicToneMapping;
    this.renderer.toneMappingExposure = 1.0;
    this.renderer.shadowMap.enabled = !this.thumbs;
    this.renderer.shadowMap.type = THREE.PCFShadowMap;

    this.scene = new THREE.Scene();
    this.scene.background = this.thumbs ? null : new THREE.Color(0x1b1d22);
    const pmrem = new THREE.PMREMGenerator(this.renderer);
    this.scene.environment = pmrem.fromScene(new RoomEnvironment(), 0.04).texture;
    this.scene.environmentIntensity = 0.55;

    this.camera = new THREE.PerspectiveCamera(30, 1, 0.05, 100);
    this.camera.position.set(0, 1.1, 4.2);
    this.controls = new OrbitControls(this.camera, canvas);
    this.controls.target.set(0, 0.95, 0);
    this.controls.enableDamping = true;
    this.controls.minDistance = 0.4;
    this.controls.maxDistance = 9;
    this.controls.maxPolarAngle = Math.PI * 0.92;
    this.controls.update();

    const key = new THREE.DirectionalLight(0xffffff, 2.2);
    key.position.set(2.2, 3.5, 2.8);
    key.castShadow = true;
    key.shadow.mapSize.set(2048, 2048);
    key.shadow.camera.left = -1.2; key.shadow.camera.right = 1.2;
    key.shadow.camera.top = 2.2; key.shadow.camera.bottom = -0.2;
    key.shadow.bias = -0.0004;
    key.shadow.normalBias = 0.02;
    this.scene.add(key);
    const rim = new THREE.DirectionalLight(0xbfd4ff, 1.1);
    rim.position.set(-2.5, 2.4, -2.5);
    this.scene.add(rim);
    this.scene.add(new THREE.HemisphereLight(0xffffff, 0x3a3530, 0.35));

    const floor = new THREE.Mesh(
      new THREE.CircleGeometry(1.6, 64),
      new THREE.MeshStandardMaterial({ color: 0x2a2d33, roughness: 0.95 }),
    );
    floor.rotation.x = -Math.PI / 2;
    floor.receiveShadow = true;
    if (!this.thumbs) this.scene.add(floor);

    this.root = new THREE.Group();
    this.scene.add(this.root);
    this.mixer = null;
    this.timer = new THREE.Timer();
    this.timer.connect(document); // no jump in the animation after the tab was hidden
    this.autoRotate = false;
    this.garments = new Map();
    this.tokens = {};
    this.glbCache = new Map();

    if (this.thumbs) return;
    new ResizeObserver(() => this.resize()).observe(canvas.parentElement);
    this.resize();
    this.renderer.setAnimationLoop(() => this.frame());
  }

  resize() {
    const el = this.canvas.parentElement;
    const w = el.clientWidth, h = el.clientHeight;
    if (!w || !h) return;
    this.renderer.setSize(w, h, false);
    this.camera.aspect = w / h;
    this.camera.updateProjectionMatrix();
  }

  frame() {
    this.timer.update();
    const dt = Math.min(this.timer.getDelta(), 0.1);
    if (this.mixer) this.mixer.update(dt);
    if (this.autoRotate) this.root.rotation.y += dt * 0.5;
    this.controls.update();
    this.renderer.render(this.scene, this.camera);
  }

  load(url, part = false) {
    const c = this.glbCache;
    let p = c.get(url);
    if (p) { c.delete(url); c.set(url, p); return p; }
    p = (part ? partLoader : loader).loadAsync(url);
    c.set(url, p);
    p.catch(() => c.delete(url));
    const worn = new Set([...this.garments.values()].map((g) => g.url));
    for (const [u, q] of c) {
      if (c.size <= GLB_KEEP + 2) break;
      if (u === url || worn.has(u) || u === this.baseUrl) continue;
      c.delete(u);
      q.then((g) => g.scene.traverse((o) => o.geometry?.dispose())).catch(() => {});
    }
    return p;
  }

  async setBase(url) {
    this.baseUrl = url;
    for (const x of Object.values(this.skin || {})) { x.token++; x.tex?.dispose(); x.tex = null; }
    this.clearGarments();
    this.root.clear();
    // the previous character's lift and turn must not enter this one's measures
    this.root.position.set(0, 0, 0);
    this.root.rotation.set(0, 0, 0);
    this.root.updateMatrixWorld(true);
    this.mixer = null;
    const gltf = await this.load(url);
    const base = gltf.scene.clone(true);
    this.bones = new Map();
    base.traverse((o) => {
      if (o.isBone || (o.type === 'Object3D' && /^(SKEL_|MH_|RB_|FB_|IK_|PH_|BM_|GM_|SPR_|CLTH_|FACIAL_|HAIR_)/i.test(o.name))) {
        if (!this.bones.has(o.name)) this.bones.set(o.name, o);
      }
      if (o.isMesh) {
        o.castShadow = true;
        o.receiveShadow = true;
        o.frustumCulled = false;
      }
    });
    base.traverse((o) => { if (o.isSkinnedMesh) { fourInfluences(o.geometry); this.rebind(o, base); } });
    this.base = base;
    this.root.add(base);
    this.mixer = new THREE.AnimationMixer(base);
    this.skinMeshes = [];
    base.traverse((o) => {
      if (!o.isMesh || !o.geometry.getAttribute('_region')) return;
      const n = (o.name + ' ' + (o.parent?.name || '')).toLowerCase();
      const layer = /(^|\W)hand_/.test(n) ? 'b4d9d470' : /(^|\W)feet_/.test(n) ? 'e0622b84' : /_head_/.test(n) && !/_eyes/.test(n) ? 'head' : null;
      if (!layer) return;
      o.userData.layer = layer;
      this.skinMeshes.push(o);
      if (layer !== 'head') for (const m of [o.material].flat()) tattooable(m);
    });
    base.updateMatrixWorld(true);
    const box = new THREE.Box3();
    base.traverse((o) => { if (o.isSkinnedMesh) { o.computeBoundingBox(); box.union(o.boundingBox.clone().applyMatrix4(o.matrixWorld)); } });
    this.root.position.y = box.isEmpty() ? 0 : -box.min.y;
    const inv = base.matrixWorld.clone().invert();
    this.anchors = [];
    for (const [name, b] of this.bones) {
      if (!/^(SKEL_|RB_)/.test(name) || name === 'SKEL_ROOT') continue;
      const m = inv.clone().multiply(b.matrixWorld);
      this.anchors.push({ bone: b, rest: m, pos: new THREE.Vector3().setFromMatrixPosition(m) });
    }
    return base;
  }

  hangOnNearestBone(m) {
    if (!this.anchors?.length) return null;
    m.geometry.computeBoundingBox();
    const c = m.geometry.boundingBox.getCenter(new THREE.Vector3()).applyMatrix4(m.matrixWorld);
    let best = null, bd = Infinity;
    for (const a of this.anchors) {
      const d = a.pos.distanceToSquared(c);
      if (d < bd) { bd = d; best = a; }
    }
    const local = best.rest.clone().invert().multiply(m.matrixWorld);
    local.decompose(m.position, m.quaternion, m.scale);
    best.bone.add(m);
    return best.bone;
  }

  rebind(mesh, holder) {
    const src = mesh.skeleton;
    const bones = src.bones.map((b) => {
      const hit = this.bones.get(b.name);
      if (hit) return hit;
      const parent = b.parent && this.bones.get(b.parent.name);
      if (parent && b.parent !== parent) {
        const helper = b.clone(false);
        helper.position.copy(b.position);
        helper.quaternion.copy(b.quaternion);
        helper.scale.copy(b.scale);
        parent.add(helper);
        this.bones.set(b.name, helper);
        (holder.userData.helpers ||= []).push(helper);
        return helper;
      }
      return b;
    });
    mesh.bind(new THREE.Skeleton(bones, src.boneInverses.map((m) => m.clone())), mesh.bindMatrix.clone());
  }

  clearGarments() {
    for (const slot of [...this.garments.keys()]) this.removeGarment(slot);
  }

  removeGarment(slot) {
    const g = this.garments.get(slot);
    if (!g) return;
    g.object.removeFromParent();
    this.dropHelpers(g.object);
    for (const m of g.meshes || []) {
      for (const mat of Array.isArray(m.material) ? m.material : [m.material]) {
        for (const k of ['map', 'normalMap', 'roughnessMap', 'metalnessMap', 'aoMap', 'emissiveMap']) {
          if (mat[k]?.userData.url) mat[k].dispose();
        }
        mat.dispose();
      }
    }
    this.garments.delete(slot);
  }

  cancel(slot) { this.tokens[slot] = (this.tokens[slot] || 0) + 1; this.removeGarment(slot); }

  // Barber dye: other colours (COLOR_0, sRGB u8 RGBA, mesh after mesh as `spec` lists
  // them) for the strands a slot wears; no url: back to the cut's own colours. The
  // cached geometry is not touched: a dyed mesh gets a geometry sharing its attributes.
  async setStrandColours(slot, url, spec) {
    const g = this.garments.get(slot);
    if (!g) return;
    const meshes = g.meshes.filter((m) => m.userData.ownGeometry || m.geometry.getAttribute('color'));
    const own = (m) => m.userData.ownGeometry || m.geometry;
    if (!url) {
      for (const m of meshes) if (m.userData.ownGeometry) { m.geometry = m.userData.ownGeometry; delete m.userData.ownGeometry; }
      return;
    }
    this.dyes ||= new Map();
    if (!this.dyes.has(url)) this.dyes.set(url, fetch(url).then((r) => { if (!r.ok) throw new Error(url); return r.arrayBuffer(); }));
    const buf = await this.dyes.get(url);
    if (this.garments.get(slot) !== g) return;
    const byName = new Map(meshes.map((m) => [m.name, m]));
    let off = 0;
    spec.forEach(([name, count], i) => {
      const m = byName.get(name) || meshes[i];
      const src = m && own(m);
      if (src && src.getAttribute('color').count === count) {
        const geo = new THREE.BufferGeometry();
        for (const [k, a] of Object.entries(src.attributes)) if (k !== 'color') geo.setAttribute(k, a);
        geo.setIndex(src.index);
        for (const gr of src.groups) geo.addGroup(gr.start, gr.count, gr.materialIndex);
        geo.boundingBox = src.boundingBox;
        geo.boundingSphere = src.boundingSphere;
        const col = new THREE.BufferAttribute(new Uint8Array(buf.slice(off, off + count * 4)), 4, true);
        for (let j = 0; j < count; j++) col.setXYZ(j, srgbToLinear(col.getX(j)), srgbToLinear(col.getY(j)), srgbToLinear(col.getZ(j)));
        geo.setAttribute('color', col);
        m.userData.ownGeometry = src;
        m.geometry = geo;
      }
      off += count * 4;
    });
  }

  async setGarment(slot, url, tex, texBase = 'data/tex/', look = {}) {
    const token = (this.tokens[slot] = (this.tokens[slot] || 0) + 1);
    const cur = this.garments.get(slot);
    if (cur && cur.url === url) {
      if (tex) await this.applyTextures(cur.meshes, tex, texBase, look);
      return;
    }
    const gltf = await this.load(url, true);
    if (this.tokens[slot] !== token) return;
    const obj = gltf.scene.clone(true);
    obj.userData.helpers = [];
    const meshes = [];
    obj.traverse((o) => { if (o.isMesh) meshes.push(o); });
    for (const m of meshes) {
      m.castShadow = true;
      m.receiveShadow = true;
      m.frustumCulled = false;
      const src = Array.isArray(m.material) ? m.material : [m.material];
      const idx = src.map((x) => gltf.parser.associations.get(x)?.materials ?? 0);
      const clones = src.map((x) => x.clone());
      clones.forEach((c, i) => { c.userData.index = idx[i]; });
      m.material = Array.isArray(m.material) ? clones : clones[0];
      styleMaterial(m);
      if (m.isSkinnedMesh) { fourInfluences(m.geometry); this.rebind(m, obj); }
    }
    if (tex) await this.applyTextures(meshes, tex, texBase, look);
    linearStrandColours(meshes);
    tintFacialHair(meshes, this.strandTint);
    if (this.tokens[slot] !== token) { this.dropHelpers(obj); return; }
    const holder = new THREE.Group();
    holder.userData.helpers = obj.userData.helpers;
    obj.updateMatrixWorld(true);
    for (const m of meshes) {
      if (m.isSkinnedMesh) holder.add(m);
      else {
        let bone = m.parent && this.bones.get(m.parent.name);
        if (bone) bone.add(m);
        else bone = this.hangOnNearestBone(m);
        if (bone) holder.userData.helpers.push(m);
        else holder.add(m);
      }
    }
    this.removeGarment(slot);
    this.root.add(holder);
    this.garments.set(slot, { object: holder, url, meshes });
  }

  dropHelpers(obj) {
    for (const h of obj.userData.helpers || []) {
      h.removeFromParent();
      if (this.bones.get(h.name) === h) this.bones.delete(h.name);
    }
  }

  texture(url, srgb) {
    const load = this.texSize
      ? fetch(url).then((r) => r.blob())
        .then((b) => createImageBitmap(b, { imageOrientation: 'none', premultiplyAlpha: 'none', resizeWidth: this.texSize, resizeHeight: this.texSize, resizeQuality: 'medium' }))
        .then((img) => {
          const t = new THREE.Texture(img);
          t.needsUpdate = true;
          t.addEventListener('dispose', () => img.close());
          return t;
        })
      : texLoader.loadAsync(url);
    return load.then((t) => {
      t.flipY = false;
      t.colorSpace = srgb ? THREE.SRGBColorSpace : THREE.NoColorSpace;
      t.wrapS = t.wrapT = THREE.RepeatWrapping;
      t.anisotropy = Math.min(8, this.renderer.capabilities.getMaxAnisotropy());
      return t;
    });
  }

  // A colour's pictures, and what the pictures do not say: `look.mul`, an sRGB colour
  // multiplied in (an item whose garment preset is neutral grey shows its own colour);
  // `sheer` on a picture, a see-through fabric: its cut-out alpha (about one half on a
  // voile) is how much it hides, which the game gets from dithering.
  async applyTextures(meshes, tex, texBase, look = {}) {
    const ver = (meshes.texVersion = (meshes.texVersion || 0) + 1);
    const jobs = [];
    const mul = look.mul ? new THREE.Color(look.mul) : null;
    for (const m of meshes) {
      for (const mat of Array.isArray(m.material) ? m.material : [m.material]) {
        const t = tex[mat.userData.index ?? 0] || tex[0];
        if (!t) continue;
        const own = (mat.userData.own ||= { color: mat.color.clone(), transparent: mat.transparent, depthWrite: mat.depthWrite, alphaTest: mat.alphaTest });
        mat.color.copy(own.color);
        if (mul) mat.color.multiply(mul);
        const sheer = !!t.sheer && own.alphaTest > 0;
        if (sheer !== (mat.transparent && !own.transparent)) {
          Object.assign(mat, sheer ? { transparent: true, depthWrite: false, alphaTest: 0.02 }
            : { transparent: own.transparent, depthWrite: own.depthWrite, alphaTest: own.alphaTest });
          mat.needsUpdate = true;
        }
        mat.userData.sheer = sheer;
        const loads = {};
        const want = { map: [t.b, true], normalMap: [t.n, false], roughnessMap: [t.mr, false],
          metalnessMap: [t.mr, false], aoMap: [t.o, false], emissiveMap: [t.e, true] };
        for (const [key, [hash, srgb]] of Object.entries(want)) {
          if (!hash) continue;
          const url = texBase + hash + '.webp';
          if (mat[key]?.userData.url === url) continue;
          loads[url] ||= this.texture(url, srgb);
          jobs.push(loads[url].then((x) => {
            if (meshes.texVersion !== ver) return;
            const old = mat[key];
            const y = old ? Object.assign(x, { channel: old.channel }) : x;
            y.userData.url = url;
            mat[key] = y;
            mat.needsUpdate = true;
            if (old && old !== y && !Object.values(want).some(([h]) => old.userData.url === texBase + h + '.webp')) old.dispose();
          }));
        }
      }
    }
    await Promise.all(jobs);
    for (const m of meshes) sheerDepth(m);
  }

  // sRGB hex of the character's hair: brows, lashes and beards are stored white
  setStrandColour(hex) { this.strandTint = hex ? new THREE.Color(hex) : null; }

  headMeshes() {
    const out = [];
    this.base?.traverse((o) => {
      const n = (o.name + ' ' + (o.parent?.name || '')).toLowerCase();
      if (o.isMesh && /_head_/.test(n) && !/_eyes/.test(n)) out.push(o);
    });
    return out;
  }

  bitmap(url) {
    const c = (this.bitmaps ||= new Map());
    if (!c.has(url)) {
      const p = fetch(url).then((r) => { if (!r.ok) throw new Error(url + ' ' + r.status); return r.blob(); })
        .then((b) => createImageBitmap(b, { imageOrientation: 'none', premultiplyAlpha: 'none', colorSpaceConversion: 'none' }));
      p.catch(() => c.delete(url));
      c.set(url, p);
      if (c.size > 64) c.delete(c.keys().next().value);
    }
    return c.get(url);
  }

  // The meshes of a skin part: 'head', 'upper' (upper body and hands) or
  // 'lower' (legs and feet).
  skinPart(part) {
    if (part === 'head') return this.headMeshes();
    const layer = { upper: 'b4d9d470', lower: 'e0622b84' }[part];
    return (this.skinMeshes || []).filter((m) => m.userData.layer === layer);
  }

  // Pictures laid over a skin part, in order, as the game paints them: on the
  // head, its bare skin (`bare`, a URL) with its tattoos and the hair, beard
  // and brow paint, drawn into its texture; on the upper body or the legs,
  // tattoos, in the second UV set (see tattooable). A layer is the URL of a
  // picture of the texture's size, or { url, crop: [x, y, w, h], W, H }: a
  // picture cropped from a W x H one.
  async setSkinLayers(part, layers = [], bare = null) {
    const meshes = this.skinPart(part);
    if (!meshes.length) return;
    const s = ((this.skin ||= {})[part] ||= { token: 0 });
    const token = ++s.token;
    if (part !== 'head') return this.setTattoos(meshes, s, token, layers);
    const mats = meshes.map((m) => (Array.isArray(m.material) ? m.material[0] : m.material));
    for (const mat of mats) if (!('ownMap' in mat.userData)) mat.userData.ownMap = mat.map;
    const own = mats[0].userData.ownMap;
    if (!bare && !layers.length) {
      for (const mat of mats) if (mat.map !== mat.userData.ownMap) { mat.map = mat.userData.ownMap; mat.needsUpdate = true; }
      return;
    }
    let base, imgs;
    try {
      [base, ...imgs] = await Promise.all([bare ? this.bitmap(bare) : own?.image,
        ...layers.map((l) => this.bitmap(typeof l === 'string' ? l : l.url))]);
    } catch (e) {
      console.error(e);
      return;
    }
    if (token !== s.token || !base) return;
    const w = (bare && this.texSize) || base.width, h = (bare && this.texSize) || base.height;
    const c = (s.canvas ||= document.createElement('canvas'));
    if (c.width !== w || c.height !== h) {
      c.width = w;
      c.height = h;
      s.tex?.dispose();
      s.tex = null;
    }
    const ctx = c.getContext('2d');
    ctx.clearRect(0, 0, w, h);
    ctx.drawImage(base, 0, 0, w, h);
    layers.forEach((l, i) => {
      if (typeof l === 'string') return ctx.drawImage(imgs[i], 0, 0, w, h);
      const sx = w / l.W, sy = h / l.H;
      ctx.drawImage(imgs[i], l.crop[0] * sx, l.crop[1] * sy, l.crop[2] * sx, l.crop[3] * sy);
    });
    if (!s.tex) {
      const t = new THREE.CanvasTexture(c);
      t.flipY = false;
      t.colorSpace = THREE.SRGBColorSpace;
      t.wrapS = t.wrapT = THREE.RepeatWrapping;
      t.anisotropy = Math.min(8, this.renderer.capabilities.getMaxAnisotropy());
      s.tex = t;
    }
    for (const mat of mats) if (mat.map !== s.tex) { mat.map = s.tex; mat.needsUpdate = true; }
    s.tex.needsUpdate = true;
  }

  async setTattoos(meshes, s, token, layers) {
    const maps = meshes.flatMap((m) => [m.material].flat()).map(tattooable);
    if (!layers.length) {
      for (const m of maps) m.value = NO_TATTOO;
      return;
    }
    let imgs;
    try {
      imgs = await Promise.all(layers.map((l) => this.bitmap(l.url)));
    } catch (e) {
      console.error(e);
      return;
    }
    if (token !== s.token) return;
    const k = this.texSize ? Math.min(1, this.texSize / layers[0].H) : 1;
    const w = Math.round(layers[0].W * k), h = Math.round(layers[0].H * k);
    const c = (s.canvas ||= document.createElement('canvas'));
    if (c.width !== w || c.height !== h) {
      c.width = w;
      c.height = h;
      s.tex?.dispose();
      s.tex = null;
    }
    const ctx = c.getContext('2d');
    ctx.clearRect(0, 0, w, h);
    layers.forEach((l, i) => ctx.drawImage(imgs[i], l.crop[0] * k, l.crop[1] * k, l.crop[2] * k, l.crop[3] * k));
    if (!s.tex) {
      const t = new THREE.CanvasTexture(c);
      t.flipY = false;
      t.premultiplyAlpha = true;
      t.colorSpace = THREE.NoColorSpace; // mixed in sRGB by the shader
      t.wrapS = t.wrapT = THREE.RepeatWrapping; // the legs' layout spans two tiles
      t.anisotropy = Math.min(8, this.renderer.capabilities.getMaxAnisotropy());
      s.tex = t;
    }
    s.tex.needsUpdate = true;
    for (const m of maps) m.value = s.tex;
  }

  setHeadLayers(bare, overlays = []) { return this.setSkinLayers('head', overlays, bare); }

  applyHides(hidesByLayer, garmentHides = {}, covers = {}) {
    this.coverCache ||= new Map();
    const skinOuters = (covers.skin || []).map((s) => this.garments.get(s)).filter(Boolean);
    const skinKey = skinOuters.map((o) => o.url).sort().join(',');
    for (const m of this.skinMeshes || []) {
      const masks = skinOuters.map((o) => this.covered(m, o, { back: 0.03, front: 0.06 }));
      hideRegions(m, hidesByLayer[m.userData.layer], masks, skinKey);
    }
    for (const [slot, g] of this.garments) {
      const outers = (covers[slot] || []).map((s) => this.garments.get(s)).filter(Boolean);
      const coverKey = outers.map((o) => o.url).sort().join(',');
      const hair = slot === 'hair';
      if (hair && !g.centre) {
        const head = this.bones.get('SKEL_Head');
        g.centre = head ? this.anchors.find((a) => a.bone === head)?.pos : null;
      }
      for (const m of g.meshes || []) {
        const masks = outers.map((o) => this.covered(m, o, hair ? { back: 0.02, front: 0.12, centre: g.centre, wide: false } : { back: 0.10, front: 0.08 }));
        hideRegions(m, garmentHides[slot], masks, coverKey);
      }
    }
  }

  covered(m, o, opts) {
    const k = m.geometry.uuid + '|' + o.url + '|' + (opts.back ?? '') + (opts.front ?? '');
    if (!this.coverCache.has(k)) {
      o.grid ||= triangleGrid(o.meshes.filter(opaque));
      this.coverCache.set(k, coverage(m, o.grid, opts));
      if (this.coverCache.size > 400) this.coverCache.delete(this.coverCache.keys().next().value);
    }
    return this.coverCache.get(k);
  }

  async playClip(url, name) {
    if (!this.mixer) return;
    const token = (this.clipToken = (this.clipToken || 0) + 1);
    this.mixer.stopAllAction();
    if (!url) { this.resetPose(); this.faceForward(); return; }
    const gltf = await this.load(url);
    if (token !== this.clipToken) return;
    const clip = (name && gltf.animations.find((a) => a.name === name)) || gltf.animations[0];
    if (!clip) return;
    const tracks = clip.tracks.filter((t) => this.bones.has(t.name.split('.')[0]) && !/^SKEL_ROOT\.position/.test(t.name));
    const c = new THREE.AnimationClip(clip.name, clip.duration, tracks);
    this.mixer.stopAllAction();
    this.mixer.clipAction(c).play();
    this.mixer.update(0);
    this.faceForward();
  }

  resetPose() {
    if (!this.base) return;
    this.base.traverse((o) => { if (o.userData.rest) { o.position.copy(o.userData.rest.p); o.quaternion.copy(o.userData.rest.q); o.scale.copy(o.userData.rest.s); } });
  }

  rememberRest() {
    this.base.traverse((o) => { o.userData.rest = { p: o.position.clone(), q: o.quaternion.clone(), s: o.scale.clone() }; });
  }

  faceForward() {
    if (!this.base) return;
    const spin = this.autoRotate ? this.root.rotation.y - (this.turn || 0) : 0;
    this.root.rotation.y = 0;
    this.root.updateMatrixWorld(true);
    const d = new THREE.Vector3();
    for (const s of ['L', 'R']) {
      const foot = this.bones.get(`SKEL_${s}_Foot`), toe = this.bones.get(`SKEL_${s}_Toe0`);
      if (foot && toe) d.add(toe.getWorldPosition(new THREE.Vector3()).sub(foot.getWorldPosition(new THREE.Vector3())));
    }
    d.setY(0);
    this.turn = d.lengthSq() > 1e-8 ? Math.atan2(-d.x, d.z) : 0;
    this.root.rotation.y = this.turn + spin;
  }

  frameCharacter() {
    const box = new THREE.Box3().setFromObject(this.root);
    if (box.isEmpty()) return;
    const h = box.max.y - box.min.y;
    this.controls.target.set(0, box.min.y + h * 0.55, 0);
    this.camera.position.set(0, box.min.y + h * 0.6, h * 2.3);
    this.controls.update();
  }

  // Camera presets at the character's own heights (bones in the current pose), so
  // a shorter character is framed as well as a taller one.
  focus(part) {
    this.root.updateMatrixWorld(true);
    const at = (bone, dy, fallback) => {
      const b = this.bones?.get(bone);
      return b ? b.getWorldPosition(new THREE.Vector3()).y + dy : fallback;
    };
    const presets = {
      head: [() => at('SKEL_Head', 0.05, 1.66), 1.1],
      top: [() => at('SKEL_Spine3', 0.08, 1.25), 2.0],
      bottom: [() => at('SKEL_L_Calf', 0.15, 0.65), 2.2],
      feet: [() => at('SKEL_L_Foot', 0.06, 0.15), 1.3],
      full: [() => at('SKEL_Pelvis', -0.02, 0.95), 4.2],
    };
    const [height, d] = presets[part] || presets.full;
    const y = height();
    const dir = this.camera.position.clone().sub(this.controls.target).setY(0).normalize();
    if (!dir.lengthSq()) dir.set(0, 0, 1);
    this.controls.target.set(0, y, 0);
    this.camera.position.set(dir.x * d, y + 0.05, dir.z * d);
    this.controls.update();
  }

  // Where a tattoo is on the body as it stands: the triangles whose middle its
  // picture covers (the nearest one to its centre for a very small one), kept to
  // the biggest piece in one (a picture that also lands on another island of
  // the layout does not count): their box, and the way they face. `t` is
  // { part, url, crop, W, H }.
  async tattooPlace(t) {
    const img = await this.bitmap(t.url);
    const S = Math.max(1, Math.min(8, Math.ceil(Math.max(t.crop[2], t.crop[3]) / 64))), mw = Math.max(1, Math.ceil(t.crop[2] / S)), mh = Math.max(1, Math.ceil(t.crop[3] / S));
    const g = new OffscreenCanvas(mw, mh).getContext('2d');
    g.drawImage(img, 0, 0, mw, mh);
    const a = g.getImageData(0, 0, mw, mh).data;
    const cx = t.crop[0] + t.crop[2] / 2, cy = t.crop[1] + t.crop[3] / 2;
    const tris = [];
    let nearest = null, best = Infinity;
    const p = [new THREE.Vector3(), new THREE.Vector3(), new THREE.Vector3()], e1 = new THREE.Vector3(), e2 = new THREE.Vector3();
    const corners = (m, v) => {
      const q = [0, 1, 2].map((k) => m.getVertexPosition(v[k], new THREE.Vector3()).applyMatrix4(m.matrixWorld));
      const n = new THREE.Vector3().crossVectors(e1.subVectors(q[1], q[0]), e2.subVectors(q[2], q[0]));
      return { q, n, area: n.length() / 2, mid: q[0].clone().add(q[1]).add(q[2]).divideScalar(3) };
    };
    for (const m of this.skinPart(t.part)) {
      // all the triangles, those under clothes too (hidden: see hideRegions)
      const uv = m.geometry.getAttribute(t.part === 'head' ? 'uv' : 'uv1');
      const idx = m.geometry.userData.fullIndex || m.geometry.index?.array;
      if (!uv) continue;
      const count = idx ? idx.length : uv.count;
      for (let i = 0; i + 2 < count; i += 3) {
        const v = [0, 1, 2].map((k) => (idx ? idx[i + k] : i + k));
        const fract = (x) => x - Math.floor(x); // the layout repeats (the legs span two tiles)
        const X = fract((uv.getX(v[0]) + uv.getX(v[1]) + uv.getX(v[2])) / 3) * t.W, Y = fract((uv.getY(v[0]) + uv.getY(v[1]) + uv.getY(v[2])) / 3) * t.H;
        const x = X - t.crop[0], y = Y - t.crop[1];
        if (x < 0 || y < 0 || x >= t.crop[2] || y >= t.crop[3]) {
          const d = (X - cx) ** 2 + (Y - cy) ** 2;
          if (d < best) { best = d; nearest = [m, v]; }
          continue;
        }
        const d = (X - cx) ** 2 + (Y - cy) ** 2;
        if (d < best) { best = d; nearest = [m, v]; }
        if (a[(Math.min(mh - 1, Math.floor(y / S)) * mw + Math.min(mw - 1, Math.floor(x / S))) * 4 + 3] < 64) continue;
        tris.push(corners(m, v));
      }
    }
    if (!tris.length && nearest) tris.push(corners(...nearest));
    if (!tris.length) return null;
    const total = tris.reduce((s, x) => s + x.area, 0);
    const mid = tris.reduce((s, x) => s.addScaledVector(x.mid, x.area), new THREE.Vector3()).divideScalar(total || 1);
    const facing = tris.reduce((s, x) => s.add(x.n), new THREE.Vector3());
    // the biggest piece in one: triangles joined through 4 cm cells
    const C = 0.04, key = (x, y, z) => `${x},${y},${z}`, cells = new Map();
    for (const x of tris) {
      const k = key(...x.mid.toArray().map((c) => Math.floor(c / C)));
      if (!cells.has(k)) cells.set(k, []);
      cells.get(k).push(x);
    }
    let biggest = [], most = 0;
    const seen = new Set();
    for (const start of cells.keys()) {
      if (seen.has(start)) continue;
      const group = [], queue = [start];
      seen.add(start);
      while (queue.length) {
        const k = queue.pop();
        group.push(...cells.get(k));
        const [x, y, z] = k.split(',').map(Number);
        for (let dx = -1; dx <= 1; dx++) for (let dy = -1; dy <= 1; dy++) for (let dz = -1; dz <= 1; dz++) {
          const n = key(x + dx, y + dy, z + dz);
          if (cells.has(n) && !seen.has(n)) { seen.add(n); queue.push(n); }
        }
      }
      const area = group.reduce((s, x) => s + x.area, 0);
      if (area > most) { most = area; biggest = group; }
    }
    const box = new THREE.Box3();
    for (const x of biggest) for (const q of x.q) box.expandByPoint(q);
    // a piece that wraps round (a sleeve, both sides) faces nowhere in particular: from the body's axis
    const dir = facing.length() / 2 > 0.35 * total ? facing.normalize() : new THREE.Vector3(mid.x, 0, mid.z).normalize();
    if (!dir.lengthSq()) dir.set(0, 0, 1);
    return { box, dir };
  }


  // The camera on a tattoo, square on. Not while the character spins.
  async showTattoo(t) {
    if (this.autoRotate || !this.base) return;
    this.root.updateMatrixWorld(true);
    const at = await this.tattooPlace(t);
    if (!at || this.autoRotate) return;
    const c = at.box.getCenter(new THREE.Vector3()), size = at.box.getSize(new THREE.Vector3());
    const d = THREE.MathUtils.clamp(Math.max(size.x, size.y, size.z) * 2.4, 0.7, 2.6);
    const dir = at.dir.clone();
    dir.y = Math.max(dir.y, 0) + 0.12;
    this.controls.target.copy(c);
    this.camera.position.copy(c).addScaledVector(dir.normalize(), d);
    this.controls.update();
  }

  screenshot() {
    this.renderer.render(this.scene, this.camera);
    return this.canvas.toDataURL('image/png');
  }
}
