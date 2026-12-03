import * as THREE from 'three';
import { GLTFLoader } from 'three/addons/loaders/GLTFLoader.js';
import { MeshoptDecoder } from 'three/addons/libs/meshopt_decoder.module.js';
import { acceleratedRaycast, computeBatchedBoundsTree, disposeBatchedBoundsTree } from 'three-mesh-bvh';
import { makeMaterial, kindColor, kindAlpha, depthPrepassMaterial } from './materials.js';
import { registerModelName, slugify } from '../data/structures.js';

THREE.BatchedMesh.prototype.computeBoundsTree = computeBatchedBoundsTree;
THREE.BatchedMesh.prototype.disposeBoundsTree = disposeBatchedBoundsTree;
THREE.BatchedMesh.prototype.raycast = acceleratedRaycast;
THREE.Mesh.prototype.raycast = acceleratedRaycast;

export const LAYERS = [
  { id: 'skin', name: 'Skin', swatch: '#c79377', order: 7 },
  { id: 'muscles', name: 'Muscles', swatch: '#962a29', order: 6 },
  { id: 'arteries', name: 'Arteries', swatch: '#b3262b', order: 5 },
  { id: 'veins', name: 'Veins', swatch: '#34478f', order: 4 },
  { id: 'nerves', name: 'Nervous system', swatch: '#ead8a0', order: 3 },
  { id: 'organs', name: 'Organs', swatch: '#c98377', order: 2 },
  { id: 'skeleton', name: 'Skeleton', swatch: '#e2d4b6', order: 1 },
];

export const partKey = (id, side) => (side > 0 ? `${id}:L` : side < 0 ? `${id}:R` : id);

function parseName(raw) {
  const m = raw.match(/^(.*)\.([lr])$/);
  const name = (m ? m[1] : raw).trim();
  return { id: slugify(name), side: m ? (m[2] === 'l' ? 1 : -1) : 0, name };
}

function bakeGeometry(mesh) {
  const src = mesh.geometry;
  const n = src.attributes.position.count;
  const pos = new Float32Array(n * 3);
  const nor = new Float32Array(n * 3);
  const sp = src.attributes.position;
  const sn = src.attributes.normal;
  for (let i = 0; i < n; i++) {
    pos[i * 3] = sp.getX(i);
    pos[i * 3 + 1] = sp.getY(i);
    pos[i * 3 + 2] = sp.getZ(i);
    if (sn) {
      nor[i * 3] = sn.getX(i);
      nor[i * 3 + 1] = sn.getY(i);
      nor[i * 3 + 2] = sn.getZ(i);
    }
  }
  const geo = new THREE.BufferGeometry();
  geo.setAttribute('position', new THREE.BufferAttribute(pos, 3));
  geo.setAttribute('normal', new THREE.BufferAttribute(nor, 3));
  geo.setIndex(src.index ? Array.from(src.index.array) : [...Array(n).keys()]);
  geo.applyMatrix4(mesh.matrixWorld);
  if (!sn) geo.computeVertexNormals();
  return geo;
}

const MODEL_URL = `${import.meta.env.BASE_URL}models/`;

