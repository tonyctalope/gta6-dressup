import { Viewer, parseHides } from './viewer.js';

const $ = (s) => document.querySelector(s);
const el = (tag, props = {}, ...kids) => {
  const e = Object.assign(document.createElement(tag), props);
  for (const k of kids) if (k != null) e.append(k);
  return e;
};
const DATA = 'data/';
const THUMB_LIMIT = 10;

const viewer = new Viewer($('#view'));
window.viewer = viewer;

const state = {
  char: null,
  byId: new Map(),
  worn: new Map(),
  cat: 'top',
  search: '',
  gameOnly: (() => { try { return localStorage.getItem('dressup.gameOnly') !== '0'; } catch { return true; } })(),
  sort: (() => { try { return localStorage.getItem('dressup.sort') || 'name'; } catch { return 'name'; } })(),
  colour: null, // a colour family of the filter, or none
  styleSel: new Map(), // garment group -> the way of wearing it shown on its card
  clip: null,
  hair: true,
  expanded: new Set(),
};

// The colour filter's families (the catalogue gives each clothing colour one).
const FAMILIES = [['noir', '#1b1b1d'], ['gris', '#8b8f97'], ['blanc', '#f1f1ec'], ['beige', '#d6c29c'], ['marron', '#7b5234'],
  ['rouge', '#c3352b'], ['rose', '#e48db0'], ['orange', '#e9802a'], ['jaune', '#efc532'], ['vert', '#4c8a3b'],
  ['bleu', '#2f6cc0'], ['violet', '#8b46ad'], ['doré', '#d2ac3a'], ['argenté', '#c6cad1']];
const PLAYERS = { player_story000_01: 'Jason', player_story000_00: 'Lucia' };
// A style that says something on its own: « version 2 » only means something beside « version 1 ».
const styleText = (it) => (it.style && !/^(version \d+|standard)$/.test(it.style) ? it.style : '');

let busyCount = 0;
function busy(on) {
  busyCount += on ? 1 : -1;
  $('#busy').hidden = busyCount <= 0;
}
function toast(msg) {
  const t = $('#toast');
  t.textContent = msg;
  t.hidden = false;
  clearTimeout(toast.t);
  toast.t = setTimeout(() => { t.hidden = true; }, 2200);
}

const money = (n) => '$' + n.toLocaleString('fr-FR');
function swatchBg(sw) {
  if (!sw || !sw.length) return '#555';
  if (sw.length === 1) return sw[0];
  const step = 100 / sw.length;
  return `conic-gradient(${sw.map((c, i) => `${c} ${i * step}% ${(i + 1) * step}%`).join(',')})`;
}
const variantOf = (item, k) => item.variants.find((v) => v.k === k) || item.variants[0];

let own = new Set();
function ownColours(cat) {
  own = new Set([...(cat.outfits || []).flatMap((o) => o.parts), ...Object.values(cat.outfit || {})].map((x) => `${x.id}~${x.k}`));
}
const obtainable = (it, v) => v.sold || v.own || v.listed || own.has(`${it.id}~${v.k}`);
// the colour filter is for clothes: hair dyes and tattoos have their own names
const coloured = (it) => !it.tattoo && !it.groom;
const gameVariants = (it) => (state.gameOnly ? it.variants.filter((v) => obtainable(it, v)) : it.variants);
const shownVariants = (it) => (state.colour && coloured(it) ? gameVariants(it).filter((v) => v.fam === state.colour) : gameVariants(it));
const shownItem = (it) => shownVariants(it).length > 0;

const thumbUrl = (it, v) => `${DATA}${state.char.id}/thumbs/${it.id}~${v.k}.webp`;
function thumb(it, v, className = 'th-img') {
  const img = el('img', { className, src: thumbUrl(it, v), alt: '', loading: 'lazy', decoding: 'async', draggable: false });
  img.onerror = () => img.replaceWith(el('span', { className: 'dot ' + className, style: `background:${swatchBg(v.sw)}` }));
  return img;
}

function conflicts(a, b) {
  if (a.slot === b.slot) return true;
  return (a.blocks || []).includes(b.slot) || (b.blocks || []).includes(a.slot);
}

// Undo and redo: the outfits before each change, in the order things were put on.
const hist = { past: [], future: [] };
const snap = () => [...state.worn.values()].map((w) => ({ id: w.id, k: w.k }));
const sameOutfit = (a, b) => a.length === b.length && a.every((w, i) => w.id === b[i].id && w.k === b[i].k);
function remember() {
  const now = snap();
  if (!hist.past.length || !sameOutfit(hist.past[hist.past.length - 1], now)) hist.past.push(now);
  if (hist.past.length > 100) hist.past.shift();
  hist.future.length = 0;
  renderUndo();
}
function step(from, to) {
  const now = snap();
  let o;
  do o = from.pop(); while (o && sameOutfit(o, now)); // a click that changed nothing is no step
  if (!o) return;
  to.push(now);
  setOutfit(o, { record: false });
  renderUndo();
}
const undo = () => step(hist.past, hist.future);
const redo = () => step(hist.future, hist.past);
function renderUndo() {
  $('#b-undo').disabled = !hist.past.length;
  $('#b-redo').disabled = !hist.future.length;
}

