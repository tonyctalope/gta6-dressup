import * as THREE from 'three';
import { Viewer, parseHides } from './viewer.js';

const qs = new URLSearchParams(location.search);
const char = qs.get('char');
const part = +(qs.get('part') || 0), parts = +(qs.get('parts') || 1);
const limit = +(qs.get('limit') || 0);
const only = qs.get('only') ? new RegExp(qs.get('only')) : null;
const SIZE = 256, SS = 2;
const YAW = 0.38, PITCH = 0.16;

const canvas = document.getElementById('view');
const viewer = new Viewer(canvas, { thumbs: true, texSize: 512 });
viewer.renderer.setPixelRatio(1);
viewer.renderer.setSize(SIZE * SS, SIZE * SS, false);
viewer.renderer.toneMappingExposure = 1.15;
viewer.scene.environmentIntensity = 0.7;
const cam = viewer.camera;
cam.aspect = 1;

const out = document.createElement('canvas');
out.width = out.height = SIZE;
const ctx = out.getContext('2d');

const log = (msg) => fetch('/log', { method: 'POST', body: `[${char} ${part}/${parts}] ${msg}` });

const SIDE = new THREE.Vector3(Math.sin(YAW) * Math.cos(PITCH), Math.sin(PITCH), Math.cos(YAW) * Math.cos(PITCH));

function frame(meshes, grow = 1, extra = null) {
  const box = new THREE.Box3();
  for (const m of meshes) box.expandByObject(m, true);
  if (box.isEmpty()) return false;
  if (grow !== 1) box.setFromCenterAndSize(box.getCenter(new THREE.Vector3()), box.getSize(new THREE.Vector3()).multiplyScalar(grow));
  if (extra) box.union(extra);
  return frameBox(box, SIDE);
}

// The camera on `dir` from the box's centre, as close as the box allows.
function frameBox(box, dir) {
  const c = box.getCenter(new THREE.Vector3());
  const up = new THREE.Vector3(0, 1, 0);
  const right = new THREE.Vector3().crossVectors(up, dir).normalize();
  const camUp = new THREE.Vector3().crossVectors(dir, right);
  const tan = Math.tan(THREE.MathUtils.degToRad(cam.fov / 2));
  let d = 0;
  const o = new THREE.Vector3();
  for (let i = 0; i < 8; i++) {
    o.set(i & 1 ? box.max.x : box.min.x, i & 2 ? box.max.y : box.min.y, i & 4 ? box.max.z : box.min.z).sub(c);
    const z = o.dot(dir);
    d = Math.max(d, z + Math.abs(o.dot(right)) / tan, z + Math.abs(o.dot(camUp)) / tan);
  }
  d *= 1.06;
  cam.position.copy(c).addScaledVector(dir, d);
  cam.near = Math.max(0.005, d * 0.05);
  cam.far = d * 4;
  cam.up.copy(up);
  cam.lookAt(c);
  cam.updateProjectionMatrix();
  return true;
}

async function shot() {
  viewer.renderer.render(viewer.scene, cam);
  ctx.clearRect(0, 0, SIZE, SIZE);
  ctx.imageSmoothingQuality = 'high';
  ctx.drawImage(canvas, 0, 0, SIZE, SIZE);
  return new Promise((r) => out.toBlob(r, 'image/webp', 0.86));
}