export async function loadBody(onProgress = () => {}) {
  const loader = new GLTFLoader().setMeshoptDecoder(MeshoptDecoder);
  const progress = Object.fromEntries(LAYERS.map((l) => [l.id, { loaded: 0, total: 0 }]));
  const report = () => {
    let loaded = 0;
    let total = 0;
    for (const p of Object.values(progress)) {
      loaded += p.loaded;
      total += p.total;
    }
    // Parallel GLB progress events can report inconsistent totals. Keep this phase below 100%.
    // main.js marks completion after the 3D scene and shaders are ready.
    onProgress(total ? Math.min(0.99, loaded / total) : 0);
  };

  const loadLayer = async (layer) => {
    const gltf = await loader.loadAsync(`${MODEL_URL}${layer}.glb`, (e) => {
      progress[layer] = { loaded: e.loaded, total: e.total || e.loaded };
      report();
    });
    const json = gltf.parser.json;
    gltf.scene.updateMatrixWorld(true);
    const entries = [];
    for (const node of gltf.scene.children) {
      const ref = gltf.parser.associations.get(node);
      const raw = ref?.nodes !== undefined ? json.nodes[ref.nodes].name : node.name;
      const info = parseName(raw);
      registerModelName(info.id, info.name);
      node.traverse((o) => {
        if (!o.isMesh) return;
        entries.push({ layer, kind: (o.material?.name ?? '').replace(/^k:/, ''), info, geo: bakeGeometry(o) });
        o.geometry.dispose();
        o.material?.dispose();
      });
    }
    return entries;
  };
  const entries = (await Promise.all(LAYERS.map((l) => loadLayer(l.id)))).flat();

  const box = new THREE.Box3();
  const ref = entries.some((e) => e.layer === 'skin') ? entries.filter((e) => e.layer === 'skin') : entries;
  for (const e of ref) {
    e.geo.computeBoundingBox();
    box.union(e.geo.boundingBox);
  }
  const size = box.getSize(new THREE.Vector3());
  const scale = size.y > 1.2 && size.y < 2.3 ? 1 : 1.75 / size.y;
  const c = box.getCenter(new THREE.Vector3());
  const toFloor = new THREE.Matrix4().makeScale(scale, scale, scale)
    .premultiply(new THREE.Matrix4().makeTranslation(-c.x * scale, -box.min.y * scale, -c.z * scale));

  const root = new THREE.Group();
  root.name = 'body';
  const groups = {};
  for (const l of LAYERS) {
    groups[l.id] = new THREE.Group();
    groups[l.id].name = l.id;
    root.add(groups[l.id]);
  }

  // Landmark JSON is already in the same glTF Y-up coordinate basis as the original GLBs.
  // Apply the exact same centering and scale matrix so overlays remain attached to the bone.
  const landmarks = new THREE.Group();
  landmarks.name = 'anatomical-landmarks';
  landmarks.visible = false;
  try {
    const response = await fetch(`${import.meta.env.BASE_URL}data/landmarks.json`);
    if (!response.ok) throw new Error(`Landmark data unavailable: HTTP ${response.status}`);
    const data = await response.json();
    if (data.schema_version !== 1 || !Array.isArray(data.elements)) throw new Error('Unsupported landmark data schema');
    const material = new THREE.MeshStandardMaterial({
      color: 0xff4b22,
      roughness: 0.62,
      metalness: 0,
      side: THREE.DoubleSide,
      polygonOffset: true,
      polygonOffsetFactor: -1,
      polygonOffsetUnits: -1,
      depthWrite: false,
    });
    for (const item of data.elements) {
      if (item.coordinate_space !== 'gltf_y_up_meters') continue;
      const positions = new Float32Array(item.vertices.length * 3);
      item.vertices.forEach((v, i) => {
        const p = new THREE.Vector3(v[0], v[1], v[2]).applyMatrix4(toFloor);
        positions.set([p.x, p.y, p.z], i * 3);
      });
      const indices = item.triangles.flat();
      const geometry = new THREE.BufferGeometry();
      geometry.setAttribute('position', new THREE.BufferAttribute(positions, 3));
      geometry.setIndex(indices);
      geometry.computeVertexNormals();
      const mesh = new THREE.Mesh(geometry, material);
      mesh.name = item.id;
      mesh.userData = { landmarkId: item.id, side: item.side, targetBone: item.target_bone, validation: item.validation };
      mesh.renderOrder = 20;
      landmarks.add(mesh);
    }
  } catch (error) {
    console.warn('Anatomical landmark overlay was not loaded:', error);
  }
  root.add(landmarks);

  const order = Object.fromEntries(LAYERS.map((l) => [l.id, l.order]));
  const buckets = new Map();
  for (const e of entries) {
    const k = `${e.layer}/${e.kind}`;
    if (!buckets.has(k)) buckets.set(k, []);
    buckets.get(k).push(e);
  }

  const parts = new Map();
  const batches = [];
  const color = new THREE.Color();
  for (const list of buckets.values()) {
    const { layer, kind } = list[0];
    let verts = 0;
    let indices = 0;
    for (const e of list) {
      e.geo.applyMatrix4(toFloor);
      verts += e.geo.attributes.position.count;
      indices += e.geo.index.count;
    }
    const batch = new THREE.BatchedMesh(list.length, verts, indices, makeMaterial(kind));
    batch.name = `${layer}/${kind}`;
    batch.renderOrder = order[layer] * 2 + 1;
    batch.castShadow = layer === 'skin' || layer === 'muscles' || layer === 'skeleton';
    batch.userData = { layer, kind, alpha: kindAlpha(kind), keys: [], baseColors: [] };

    for (const e of list) {
      const instanceId = batch.addInstance(batch.addGeometry(e.geo));
      const key = partKey(e.info.id, e.info.side);
      kindColor(kind, e.info.id, color);
      batch.setColorAt(instanceId, color);
      batch.userData.keys[instanceId] = key;
      batch.userData.baseColors[instanceId] = color.clone();
      if (!parts.has(key)) parts.set(key, { key, id: e.info.id, side: e.info.side, layer, items: [], box: new THREE.Box3() });
      const part = parts.get(key);
      part.items.push({ batch, instanceId });
      e.geo.computeBoundingBox();
      part.box.union(e.geo.boundingBox);
      e.geo.dispose();
    }
    batch.computeBoundsTree();
    const prepass = new THREE.Mesh(batch.geometry, depthPrepassMaterial);
    prepass.renderOrder = order[layer] * 2;
    prepass.visible = false;
    prepass.raycast = () => {};
    prepass.frustumCulled = false;
    batch.userData.prepass = prepass;
    groups[layer].add(batch, prepass);
    batches.push(batch);
  }

  return {
    root, groups, batches, parts, landmarks,
    P: { H: size.y * scale },
    dispose() {
      for (const b of batches) {
        b.disposeBoundsTree();
        b.material.dispose();
        b.dispose();
      }
      for (const child of landmarks.children) child.geometry.dispose();
      landmarks.children[0]?.material?.dispose();
      root.removeFromParent();
    },
  };
}