async function wear(item, k, { quiet = false } = {}) {
  if (!quiet) remember();
  for (const [slot, w] of [...state.worn]) {
    const it = state.byId.get(w.id);
    if (it && it.id !== item.id && conflicts(it, item)) { state.worn.delete(slot); viewer.cancel(slot); }
  }
  const v = variantOf(item, k);
  state.worn.set(item.slot, { id: item.id, k: v.k });
  if (!quiet) { renderAll(); saveHash(); }
  busy(true);
  try {
    if (item.tattoo) {
      updateSkin();
      // the camera on it: a tattoo on the back or an arm is not seen from the front
      if (!quiet) viewer.showTattoo({ ...item.tattoo, url: DATA + state.char.id + '/' + item.tattoo.url });
    } else if (item.groom) {
      updateHead();
      if (item.glb) {
        await viewer.setGarment(item.slot, DATA + state.char.id + '/' + item.glb);
        // a barber dye recolours the same strands
        const w = state.worn.get(item.slot);
        if (w && w.id === item.id && w.k === v.k) {
          await viewer.setStrandColours(item.slot, v.colours && DATA + state.char.id + '/' + v.colours, v.meshes);
        }
      } else viewer.cancel(item.slot);
    } else {
      await viewer.setGarment(item.slot, DATA + state.char.id + '/' + (v.glb || item.glb), v.tex, DATA + 'tex/', v);
    }
  } catch (e) {
    console.error(e);
    toast('Impossible de charger ' + item.label);
  } finally { busy(false); }
  updateBody();
}

function unwear(slot) {
  remember();
  state.worn.delete(slot);
  viewer.cancel(slot);
  if (GROOM_SLOTS.includes(slot)) updateHead();
  if (slot.startsWith('tattoo_')) updateSkin();
  updateBody();
  renderAll();
  saveHash();
}

const GROOM_SLOTS = ['hair', 'beard', 'brows', 'lashes'];

// The worn tattoos of a skin part, as layers for viewer.setSkinLayers, in the order they were put on.
function tattooLayers(part) {
  return [...state.worn.values()].map((w) => state.byId.get(w.id)?.tattoo).filter((t) => t && t.part === part)
    .map((t) => ({ url: DATA + state.char.id + '/' + t.url, crop: t.crop, W: t.W, H: t.H }));
}

// Head texture: bare skin + its tattoos + the under-layers of the worn hair, beard and brows.
function updateHead() {
  const bare = state.char.head?.bare;
  if (!bare) return;
  const overlays = GROOM_SLOTS.map((s) => state.worn.get(s)).map((w) => {
    const it = w && state.byId.get(w.id);
    const v = it && variantOf(it, w.k);
    return v && 'overlay' in v ? v.overlay : it?.overlay; // a dye has its own scalp paint
  }).filter(Boolean).map((h) => DATA + 'tex/' + h + '.webp');
  viewer.setHeadLayers(DATA + 'tex/' + bare + '.webp', [...tattooLayers('head'), ...overlays]);
}

// Tattoos on the body and the head, once per frame however many change.
function updateSkin() {
  if (updateSkin.queued) return;
  updateSkin.queued = requestAnimationFrame(() => {
    updateSkin.queued = 0;
    viewer.setSkinLayers('upper', tattooLayers('upper'));
    viewer.setSkinLayers('lower', tattooLayers('lower'));
    updateHead();
  });
}

const wornGrooms = () => [...state.worn.values()].filter((w) => state.byId.get(w.id)?.groom);
const wornTattoos = () => [...state.worn.values()].filter((w) => state.byId.get(w.id)?.tattoo);
// what stays on whatever the clothes: the barber's work and the tattoos
const wornBody = () => [...wornGrooms(), ...wornTattoos()];

async function setOutfit(list, { record = true } = {}) {
  if (record) remember();
  for (const slot of [...state.worn.keys()]) viewer.cancel(slot);
  state.worn.clear();
  const items = list.map((w) => [state.byId.get(w.id), w.k]).filter(([i]) => i);
  for (const [it, k] of items) state.worn.set(it.slot, { id: it.id, k: variantOf(it, k).k });
  renderAll();
  saveHash();
  updateBody();
  updateHead();
  updateSkin();
  await Promise.all(items.map(([it, k]) => wear(it, k, { quiet: true })));
  renderAll();
}

const hidesOf = new Map();
function parsedHides(it) {
  if (!hidesOf.has(it.id)) hidesOf.set(it.id, parseHides(it.hides));
  return hidesOf.get(it.id);
}