async function main() {
  const cat = await fetch(`data/${char}/catalog.json`).then((r) => r.json());
  const have = new Set(await fetch(`/existing?char=${char}`).then((r) => r.json()));
  await viewer.setBase(`data/${char}/base.glb`);
  viewer.rememberRest();
  viewer.faceForward();
  viewer.base.traverse((o) => { if (o.isMesh) o.visible = false; });
  viewer.root.updateMatrixWorld(true);
  viewer.setStrandColour(cat.strandColour);
  const face = [];
  viewer.base.traverse((o) => { if (o.isMesh && /_head_/.test(o.name.toLowerCase())) face.push(o); });
  const headBox = new THREE.Box3();
  for (const m of face) headBox.expandByObject(m, true);
  const jawBox = headBox.clone();
  jawBox.max.y = headBox.min.y + 0.7 * (headBox.max.y - headBox.min.y);
  const bare = cat.head?.bare && `data/tex/${cat.head.bare}.webp`;
  // tattoos are seen from any side: a light from the camera
  const lamp = new THREE.DirectionalLight(0xffffff, 0);
  viewer.scene.add(lamp, lamp.target);

  // The character's own underwear, as worn in the game under everything: the
  // body under it is not made to be seen.
  let undies = null;
  async function wearUndies() {
    if (undies) return;
    const byId = new Map(cat.items.map((x) => [x.id, x]));
    const hides = {};
    undies = [];
    for (const [slot, w] of Object.entries(cat.outfit)) {
      const it = byId.get(w.id);
      if (!it?.under || !it.glb || it.groom || it.tattoo) continue;
      const v = it.variants.find((x) => x.k === w.k) || it.variants[0];
      await viewer.setGarment(`u_${slot}`, `data/${char}/${v.glb || it.glb}`, v.tex, 'data/tex/', v);
      undies.push(`u_${slot}`);
      for (const [layer, set] of Object.entries(parseHides(it.hides))) {
        const h = (hides[layer] ||= new Set());
        for (const r of set) h.add(r);
      }
    }
    viewer.applyHides(hides, {}, { skin: undies });
  }
  const showUndies = (on) => { for (const k of undies || []) viewer.garments.get(k).object.visible = on; };

  // Tattoos: on the body in its underwear, square on, framed on what they cover.
  async function tattooShot(it) {
    const t = it.tattoo;
    const layer = { url: `data/${char}/${t.url}`, crop: t.crop, W: t.W, H: t.H };
    await wearUndies();
    showUndies(true);
    viewer.base.traverse((o) => { if (o.isMesh) o.visible = true; });
    await Promise.all([
      viewer.setSkinLayers('upper', t.part === 'upper' ? [layer] : []),
      viewer.setSkinLayers('lower', t.part === 'lower' ? [layer] : []),
      viewer.setHeadLayers(bare, t.part === 'head' ? [layer] : []),
    ]);
    viewer.root.updateMatrixWorld(true);
    const at = await viewer.tattooPlace({ ...t, url: layer.url });
    let blob = null;
    if (at) {
      const size = at.box.getSize(new THREE.Vector3()).multiplyScalar(1.3).max(new THREE.Vector3(0.08, 0.08, 0.08));
      at.box.setFromCenterAndSize(at.box.getCenter(new THREE.Vector3()), size);
      at.dir.y += 0.12; // a little from above
      frameBox(at.box, at.dir.normalize());
      lamp.intensity = 1.2;
      lamp.position.copy(cam.position);
      lamp.target.position.copy(at.box.getCenter(new THREE.Vector3()));
      blob = await shot();
      lamp.intensity = 0;
    }
    viewer.base.traverse((o) => { if (o.isMesh) o.visible = false; });
    showUndies(false);
    return blob;
  }

  // Hair, beard, brows, lashes: on the head, with the painted under-layer.
  async function groomShot(it, v) {
    for (const m of face) m.visible = true;
    const overlay = 'overlay' in v ? v.overlay : it.overlay; // a dye paints the scalp in its colour
    await viewer.setHeadLayers(bare, overlay ? [`data/tex/${overlay}.webp`] : []);
    viewer.removeGarment('t');
    let meshes = [];
    if (it.glb) {
      await viewer.setGarment('t', `data/${char}/${it.glb}`);
      if (v.colours) await viewer.setStrandColours('t', `data/${char}/${v.colours}`, v.meshes);
      meshes = viewer.garments.get('t')?.meshes || [];
    }
    viewer.root.updateMatrixWorld(true);
    // hair: the whole head; beard: jaw and mouth; brows and lashes: the eyes
    const ok = it.slot === 'hair' || !meshes.length ? frame(meshes.length ? [...meshes] : face, 1, headBox)
      : it.slot === 'beard' ? frame(meshes, 1.1, jawBox)
      : frame(meshes, it.slot === 'brows' ? 1.35 : 1.25);
    const blob = ok ? await shot() : null;
    for (const m of face) m.visible = false;
    return blob;
  }

  const items = cat.items.filter((it) => !only || only.test(it.id)).filter((_, i) => i % parts === part).slice(0, limit || undefined);
  const todo = items.map((it) => [it, it.variants.filter((v) => !have.has(`${it.id}~${v.k}`))]).filter(([, vs]) => vs.length);
  const total = todo.reduce((n, [, vs]) => n + vs.length, 0);
  await log(`start: ${total} images, ${todo.length} items`);
  let n = 0, t0 = performance.now();
  for (const [it, vs] of todo) {
    try {
      viewer.removeGarment('t');
      if (it.tattoo) {
        const blob = await tattooShot(it);
        if (!blob) { await log(`empty ${it.id}`); continue; }
        await fetch(`/thumb/${char}/${it.id}~0.webp`, { method: 'POST', body: blob });
        n++;
        continue;
      }
      if (it.groom) {
        for (const v of vs) {
          const blob = await groomShot(it, v);
          if (!blob) { await log(`empty ${it.id}`); break; }
          await fetch(`/thumb/${char}/${it.id}~${v.k}.webp`, { method: 'POST', body: blob });
          n++;
        }
        continue;
      }
      for (const v of vs) {
        await viewer.setGarment('t', `data/${char}/${v.glb || it.glb}`, v.tex, 'data/tex/', v);
        const g = viewer.garments.get('t');
        viewer.root.updateMatrixWorld(true);
        if (!g || !frame(g.meshes)) { await log(`empty ${it.id}`); break; }
        const blob = await shot();
        await fetch(`/thumb/${char}/${it.id}~${v.k}.webp`, { method: 'POST', body: blob });
        n++;
      }
    } catch (e) {
      await log(`error ${it.id}: ${e && e.message}`);
    }
    if (n && (n % 100 < vs.length || n === total)) {
      const s = (performance.now() - t0) / 1000;
      await log(`${n}/${total} ${(s / n).toFixed(2)} s/image`);
    }
  }
  await fetch(`/done?char=${char}&part=${part}`, { method: 'POST', body: String(n) });
}

main().catch((e) => log('fatal ' + (e && e.stack)).then(() => fetch(`/done?char=${char}&part=${part}`, { method: 'POST', body: 'fatal' })));
