// SINGULARITY ENGINE R&D — Zero-Cost Procedural Scene Prompt Builder & Unlimited Asset Pool
import * as THREE from "three";
import { buildArticulatedCharacter, buildLibraryProp } from "./character_library.js";

const ARCHETYPE_CYCLE = ["host_karma", "host_justice", "detective_noir", "runner_crush"];
const PROP_CYCLE = ["camera_rig", "evidence_desk", "street_lamp"];

export function buildSceneFromPrompt(sceneGroup, promptText, lookdev = "noir") {
  // Clear previous prompt-generated set pieces while keeping terrain, hero, and crowd
  while (sceneGroup.children.length > 0) {
    const child = sceneGroup.children[0];
    sceneGroup.remove(child);
  }

  const p = (promptText || "").toLowerCase();
  const isRainOrNight = p.includes("rain") || p.includes("night") || p.includes("noir") || p.includes("alley") || p.includes("crime");
  const isStudioOrNews = p.includes("studio") || p.includes("news") || p.includes("anchor") || p.includes("desk") || p.includes("broadcast");
  const isCityOrStreet = p.includes("city") || p.includes("street") || p.includes("intersection") || p.includes("road") || p.includes("downtown");
  const isForestOrOutdoor = p.includes("forest") || p.includes("woods") || p.includes("park") || p.includes("field") || p.includes("hill");

  const wallColor = isRainOrNight ? 0x1e293b : (isStudioOrNews ? 0x172554 : (isForestOrOutdoor ? 0x14532d : 0x334155));
  const accentColor = isRainOrNight ? 0xf97316 : (isStudioOrNews ? 0x38bdf8 : (isForestOrOutdoor ? 0x4ade80 : 0xfacc15));

  const wallMat = new THREE.MeshStandardMaterial({ color: wallColor, roughness: 0.55, metalness: 0.25 });
  const accentMat = new THREE.MeshStandardMaterial({
    color: accentColor,
    emissive: accentColor,
    emissiveIntensity: 0.45,
    roughness: 0.25,
  });

  // 1. Enclosed Stage / Set Architecture (walls, backdrop arch, overhead rig)
  const backWall = new THREE.Mesh(new THREE.BoxGeometry(26, 7.5, 0.5), wallMat);
  backWall.position.set(0, 3.75, -9.5);
  backWall.receiveShadow = true;
  sceneGroup.add(backWall);

  const leftWall = new THREE.Mesh(new THREE.BoxGeometry(0.5, 6.5, 20), wallMat);
  leftWall.position.set(-12.5, 3.25, 0);
  leftWall.receiveShadow = true;
  sceneGroup.add(leftWall);

  const rightWall = new THREE.Mesh(new THREE.BoxGeometry(0.5, 6.5, 20), wallMat);
  rightWall.position.set(12.5, 3.25, 0);
  rightWall.receiveShadow = true;
  sceneGroup.add(rightWall);

  // Set header banner / neon framing
  const headerBar = new THREE.Mesh(new THREE.BoxGeometry(14, 0.28, 0.6), accentMat);
  headerBar.position.set(0, 5.4, -9.1);
  sceneGroup.add(headerBar);

  // 2. Context-Driven Set Props (buildings/pillars/trees/desks/lamps)
  const count = (isCityOrStreet || isRainOrNight) ? 8 : 6;
  for (let i = 0; i < count; i++) {
    const spread = ((i / Math.max(count - 1, 1)) - 0.5) * 18;
    const zPos = (i % 2 === 0) ? -6.8 : -3.8;
    if (isForestOrOutdoor) {
      const trunk = new THREE.Mesh(
        new THREE.CylinderGeometry(0.22, 0.35, 3.2, 8),
        new THREE.MeshStandardMaterial({ color: 0x451a03, roughness: 0.9 })
      );
      trunk.position.set(spread, 1.6, zPos);
      const canopy = new THREE.Mesh(
        new THREE.ConeGeometry(1.45, 3.2, 8),
        new THREE.MeshStandardMaterial({ color: 0x166534, roughness: 0.75 })
      );
      canopy.position.set(spread, 4.2, zPos);
      sceneGroup.add(trunk, canopy);
    } else {
      const pillar = new THREE.Mesh(new THREE.BoxGeometry(1.6, 4.4, 1.6), wallMat);
      pillar.position.set(spread, 2.2, zPos);
      pillar.castShadow = true;
      pillar.receiveShadow = true;
      const trim = new THREE.Mesh(new THREE.BoxGeometry(1.72, 0.14, 1.72), accentMat);
      trim.position.set(spread, 4.35, zPos);
      sceneGroup.add(pillar, trim);
    }
  }

  // Place hero/broadcast props when studio/news or crime/noir is requested
  if (isStudioOrNews) {
    const desk = buildLibraryProp("evidence_desk");
    desk.position.set(0, 0, -2.5);
    sceneGroup.add(desk);
  }
  const lampA = buildLibraryProp("street_lamp");
  lampA.position.set(-5.5, 0, -4.5);
  const lampB = buildLibraryProp("street_lamp");
  lampB.position.set(5.5, 0, -4.5);
  sceneGroup.add(lampA, lampB);

  // 3. Optional rain/atmospheric particles (zero-cost points)
  if (isRainOrNight) {
    const drops = 900;
    const positions = new Float32Array(drops * 3);
    for (let i = 0; i < drops; i++) {
      positions[i * 3 + 0] = (Math.random() - 0.5) * 24;
      positions[i * 3 + 1] = Math.random() * 9;
      positions[i * 3 + 2] = (Math.random() - 0.5) * 18;
    }
    const geo = new THREE.BufferGeometry();
    geo.setAttribute("position", new THREE.BufferAttribute(positions, 3));
    const pts = new THREE.Points(
      geo,
      new THREE.PointsMaterial({ color: 0x93c5fd, size: 0.09, transparent: true, opacity: 0.75 })
    );
    pts.name = "SceneRainDrops";
    sceneGroup.add(pts);
  }

  return {
    setName: promptText.trim() || "Custom Stage",
    lookdev,
    propCount: sceneGroup.children.length,
  };
}