function updateBody() {
  const hides = {};
  let helmet = false;
  const worn = [...state.worn.entries()].map(([slot, w]) => [slot, state.byId.get(w.id)]).filter(([, i]) => i);
  for (const [, it] of worn) {
    for (const [layer, set] of Object.entries(parsedHides(it))) {
      const s = (hides[layer] ||= new Set());
      for (const r of set) s.add(r);
    }
    if (/^(helmet|masksdiving|wrapbalaclava|camerahelmet)/.test(it.id)) helmet = true;
  }
  const garmentHides = {};
  for (const [slot, it] of worn) {
    if (!it.layer) continue;
    const s = new Set();
    for (const [, other] of worn) {
      if (other === it) continue;
      for (const r of parsedHides(other)[it.layer] || []) s.add(r);
    }
    if (s.size) garmentHides[slot] = s;
  }
  const covers = {};
  const clothes = worn.filter(([, o]) => o.rank != null);
  for (const [slot, it] of clothes) {
    const over = clothes.filter(([, o]) => o.rank > it.rank).map(([s]) => s);
    if (over.length) covers[slot] = over;
  }
  covers.skin = clothes.map(([s]) => s);
  const hats = worn.filter(([, o]) => o.cat === 'hats').map(([s]) => s);
  if (hats.length) covers.hair = hats;
  const dbg = new URLSearchParams(location.search);
  if (dbg.has('nocover')) for (const k of Object.keys(covers)) if (k !== 'skin') delete covers[k];
  if (dbg.has('nomask')) for (const k of Object.keys(garmentHides)) delete garmentHides[k];
  viewer.applyHides(hides, garmentHides, covers);
  const hair = viewer.garments.get('hair');
  if (hair) hair.object.visible = state.hair && !helmet;
}

function defaultOutfit() {
  return Object.values(state.char.outfit).map((o) => ({ id: o.id, k: o.k }));
}

function randomOutfit() {
  const pick = (cat, p = 1) => {
    if (Math.random() > p) return null;
    const pool = state.char.items.filter((i) => (i.slot === cat || i.cat === cat) && shownItem(i));
    if (!pool.length) return null;
    const it = pool[Math.floor(Math.random() * pool.length)];
    const vs = shownVariants(it);
    return { id: it.id, k: vs[Math.floor(Math.random() * vs.length)].k };
  };
  const under = Object.values(state.char.outfit).filter((o) => o.under && !state.byId.get(o.id)?.groom && !state.byId.get(o.id)?.tattoo).map((o) => ({ id: o.id, k: o.k }));
  under.push(...wornBody());
  const r = Math.random();
  const tops = r < 0.5 ? [pick('tee')] : r < 0.7 ? [pick('tee'), pick('shirt')] : r < 0.85 ? [pick('shirt')] : [pick('tee', 0.5), pick('sweat')];
  const body = Math.random() < 0.12 ? [pick('full')] : [...tops, pick('bottom')];
  return [...under, ...body, pick('shoes'), pick('outer', 0.35), pick('hats', 0.3), pick('eyes', 0.3),
    pick('watches', 0.3), pick('jewellery', 0.3)].filter(Boolean);
}

let lastHash = '';
function saveHash() {
  const o = [...state.worn.values()].map((w) => `${w.id}~${w.k}`).join(',');
  lastHash = `#${state.char.id}/${o}`;
  history.replaceState(null, '', lastHash);
}
// An address typed, pasted or picked from history: put that outfit on.
window.addEventListener('hashchange', () => {
  if (!index || location.hash === lastHash) return;
  const h = readHash();
  if (!h || !index.characters.some((c) => c.id === h.char)) return;
  if (h.char !== state.char?.id) loadChar(h.char, h.worn);
  else setOutfit(h.worn.length ? h.worn : defaultOutfit());
});
function readHash() {
  const m = location.hash.slice(1).split('/');
  if (!m[0]) return null;
  return { char: m[0], worn: (m[1] || '').split(',').filter(Boolean).map((x) => { const [id, k] = x.split('~'); return { id, k: +k }; }) };
}

function renderWho(index) {
  const who = $('#who');
  who.replaceChildren(...index.characters.map((c) => el('button', {
    textContent: c.label,
    className: state.char?.id === c.id ? 'on' : '',
    onclick: () => { if (state.char?.id !== c.id) loadChar(c.id); },
  })));
}

const GROUPS = { barber: 'Barbier', tattoo: 'Tatouages' };

function renderCats() {
  const nav = $('#cats');
  const q = query();
  nav.replaceChildren(...state.char.categories.flatMap((c, i, all) => {
    const head = c.group && c.group !== all[i - 1]?.group ? [el('div', { className: 'group', textContent: GROUPS[c.group] || c.group })] : [];
    const worn = [...state.worn.values()].map((w) => state.byId.get(w.id)).filter((i) => i && i.cat === c.id);
    const n = countIn(c.id, q);
    const btn = el('button', {
      className: (state.cat === c.id ? 'on' : '') + (q && !n ? ' none' : ''),
      onclick: () => { state.cat = c.id; renderCats(); renderList(); listToTop(); },
    },
    el('span', { textContent: c.label }),
    el('span', { className: 'dots' }, ...worn.map((i) => el('span', { className: 'dot sm', style: `background:${swatchBg(variantOf(i, state.worn.get(i.slot).k).sw)}` }))),
    el('span', { className: 'n', textContent: n }));
    return [...head, btn];
  }));
}

