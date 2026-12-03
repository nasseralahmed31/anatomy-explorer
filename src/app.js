import * as THREE from 'three';
import { loadBody, LAYERS } from './body/loadBody.js';
import { clipPlane, setCutShading } from './body/materials.js';

const HIGHLIGHT = {
  selected: { color: new THREE.Color(0x4f9dff), amount: 0.6 },
  hover: { color: new THREE.Color(0xffffff), amount: 0.3 },
  primary: { color: new THREE.Color(0xff3a12), amount: 0.85 },
  secondary: { color: new THREE.Color(0xffc53d), amount: 0.8 },
  neutral: { color: new THREE.Color(0xc4b8b4), amount: 0.82 },
};

const SLICE_AXES = { coronal: { dim: 'z', keep: -1 }, sagittal: { dim: 'x', keep: 1 }, axial: { dim: 'y', keep: -1 } };
const EXPLODE_SPREAD = new THREE.Vector3(1.2, 0.3, 1.2);
const EXPLODE_LAYER_PUSH = 0.045;
const LAYER_DEPTH = Object.fromEntries(LAYERS.map((l) => [l.id, l.order - 1]));

export function createApp(view) {
  const listeners = {};
  const app = {
    view,
    body: null,
    landmarksVisible: false,
    layers: Object.fromEntries(LAYERS.map((l) => [l.id, { visible: true, opacity: 1 }])),
    selectedKey: null,
    hoverKey: null,
    isolateKey: null,
    flashes: new Map(),
    muscleTint: new Map(),
    _tinted: new Map(),
    muscleHidden: new Set(),
    _hidden: [],
    slice: { axis: null, pos: 0.5, flip: false },
    explode: 0,
    _shadowTimer: 0,

    on(evt, fn) { (listeners[evt] ??= []).push(fn); },
    emit(evt, data) { for (const fn of listeners[evt] ?? []) fn(data); },

    async loadBody(onProgress) {
      const body = await loadBody(onProgress);
      if (app.body) app.body.dispose();
      app.body = body;
      app.body.landmarks.visible = app.landmarksVisible;
      app._tinted.clear();
      app._hidden = [];
      app.body.bounds = new THREE.Box3();
      for (const p of app.body.parts.values()) app.body.bounds.union(p.box);
      view.scene.add(app.body.root);
      view.setBodyHeight(app.body.P.H);
      app.setSlice({});
      if (app.explode) app.setExplode(app.explode);
      if (app.selectedKey && !app.body.parts.has(app.selectedKey)) app.selectedKey = null;
      if (app.isolateKey && !app.body.parts.has(app.isolateKey)) app.isolateKey = null;
      app.hoverKey = null;
      app.applyVisibility();
      app.refreshHighlights();
      app.emit('body', app.body);
      app.emit('select', app.part(app.selectedKey));
    },

    part: (key) => (key && app.body ? app.body.parts.get(key) ?? null : null),

    setLandmarksVisible(visible) {
      app.landmarksVisible = !!visible;
      if (app.body?.landmarks) app.body.landmarks.visible = app.landmarksVisible;
      view.invalidate();
      app.emit('landmarks', app.landmarksVisible);
    },

    setLayer(id, patch) {
      Object.assign(app.layers[id], patch);
      app.applyVisibility();
      app.emit('layers', app.layers);
    },

    setAllLayers(map) {
      for (const l of LAYERS) Object.assign(app.layers[l.id], map[l.id] ?? { visible: false });
      app.applyVisibility();
      app.emit('layers', app.layers);
    },

    layerOpacity(layer) {
      if (app.isolateKey) return app.part(app.isolateKey)?.layer === layer ? 1 : 0;
      const L = app.layers[layer];
      return L.visible ? L.opacity : 0;
    },

    applyVisibility() {
      if (!app.body) return;
      const iso = app.part(app.isolateKey);
      const isoBatches = new Set(iso?.items.map((it) => it.batch));
      for (const [b, i] of app._hidden) b.setVisibleAt(i, true);
      app._hidden = [];
      const hide = (b, i) => { b.setVisibleAt(i, false); app._hidden.push([b, i]); };
      if (iso) {
        for (const b of isoBatches) b.userData.keys.forEach((k, i) => k !== iso.key && hide(b, i));
      } else {
        for (const key of app.muscleHidden) for (const { batch, instanceId } of app.part(key)?.items ?? []) hide(batch, instanceId);
      }
      for (const b of app.body.batches) {
        const { layer, alpha, prepass } = b.userData;
        const o = (iso ? (isoBatches.has(b) ? 1 : 0) : app.layerOpacity(layer)) * alpha;
        const mat = b.material;
        const transparent = o < 0.999;
        b.visible = o > 0.01;
        if (mat.transparent !== transparent) {
          mat.transparent = transparent;
          mat.needsUpdate = true;
        }
        mat.opacity = o;
        prepass.visible = b.visible && transparent && !app.explode;
      }
      app.scheduleShadow();
      view.invalidate();
    },

    scheduleShadow() {
      clearTimeout(app._shadowTimer);
      app._shadowTimer = setTimeout(() => {
        view.renderer.shadowMap.needsUpdate = true;
        view.invalidate();
      }, 200);
    },

    setSlice(patch) {
      Object.assign(app.slice, patch);
      const { axis, pos, flip } = app.slice;
      const a = SLICE_AXES[axis];
      const on = !!(a && app.body);
      setCutShading(on);
      view.renderer.localClippingEnabled = on;
      if (!a || !app.body) {
        clipPlane.set(new THREE.Vector3(0, 1, 0), 1e6);
      } else {
        const { min, max } = app.body.bounds;
        const at = min[a.dim] + (max[a.dim] - min[a.dim]) * pos;
        const sign = flip ? -a.keep : a.keep;
        const normal = new THREE.Vector3();
        normal[a.dim] = sign;
        clipPlane.set(normal, -sign * at);
      }
      app.scheduleShadow();
      view.invalidate();
      app.emit('slice', app.slice);
    },

    isSlicedAway(box) {
      if (!app.slice.axis) return false;
      const n = clipPlane.normal;
      const far = new THREE.Vector3(n.x > 0 ? box.max.x : box.min.x, n.y > 0 ? box.max.y : box.min.y, n.z > 0 ? box.max.z : box.min.z);
      return clipPlane.distanceToPoint(far) < 0;
    },

    isPointSlicedAway: (p) => !!app.slice.axis && clipPlane.distanceToPoint(p) < 0,

    setExplode(f) {
      app.explode = f;
      if (!app.body) return;
      const { H } = app.body.P;
      const m = new THREE.Matrix4();
      for (const p of app.body.parts.values()) {
        if (!p.explodeDir) {
          const c = p.box.getCenter(new THREE.Vector3());
          const out = new THREE.Vector3(c.x, 0, c.z);
          const r = out.length();
          p.explodeDir = new THREE.Vector3(c.x, c.y - H * 0.5, c.z).multiply(EXPLODE_SPREAD);
          if (r > 0.01) p.explodeDir.addScaledVector(out, (LAYER_DEPTH[p.layer] * EXPLODE_LAYER_PUSH) / r);
        }
        m.makeTranslation(p.explodeDir.x * f, p.explodeDir.y * f, p.explodeDir.z * f);
        for (const { batch, instanceId } of p.items) batch.setMatrixAt(instanceId, m);
      }
      for (const b of app.body.batches) {
        b.computeBoundingBox();
        b.computeBoundingSphere();
      }
      app.applyVisibility();
      app.emit('explode', f);
    },

    isPickablePart(part) {
      if (!part) return false;
      if (app.isolateKey) return part.key === app.isolateKey;
      return app.layerOpacity(part.layer) >= 0.15 && !app.isSlicedAway(app.partBox(part.key));
    },

    pickableBatches() {
      if (!app.body) return [];
      if (app.isolateKey) return app.part(app.isolateKey)?.items.map((it) => it.batch) ?? [];
      return app.body.batches.filter((b) => b.visible && app.layerOpacity(b.userData.layer) >= 0.15);
    },

    select(key) {
      app.selectedKey = key;
      app.refreshHighlights();
      app.emit('select', app.part(key));
    },

    hover(key) {
      if (key === app.hoverKey) return;
      app.hoverKey = key;
      app.refreshHighlights();
    },

    isolate(key) {
      app.isolateKey = key;
      app.applyVisibility();
      app.emit('isolate', key);
    },

    reveal(key) {
      const p = app.part(key);
      if (!p) return;
      if (app.isolateKey && app.isolateKey !== key) app.isolate(null);
      const L = app.layers[p.layer];
      if (!L.visible || L.opacity < 0.25) app.setLayer(p.layer, { visible: true, opacity: Math.max(L.opacity, 1) });
    },

    partBox(key) {
      const p = app.part(key);
      if (!p) return new THREE.Box3();
      if (!app.explode || !p.explodeDir) return p.box;
      return p.box.clone().translate(p.explodeDir.clone().multiplyScalar(app.explode));
    },

    focus(key) {
      if (!app.part(key)) return;
      view.focusBox(app.partBox(key));
    },

    setMuscleTint(map, hidden = []) {
      app.muscleHidden = new Set(map?.size ? hidden : []);
      app.applyVisibility();
      app.muscleTint = new Map();
      if (map?.size && app.body) {
        for (const p of app.body.parts.values()) if (p.layer === 'muscles') app.muscleTint.set(p.key, 'neutral');
        for (const [k, tint] of map) app.muscleTint.set(k, tint);
      }
      app.refreshHighlights();
      app.emit('muscle-tint', app.muscleTint);
    },

    flash(key, color, ms = 1200) {
      if (!key) return;
      app.flashes.set(key, { color: new THREE.Color(color), until: performance.now() + ms });
      app.refreshHighlights();
    },

    refreshHighlights() {
      if (!app.body) return;
      const now = performance.now();
      const want = new Map();
      for (const [key, tint] of app.muscleTint) want.set(key, HIGHLIGHT[tint] ?? tint);
      if (app.hoverKey) want.set(app.hoverKey, HIGHLIGHT.hover);
      if (app.selectedKey) want.set(app.selectedKey, HIGHLIGHT.selected);
      for (const [key, f] of app.flashes) {
        if (f.until > now) want.set(key, { color: f.color, amount: 0.45 + 0.3 * Math.sin(now / 90) });
      }
      const keys = new Set([...app._tinted.keys(), ...want.keys()]);
      const c = new THREE.Color();
      for (const key of keys) {
        const h = want.get(key);
        const prev = app._tinted.get(key);
        if (h === prev && !app.flashes.has(key)) continue;
        for (const { batch, instanceId } of app.part(key)?.items ?? []) {
          c.copy(batch.userData.baseColors[instanceId]);
          if (h) c.lerp(h.color, h.amount);
          batch.setColorAt(instanceId, c);
        }
        if (h) app._tinted.set(key, h);
        else app._tinted.delete(key);
      }
      view.invalidate();
    },
  };

  view.onFrame((now) => {
    if (!app.flashes.size) return;
    for (const [k, f] of app.flashes) if (f.until <= now) app.flashes.delete(k);
    app.refreshHighlights();
  });

  return app;
}
