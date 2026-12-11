// SINGULARITY ENGINE R&D — 3D Gaussian Splatting (.splat / .ply) Loader
import * as THREE from "three";
import { PLYLoader } from "three/addons/loaders/PLYLoader.js";

function createGaussianDiscTexture() {
  const size = 64;
  const canvas = document.createElement("canvas");
  canvas.width = size;
  canvas.height = size;
  const ctx = canvas.getContext("2d");
  const grad = ctx.createRadialGradient(size / 2, size / 2, 1, size / 2, size / 2, size / 2);
  grad.addColorStop(0.0, "rgba(255,255,255,1.0)");
  grad.addColorStop(0.35, "rgba(255,255,255,0.85)");
  grad.addColorStop(0.7, "rgba(255,255,255,0.22)");
  grad.addColorStop(1.0, "rgba(255,255,255,0.0)");
  ctx.fillStyle = grad;
  ctx.fillRect(0, 0, size, size);
  const tex = new THREE.CanvasTexture(canvas);
  tex.needsUpdate = true;
  return tex;
}

const SPLAT_TEX = createGaussianDiscTexture();

export function parseBinarySplat(arrayBuffer) {
  // Standard Antimatter15 .splat binary layout: 32 bytes per splat
  // [0..11] 3x float32 xyz, [12..23] 3x float32 scale, [24..27] 4x uint8 rgba, [28..31] 4x uint8 rot
  const stride = 32;
  const count = Math.floor(arrayBuffer.byteLength / stride);
  const f32 = new Float32Array(arrayBuffer);
  const u8 = new Uint8Array(arrayBuffer);

  const positions = new Float32Array(count * 3);
  const colors = new Float32Array(count * 3);

  for (let i = 0; i < count; i++) {
    const fBase = i * 8;
    const bBase = i * 32;
    positions[i * 3 + 0] = f32[fBase + 0];
    positions[i * 3 + 1] = -f32[fBase + 1]; // Flip Y to match Three.js Y-up
    positions[i * 3 + 2] = -f32[fBase + 2];

    colors[i * 3 + 0] = u8[bBase + 24] / 255;
    colors[i * 3 + 1] = u8[bBase + 25] / 255;
    colors[i * 3 + 2] = u8[bBase + 26] / 255;
  }

  const geo = new THREE.BufferGeometry();
  geo.setAttribute("position", new THREE.BufferAttribute(positions, 3));
  geo.setAttribute("color", new THREE.BufferAttribute(colors, 3));
  geo.computeBoundingSphere();

  const mat = new THREE.PointsMaterial({
    size: 0.14,
    map: SPLAT_TEX,
    vertexColors: true,
    transparent: true,
    opacity: 0.92,
    depthWrite: false,
    sizeAttenuation: true,
  });

  const cloud = new THREE.Points(geo, mat);
  cloud.name = `3DGS_Splat_${count}`;
  return { cloud, count };
}

export async function loadSplatFile(file) {
  const lower = file.name.toLowerCase();
  const buf = await file.arrayBuffer();

  if (lower.endsWith(".splat")) {
    return parseBinarySplat(buf);
  }

  // .ply point cloud / 3DGS PLY fallback via Three.js PLYLoader
  const loader = new PLYLoader();
  const geo = loader.parse(buf);
  if (!geo.attributes.color) {
    const count = geo.attributes.position.count;
    const cols = new Float32Array(count * 3);
    for (let i = 0; i < count; i++) {
      cols[i * 3 + 0] = 0.25;
      cols[i * 3 + 1] = 0.78;
      cols[i * 3 + 2] = 1.0;
    }
    geo.setAttribute("color", new THREE.BufferAttribute(cols, 3));
  }
  const mat = new THREE.PointsMaterial({
    size: 0.12,
    map: SPLAT_TEX,
    vertexColors: true,
    transparent: true,
    opacity: 0.9,
    depthWrite: false,
    sizeAttenuation: true,
  });
  const cloud = new THREE.Points(geo, mat);
  cloud.name = `3DGS_PLY_${file.name}`;
  return { cloud, count: geo.attributes.position.count };
}

export function createDemoSplatCloud(count = 16000) {
  const positions = new Float32Array(count * 3);
  const colors = new Float32Array(count * 3);
  const c1 = new THREE.Color(0x38bdf8);
  const c2 = new THREE.Color(0xf97316);
  const tmp = new THREE.Color();

  for (let i = 0; i < count; i++) {
    const t = (i / count) * Math.PI * 12;
    const r = 1.6 + Math.sin(t * 0.5) * 0.8 + (Math.random() - 0.5) * 0.35;
    const y = 0.4 + (i / count) * 3.2 + (Math.random() - 0.5) * 0.25;
    positions[i * 3 + 0] = Math.cos(t) * r;
    positions[i * 3 + 1] = y;
    positions[i * 3 + 2] = Math.sin(t) * r - 3.5;

    tmp.lerpColors(c1, c2, i / count);
    colors[i * 3 + 0] = tmp.r;
    colors[i * 3 + 1] = tmp.g;
    colors[i * 3 + 2] = tmp.b;
  }

  const geo = new THREE.BufferGeometry();
  geo.setAttribute("position", new THREE.BufferAttribute(positions, 3));
  geo.setAttribute("color", new THREE.BufferAttribute(colors, 3));
  const mat = new THREE.PointsMaterial({
    size: 0.18,
    map: SPLAT_TEX,
    vertexColors: true,
    transparent: true,
    opacity: 0.88,
    depthWrite: false,
    blending: THREE.AdditiveBlending,
  });
  const cloud = new THREE.Points(geo, mat);
  cloud.name = "Demo_3DGS_Hologram";
  return { cloud, count };
}