function renderWorn() {
  const ul = $('#worn');
  const rows = [];
  let total = 0;
  const cats = state.char.categories.map((c) => c.id);
  const worn = [...state.worn.entries()].map(([slot, w]) => [slot, state.byId.get(w.id), w.k]).filter(([, i]) => i)
    .sort((a, b) => cats.indexOf(a[1].cat) - cats.indexOf(b[1].cat));
  for (const [slot, it, k] of worn) {
    const v = variantOf(it, k);
    if (v.sold && v.price) total += v.price;
    rows.push(el('li', {},
      thumb(it, v, 'mini'),
      el('span', { className: 'nm', textContent: it.label + (styleText(it) ? ' · ' + styleText(it) : ''), title: it.id, onclick: () => {
        if (!itemMatches(it, query())) { state.search = ''; $('#search').value = ''; }
        if (state.colour && coloured(it) && v.fam !== state.colour) state.colour = null; // or its card is not there
        if (it.tattoo) state.expanded.add('tattoos:' + it.label); // unfold its card to show it
        state.cat = it.cat; renderCats(); renderList(it.group || it.id);
      } }),
      v.sold && v.price ? el('span', { className: 'pr', textContent: money(v.price) }) : null,
      el('button', { className: 'x', textContent: '×', title: 'Enlever', onclick: () => unwear(slot) })));
  }
  ul.replaceChildren(...(rows.length ? rows : [el('li', { className: 'empty', textContent: 'Rien' })]));
  $('#total').textContent = total ? 'magasin : ' + money(total) : '';
}

// Search ignores case and accents; it reads names, ways of wearing, colours, barber descriptions and dyes.
const fold = (s) => s.normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase();
const query = () => fold(state.search.trim());
const hayOf = new WeakMap();
function itemMatches(it, q) {
  if (!q) return true;
  let hay = hayOf.get(it);
  if (!hay) {
    hay = fold([it.label, it.style || '', it.id, it.num || '', it.desc || '', it.tattoo ? 'tatouage ' + (catLabel(it.cat) || '') : '',
      ...it.variants.map((v) => [v.tagfr, v.dye].filter(Boolean).join(' '))].join(' '));
    hayOf.set(it, hay);
  }
  return q.split(/\s+/).every((w) => hay.includes(w));
}
const catLabel = (id) => state.char.categories.find((c) => c.id === id)?.label;
// cards, not items: the ways of wearing a garment share one
const countIn = (catId, q) => new Set(state.char.items.filter((i) => i.cat === catId && shownItem(i) && itemMatches(i, q)).map((i) => i.group || i.id)).size;

// Back to the first card. On phones the page scrolls rather than the list.
function listToTop() {
  $('#list').scrollTop = 0;
  const head = $('#right header');
  if (getComputedStyle($('#right')).display === 'contents' && head.getBoundingClientRect().top < $('#cats').getBoundingClientRect().bottom) {
    head.scrollIntoView({ block: 'start' });
  }
}

function renderList(scrollTo) {
  hideTip(); // the card under the pointer is about to be replaced
  const c = state.char.categories.find((x) => x.id === state.cat);
  $('#cat-title').textContent = c ? c.label : '';
  const q = query();
  renderColours(q);
  const items = state.char.items.filter((i) => i.cat === state.cat && shownItem(i) && itemMatches(i, q));
  const list = $('#list');
  if (!items.length) {
    const elsewhere = q ? state.char.categories.map((x) => [x, countIn(x.id, q)]).filter(([, n]) => n) : [];
    const colour = state.colour && state.char.items.some((i) => i.cat === state.cat && coloured(i)) ? state.colour : null;
    list.replaceChildren(el('div', { className: 'empty' },
      q ? `Rien ici pour « ${state.search.trim()} »${colour ? ' en ' + colour : ''}.` : colour ? `Rien en ${colour} ici.` : 'Aucun article.',
      colour ? el('div', { className: 'elsewhere' }, el('button', { className: 'link', textContent: 'Toutes les couleurs', onclick: () => setColour(null) })) : null,
      elsewhere.length ? el('div', { className: 'elsewhere' }, 'Dans : ', ...elsewhere.map(([x, n]) => el('button', {
        className: 'link', textContent: `${x.label} (${n})`,
        onclick: () => { state.cat = x.id; renderCats(); renderList(); listToTop(); },
      }))) : null));
    return;
  }
  const frag = document.createDocumentFragment();
  if (items[0].tattoo) tattooCards(items, frag);
  else {
    // the ways of wearing one garment (open, tucked, hood up …) are one card
    const cards = [];
    for (const it of items) {
      const last = cards[cards.length - 1];
      if (it.group && last && last[0].group === it.group) last.push(it);
      else cards.push([it]);
    }
    for (const members of sortCards(cards)) frag.append(garmentCard(members));
  }
  // keep keyboard focus on the same thumbnail across the redraw
  const focused = list.contains(document.activeElement) ? document.activeElement.dataset.key : null;
  list.replaceChildren(frag);
  if (focused) list.querySelector(`[data-key="${CSS.escape(focused)}"]`)?.focus({ preventScroll: true });
  if (scrollTo) document.getElementById('it-' + scrollTo)?.scrollIntoView({ block: 'center' });
}