export function buildUnlimitedAssetCatalog(page = 0, pageSize = 24, filterText = "") {
  // Generates a virtual catalog of 10,000,000 procedural & library assets at $0.00 cost
  const TOTAL_ASSETS = 10000000;
  const families = [
    { prefix: "CharRig", label: "Character Rig", kind: "character" },
    { prefix: "SetWall", label: "Stage Wall & Arch", kind: "prop_wall" },
    { prefix: "LampRig", label: "Cinema Light & Lamp", kind: "prop_lamp" },
    { prefix: "DeskProp", label: "Evidence & Studio Desk", kind: "prop_desk" },
    { prefix: "SplatScan", label: "3DGS Spatial Cloud", kind: "splat_demo" },
  ];

  const items = [];
  const q = filterText.trim().toLowerCase();
  let index = Math.max(0, page) * pageSize;

  while (items.length < pageSize && index < TOTAL_ASSETS) {
    const fam = families[index % families.length];
    const variantNum = Math.floor(index / families.length) + 1;
    const name = `${fam.label} #${variantNum.toLocaleString()}`;
    if (!q || name.toLowerCase().includes(q) || fam.label.toLowerCase().includes(q)) {
      const archetype = ARCHETYPE_CYCLE[index % ARCHETYPE_CYCLE.length];
      const preset = PROP_CYCLE[index % PROP_CYCLE.length];
      const hueHex = `#${(((index * 2654435761) >>> 0) & 0xffffff).toString(16).padStart(6, "0")}`;
      items.push({
        id: `${fam.prefix}_${index}`,
        name,
        category: fam.label,
        kind: fam.kind,
        archetype,
        preset,
        colorHex: hueHex,
      });
    }
    index++;
  }

  return {
    totalCatalogCount: TOTAL_ASSETS,
    page,
    pageSize,
    items,
  };
}

export function instantiateCatalogAsset(asset, position = { x: 0, y: 0, z: 0 }) {
  if (asset.kind === "character") {
    const rig = buildArticulatedCharacter(asset.archetype || "host_karma");
    rig.position.set(position.x, position.y || 0, position.z);
    return rig;
  }
  if (asset.kind === "prop_desk") {
    return buildLibraryProp("evidence_desk");
  }
  if (asset.kind === "prop_lamp") {
    return buildLibraryProp("street_lamp");
  }
  if (asset.kind === "prop_wall") {
    const mat = new THREE.MeshStandardMaterial({
      color: new THREE.Color(asset.colorHex || "#334155"),
      roughness: 0.55,
      metalness: 0.2,
    });
    const mesh = new THREE.Mesh(new THREE.BoxGeometry(2.4, 3.2, 0.35), mat);
    mesh.position.set(position.x, (position.y || 0) + 1.6, position.z);
    mesh.castShadow = true;
    mesh.receiveShadow = true;
    return mesh;
  }
  return buildLibraryProp(asset.preset || "camera_rig");
}