const priceRange = (pairs) => {
  const prices = pairs.filter(([, v]) => v.sold && v.price).map(([, v]) => v.price);
  if (!prices.length) return '';
  const lo = Math.min(...prices), hi = Math.max(...prices);
  return lo === hi ? money(lo) : `${money(lo)} – ${money(hi)}`;
};

// Cards (lists of items) in the chosen order; the list is by name already.
function sortCards(cards) {
  if (state.sort === 'name') return cards;
  // by what the card shows: the way of wearing it on display
  const key = (members) => {
    const vs = shownVariants(pickStyle(members));
    if (state.sort === 'sold') return vs.some((v) => v.sold) ? 0 : 1;
    const p = vs.filter((v) => v.sold && v.price).map((v) => v.price);
    if (!p.length) return Infinity; // no known price: last
    return state.sort === 'asc' ? Math.min(...p) : -Math.max(...p);
  };
  return cards.map((c, i) => [key(c), i, c]).sort((a, b) => a[0] - b[0] || a[1] - b[1]).map((x) => x[2]);
}

// The way of wearing a garment its card shows: the one worn, else the one picked, else the one with most colours.
function pickStyle(members) {
  return members.find((m) => state.worn.get(m.slot)?.id === m.id)
    || members.find((m) => m.id === state.styleSel.get(m.group))
    || members.reduce((a, b) => (shownVariants(b).length > shownVariants(a).length ? b : a));
}

// Another way of wearing it, in the same colour when the shop item has one there.
function wearStyle(m, from) {
  state.styleSel.set(m.group, m.id);
  const vs = shownVariants(m);
  let v = vs[0] || m.variants[0];
  const w = state.worn.get(from.slot);
  if (w && w.id === from.id) {
    const cur = variantOf(from, w.k);
    const shop = new Set(cur.items || [cur.item]);
    v = vs.find((x) => (x.items || [x.item]).some((h) => shop.has(h))) || vs.find((x) => x.tagfr && x.tagfr === cur.tagfr) || v;
  }
  wear(m, v.k);
}

function garmentCard(members) {
  const it = pickStyle(members);
  const w = state.worn.get(it.slot);
  const wornHere = w && w.id === it.id;
  const vs = shownVariants(it);
  const card = el('div', { className: 'card' + (wornHere ? ' worn' : ''), id: 'it-' + (it.group || it.id) },
    el('div', { className: 't', onclick: () => (wornHere ? unwear(it.slot) : wear(it, (vs[0] || it.variants[0]).k)) },
      el('b', { textContent: it.label }),
      it.num ? el('span', { className: 'num', textContent: 'n° ' + (+it.num + 1) }) : null,
      el('span', { className: 'p', textContent: priceRange(vs.map((v) => [it, v])) })),
    el('div', { className: 'sub', textContent: [
      members.length < 2 ? styleText(it) : null,
      ...(it.groom ? [it.desc, it.glb ? null : 'peinte sur le crâne', vs.length > 1 ? `${vs.length} couleurs` : null]
        : [`${vs.length} couleur${vs.length > 1 ? 's' : ''}`]),
      wornHere ? 'porté' : null].filter(Boolean).join(' · ') }));
  if (members.length > 1) {
    card.append(el('div', { className: 'styles', role: 'group', ariaLabel: 'Façons de le porter' }, ...members.map((m) => {
      const b = el('button', { className: m === it ? 'on' : '', textContent: m.style, onclick: () => (m === it && wornHere ? null : wearStyle(m, it)) });
      b.setAttribute('aria-pressed', m === it);
      return b;
    })));
  }
  card.append(swatches(it.id, vs.map((v) => [it, v]), 'Voir toutes les couleurs'));
  return card;
}

// Colour dots for the clothes of this category: the families it has, whatever the one picked.
function renderColours(q) {
  const box = $('#colours');
  const its = state.char.items.filter((i) => i.cat === state.cat && coloured(i) && itemMatches(i, q));
  const have = new Set(its.flatMap((i) => gameVariants(i).map((v) => v.fam)));
  box.hidden = !its.length;
  if (!its.length) return box.replaceChildren();
  box.replaceChildren(...FAMILIES.filter(([f]) => have.has(f) || f === state.colour).map(([f, css]) => {
    const b = el('button', { className: 'dot' + (state.colour === f ? ' on' : ''), title: f, style: `background:${css}`,
      onclick: () => setColour(state.colour === f ? null : f) });
    b.setAttribute('aria-label', f);
    b.setAttribute('aria-pressed', state.colour === f);
    return b;
  }), state.colour ? el('button', { className: 'clear', textContent: state.colour + ' ×', title: 'Toutes les couleurs', onclick: () => setColour(null) }) : '');
}

function setColour(f) {
  state.colour = f;
  renderCats();
  renderList();
  listToTop();
}

// The thumbnails of a card: [item, variant] pairs, folded past THUMB_LIMIT.
function swatches(key, pairs, moreTitle) {
  const sw = el('div', { className: 'sw' });
  const open = state.expanded.has(key) || pairs.length <= THUMB_LIMIT;
  const shown = open ? pairs : pairs.slice(0, THUMB_LIMIT - 1);
  for (const [it, v] of shown) {
    const w = state.worn.get(it.slot);
    const on = !!w && w.id === it.id && w.k === v.k;
    const b = el('button', {
      className: 'th' + (v.sold ? ' sold' : '') + (on ? ' on' : ''),
      // a tattoo is put on and taken off by its picture, as any number can be worn
      onclick: () => (it.tattoo && on ? unwear(it.slot) : wear(it, v.k)),
    }, thumb(it, v));
    if (it.tattoo) b.id = 'it-' + it.id;
    // a name for screen readers and keyboard users, who also get the tooltip on focus
    b.setAttribute('aria-label', [it.label + (it.num ? ' n° ' + (+it.num + 1) : ''), v.dye || v.tagfr,
      v.sold ? (v.price ? money(v.price) : 'vendu') : null].filter(Boolean).join(', '));
    b.setAttribute('aria-pressed', on);
    b.dataset.key = `${it.id}~${v.k}`;
    b.addEventListener('pointerenter', (e) => showTip(e, it, v));
    b.addEventListener('pointerleave', hideTip);
    b.addEventListener('focus', (e) => { if (e.target.matches(':focus-visible')) showTip(e, it, v); });
    b.addEventListener('blur', hideTip);
    sw.append(b);
  }
  if (pairs.length > shown.length) {
    sw.append(el('button', { className: 'th more', textContent: `+${pairs.length - shown.length}`, title: moreTitle, onclick: () => { state.expanded.add(key); renderList(); } }));
  } else if (state.expanded.has(key) && pairs.length > THUMB_LIMIT) {
    sw.append(el('button', { className: 'th more', textContent: 'moins', onclick: () => { state.expanded.delete(key); renderList(); } }));
  }
  return sw;
}

// Tattoos: one card per place (« Bas du dos »), each tattoo a thumbnail.
function tattooCards(items, frag) {
  const groups = new Map();
  for (const it of items) {
    if (!groups.has(it.label)) groups.set(it.label, []);
    groups.get(it.label).push(it);
  }
  for (const [label, its] of groups) {
    let pairs = its.map((it) => [it, shownVariants(it)[0] || it.variants[0]]);
    // by price inside the place, unknown prices last
    if (state.sort === 'asc' || state.sort === 'desc') {
      const key = ([, v]) => (v.price ? (state.sort === 'asc' ? v.price : -v.price) : Infinity);
      pairs = pairs.map((p, i) => [key(p), i, p]).sort((a, b) => a[0] - b[0] || a[1] - b[1]).map((x) => x[2]);
    }
    const worn = its.filter((it) => state.worn.has(it.slot)).length;
    const own = its.filter((it) => it.variants.some((v) => v.own)).length;
    const card = el('div', { className: 'card' + (worn ? ' worn' : '') },
      el('div', { className: 't static' },
        el('b', { textContent: label }),
        el('span', { className: 'p', textContent: priceRange(pairs) })),
      el('div', { className: 'sub', textContent: [`${its.length} tatouage${its.length > 1 ? 's' : ''}`,
        own ? `dont ${own} du personnage` : null,
        worn ? `${worn} porté${worn > 1 ? 's' : ''}` : null].filter(Boolean).join(' · ') }));
    card.append(swatches('tattoos:' + label, pairs, 'Voir tous les tatouages'));
    frag.append(card);
  }
}

function showTip(e, it, v) {
  const tip = $('#tip');
  const big = el('img', { className: 'big', src: thumbUrl(it, v), alt: '' });
  big.onerror = () => big.remove();
  const lines = [big, el('b', { textContent: it.label + (it.num ? ' n° ' + (+it.num + 1) : '') })];
  if (styleText(it)) lines.push(el('div', { textContent: styleText(it)[0].toUpperCase() + styleText(it).slice(1) }));
  if (v.tagfr) lines.push(el('div', { textContent: 'Couleur : ' + v.tagfr }));
  if (it.tattoo) {
    lines.push(el('div', { className: 'm', textContent: v.sold ? 'Vendu ' + soldAt(v, 'au salon de tatouage') + (v.price ? ' · ' + money(v.price) : '')
      : v.own ? 'Tatouage du personnage dans le jeu' : 'Pas vendu' }));
    if (v.own && v.sold) lines.push(el('div', { className: 'm', textContent: 'Porté aussi par le personnage dans le jeu' }));
  } else if (it.groom) {
    if (it.desc) lines.push(el('div', { textContent: it.desc }));
    if (v.dye) lines.push(el('div', { textContent: 'Teinture : ' + v.dye }));
    lines.push(el('div', { className: 'm', textContent: v.sold ? 'Vendu ' + soldAt(v, 'chez le barbier') + (v.price ? ' · à partir de ' + money(v.price) : '')
      : v.listed ? 'Proposé ' + soldAt(v, 'chez le barbier') + ' (prix absent des données)' : v.own ? 'Porté par le personnage dans le jeu'
      : 'Pas vendu dans cette couleur' }));
    if (v.own && (v.sold || v.listed)) lines.push(el('div', { className: 'm', textContent: 'Porté aussi par le personnage dans le jeu' }));
  } else lines.push(el('div', { className: 'm', textContent: v.sold ? 'Vendu ' + soldAt(v, 'en magasin') + (v.price ? ' · ' + money(v.price) : '')
    : own.has(`${it.id}~${v.k}`) ? 'Porté par le personnage dans le jeu' : 'Pas obtenable : porté seulement par des PNJ' }));
  const who = wearers(it, v);
  if (who) lines.push(el('div', { className: 'm', textContent: 'Porté dans le jeu par ' + who }));
  tip.replaceChildren(...lines);
  tip.hidden = false;
  const r = e.currentTarget.getBoundingClientRect();
  const list = $('#list').getBoundingClientRect();
  tip.style.left = Math.max(8, list.left - 292) + 'px';
  tip.style.top = Math.max(8, Math.min(r.top - 40, innerHeight - 380)) + 'px';
}
function hideTip() { $('#tip').hidden = true; }

// Where a colour is sold: the shops' own (English) names, from the catalogue. A chain
// that shares its stock sells it in all its shops; the sunglasses stands are in most
// shops. Without names, the kind of shop.
function soldAt(v, fallback) {
  if (v.most) return 'dans la plupart des magasins';
  const s = v.shops || [];
  if (!s.length) return fallback;
  const and = (xs) => (xs.length > 1 ? xs.slice(0, -1).join(', ') + ' et ' + xs[xs.length - 1] : xs[0]);
  const at = s.filter((x) => !x.every && !x.oneOf).map((x) => x.name);
  const every = s.filter((x) => x.every).map((x) => x.name);
  const oneOf = s.filter((x) => x.oneOf).map((x) => x.name);
  const shown = at.length > 4 ? [...at.slice(0, 3), `${at.length - 3} autres boutiques`] : at;
  return [shown.length ? 'chez ' + and(shown) : null,
    every.length ? 'dans tous les ' + and(every) : null,
    oneOf.length ? 'dans un seul ' + and(oneOf) : null].filter(Boolean).join(' et ');
}

// Who wears a colour in the game, without names: the story's characters would give the plot away.
function wearers(it, v) {
  const story = v.peds.some((p) => /^(cs|ig)_/.test(p));
  const npc = v.npc > 0 || v.peds.some((p) => !PLAYERS[p] && !/^(cs|ig)_/.test(p));
  // the character: said already when the colour is not sold
  const mine = v.sold || !own.has(`${it.id}~${v.k}`) ? v.peds.filter((p) => PLAYERS[p]).map((p) => PLAYERS[p]) : [];
  const all = [...mine, story ? 'des personnages de l’histoire' : null, npc ? 'des PNJ' : null].filter(Boolean);
  return all.length > 1 ? all.slice(0, -1).join(', ') + ' et ' + all[all.length - 1] : all[0];
}

function renderClips() {
  const box = $('#clips');
  const opts = [{ name: null, label: 'Immobile' }, ...state.char.clips];
  box.replaceChildren(...opts.map((c) => el('button', {
    textContent: c.label,
    className: state.clip === c.name ? 'on' : '',
    onclick: () => playClip(c.name),
  })));
}

async function playClip(name) {
  state.clip = name;
  renderClips();
  if (!name) viewer.resetPose();
  await viewer.playClip(name ? DATA + state.char.id + '/' + state.char.anims : null, name);
}

function renderGameOutfits() {
  const list = state.char.outfits || [];
  $('#game-outfits').hidden = !list.length;
  $('#go-count').textContent = list.length ? `(${list.length})` : '';
  const worn = new Set([...state.worn.values()].map((w) => w.id + '~' + w.k));
  $('#go-list').replaceChildren(...list.map((o) => {
    const parts = o.parts.map((x) => [state.byId.get(x.id), x.k]).filter(([i]) => i);
    const on = parts.length && parts.every(([i, k]) => worn.has(i.id + '~' + k));
    return el('li', { className: on ? 'on' : '', title: parts.map(([i]) => i.label).join('\n'), onclick: () => setOutfit(withUnderwear(o.parts)) },
      el('span', { className: 'dots' }, ...parts.slice(0, 5).map(([i, k]) => el('span', { className: 'dot sm', style: `background:${swatchBg(variantOf(i, k).sw)}` }))),
      el('span', { className: 'nm', textContent: o.label }));
  }));
}

function withUnderwear(parts) {
  const slots = new Set(parts.map((x) => state.byId.get(x.id)?.slot));
  const under = Object.values(state.char.outfit).filter((o) => o.under && !slots.has(state.byId.get(o.id)?.slot) && !state.byId.get(o.id)?.tattoo);
  return [...under.map((o) => ({ id: o.id, k: o.k })), ...wornTattoos(), ...parts];
}

function renderSaved() {
  const saved = JSON.parse(localStorage.getItem('dressup.saved') || '[]');
  const mine = saved.filter((s) => s.char === state.char.id);
  $('#saved-list').replaceChildren(...(mine.length ? mine.map((s) => el('li', {},
    el('span', { className: 'nm', textContent: s.name, onclick: () => setOutfit(s.worn) }),
    el('button', { className: 'x', textContent: '×', title: 'Supprimer', onclick: () => {
      localStorage.setItem('dressup.saved', JSON.stringify(saved.filter((x) => x !== s)));
      renderSaved();
    } }))) : [el('li', { className: 'empty', textContent: 'Aucune' })]));
}

function renderAll() {
  renderCats();
  renderWorn();
  renderList();
  renderGameOutfits();
}

let index;
async function loadChar(id, worn) {
  document.documentElement.dataset.state = 'loading';
  busy(true);
  try {
    const cat = await (await fetch(DATA + id + '/catalog.json')).json();
    state.char = cat;
    state.byId = new Map(cat.items.map((i) => [i.id, i]));
    ownColours(cat);
    state.worn.clear();
    state.expanded.clear();
    state.styleSel.clear();
    hist.past.length = 0;
    hist.future.length = 0;
    renderUndo();
    if (!cat.categories.some((c) => c.id === state.cat)) state.cat = cat.categories[0]?.id;
    renderWho(index);
    renderSaved();
    renderAll();
    listToTop(); // the other character's list was somewhere else
    await viewer.setBase(DATA + id + '/' + cat.base);
    viewer.rememberRest();
    viewer.faceForward();
    viewer.frameCharacter();
    viewer.setStrandColour(cat.strandColour);
    if (cat.hair) viewer.setGarment('hair', DATA + id + '/' + cat.hair).then(updateBody);
    state.clip = cat.clips[0]?.name ?? null;
    renderClips();
    playClip(state.clip);
    await setOutfit(worn && worn.length ? worn : defaultOutfit(), { record: false });
    const qs = new URLSearchParams(location.search);
    if (qs.get('focus')) viewer.focus(qs.get('focus'));
    if (qs.has('pose')) playClip(qs.get('pose') || null);
    if (qs.get('cat')) { state.cat = qs.get('cat'); renderCats(); renderList(); }
    document.documentElement.dataset.state = 'ready'; // tools/shot.mjs waits for it
  } finally { busy(false); }
}

async function main() {
  index = await (await fetch(DATA + 'index.json')).json();
  const h = readHash();
  const first = h && index.characters.some((c) => c.id === h.char) ? h.char : index.characters[0].id;
  await loadChar(first, h?.char === first ? h.worn : null);
}

$('#search').addEventListener('input', (e) => { state.search = e.target.value; renderCats(); renderList(); });
$('#game-only').checked = state.gameOnly;
$('#game-only').addEventListener('change', (e) => {
  state.gameOnly = e.target.checked;
  try { localStorage.setItem('dressup.gameOnly', state.gameOnly ? '1' : '0'); } catch {}
  renderCats();
  renderList();
});
$('#sort').value = state.sort;
$('#sort').addEventListener('change', (e) => {
  state.sort = e.target.value;
  try { localStorage.setItem('dressup.sort', state.sort); } catch {}
  renderList();
  listToTop();
});
$('#b-undo').onclick = undo;
$('#b-redo').onclick = redo;
// Ctrl+Z / Ctrl+Y (or Ctrl+Maj+Z), except in a text field, which has its own
addEventListener('keydown', (e) => {
  if (!(e.ctrlKey || e.metaKey) || e.altKey || e.target.closest?.('input, textarea, select')) return;
  const k = e.key.toLowerCase();
  if (k === 'z' && !e.shiftKey) { e.preventDefault(); undo(); } else if (k === 'y' || (k === 'z' && e.shiftKey)) { e.preventDefault(); redo(); }
});
$('#b-default').onclick = () => setOutfit(defaultOutfit());
$('#b-random').onclick = () => setOutfit(randomOutfit());
$('#b-clear').onclick = () => setOutfit([
  ...Object.values(state.char.outfit).filter((o) => o.under && !state.byId.get(o.id)?.groom && !state.byId.get(o.id)?.tattoo).map((o) => ({ id: o.id, k: o.k })),
  ...wornBody(),
]);
$('#b-hair').onclick = (e) => { state.hair = !state.hair; e.target.classList.toggle('on', state.hair); updateBody(); };
$('#b-rotate').onclick = (e) => { viewer.autoRotate = !viewer.autoRotate; e.target.classList.toggle('on', viewer.autoRotate); };
$('#b-shot').onclick = () => {
  const a = el('a', { href: viewer.screenshot(), download: `${state.char.id}-tenue.png` });
  a.click();
};
for (const b of document.querySelectorAll('#focus button')) b.onclick = () => viewer.focus(b.dataset.f);
$('#save-form').addEventListener('submit', (e) => {
  e.preventDefault();
  const name = $('#save-name').value.trim() || `Tenue ${new Date().toLocaleString('fr-FR')}`;
  const saved = JSON.parse(localStorage.getItem('dressup.saved') || '[]');
  saved.push({ name, char: state.char.id, worn: [...state.worn.values()] });
  localStorage.setItem('dressup.saved', JSON.stringify(saved));
  $('#save-name').value = '';
  renderSaved();
  toast('Tenue enregistrée');
});

main().catch((e) => {
  console.error(e);
  document.documentElement.dataset.state = 'error';
  toast('Erreur de chargement : ' + e.message);
});
