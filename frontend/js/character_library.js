// SINGULARITY ENGINE R&D — Articulated Character Rig Builder & Real Asset Library
import * as THREE from "three";

function makeToonOrPBRMat(colorHex, roughness = 0.45, metalness = 0.05) {
  return new THREE.MeshStandardMaterial({
    color: colorHex,
    roughness,
    metalness,
  });
}

export function buildArticulatedCharacter(archetype = "host_karma") {
  const root = new THREE.Group();
  root.name = `Rig_${archetype}`;

  const palette = {
    host_karma: { skin: 0xf1c27d, suit: 0x1e293b, accent: 0xef4444, hair: 0x111827, boots: 0x0f172a },
    host_justice: { skin: 0xd99b66, suit: 0x1d4ed8, accent: 0xfacc15, hair: 0x1e1b4b, boots: 0x172554 },
    detective_noir: { skin: 0xeab68c, suit: 0x334155, accent: 0xf97316, hair: 0x27272a, boots: 0x090d16 },
    runner_crush: { skin: 0xf3d2b3, suit: 0x059669, accent: 0x38bdf8, hair: 0xf43f5e, boots: 0x064e3b },
  }[archetype] || { skin: 0xf1c27d, suit: 0x1e293b, accent: 0x38bdf8, hair: 0x111827, boots: 0x0f172a };

  const skinMat = makeToonOrPBRMat(palette.skin, 0.48, 0.02);
  const suitMat = makeToonOrPBRMat(palette.suit, 0.55, 0.12);
  const accentMat = makeToonOrPBRMat(palette.accent, 0.35, 0.25);
  const hairMat = makeToonOrPBRMat(palette.hair, 0.65, 0.05);
  const bootMat = makeToonOrPBRMat(palette.boots, 0.3, 0.2);

  // Pelvis / Hips pivot at 0.95m
  const hips = new THREE.Group();
  hips.name = "Hips";
  hips.position.y = 0.95;
  root.add(hips);

  const pelvisMesh = new THREE.Mesh(new THREE.BoxGeometry(0.44, 0.18, 0.28), suitMat);
  pelvisMesh.castShadow = true;
  hips.add(pelvisMesh);

  // Torso / Chest / Collar / Jacket lapels
  const chest = new THREE.Group();
  chest.name = "Chest";
  chest.position.y = 0.12;
  hips.add(chest);

  const torsoMesh = new THREE.Mesh(new THREE.CapsuleGeometry(0.24, 0.48, 8, 16), suitMat);
  torsoMesh.position.y = 0.32;
  torsoMesh.castShadow = true;
  chest.add(torsoMesh);

  const scarfOrLapel = new THREE.Mesh(new THREE.BoxGeometry(0.42, 0.14, 0.32), accentMat);
  scarfOrLapel.position.y = 0.56;
  scarfOrLapel.castShadow = true;
  chest.add(scarfOrLapel);

  // Head + Jaw + Hair + Eyes + Visor/Mic
  const headGroup = new THREE.Group();
  headGroup.name = "Head";
  headGroup.position.y = 0.78;
  chest.add(headGroup);

  const skullMesh = new THREE.Mesh(new THREE.SphereGeometry(0.23, 24, 24), skinMat);
  skullMesh.position.y = 0.14;
  skullMesh.castShadow = true;
  headGroup.add(skullMesh);

  const hairCap = new THREE.Mesh(
    new THREE.SphereGeometry(0.245, 24, 16, 0, Math.PI * 2, 0, Math.PI * 0.62),
    hairMat
  );
  hairCap.position.set(0, 0.16, -0.02);
  hairCap.castShadow = true;
  headGroup.add(hairCap);

  const eyeGeo = new THREE.SphereGeometry(0.032, 12, 12);
  const eyeMat = new THREE.MeshStandardMaterial({ color: 0x0f172a, roughness: 0.1 });
  const leftEye = new THREE.Mesh(eyeGeo, eyeMat);
  leftEye.position.set(-0.08, 0.16, 0.21);
  const rightEye = new THREE.Mesh(eyeGeo, eyeMat);
  rightEye.position.set(0.08, 0.16, 0.21);
  headGroup.add(leftEye, rightEye);

  // Left & Right Articulated Arms
  function makeArm(side) {
    const sign = side === "L" ? -1 : 1;
    const shoulder = new THREE.Group();
    shoulder.name = `${side}_Shoulder`;
    shoulder.position.set(sign * 0.32, 0.52, 0);
    chest.add(shoulder);

    const upperMesh = new THREE.Mesh(new THREE.CapsuleGeometry(0.085, 0.28, 6, 12), suitMat);
    upperMesh.position.y = -0.18;
    upperMesh.castShadow = true;
    shoulder.add(upperMesh);

    const elbow = new THREE.Group();
    elbow.name = `${side}_Elbow`;
    elbow.position.y = -0.36;
    shoulder.add(elbow);

    const foreMesh = new THREE.Mesh(new THREE.CapsuleGeometry(0.072, 0.26, 6, 12), skinMat);
    foreMesh.position.y = -0.16;
    foreMesh.castShadow = true;
    elbow.add(foreMesh);

    const hand = new THREE.Mesh(new THREE.SphereGeometry(0.085, 12, 12), accentMat);
    hand.position.y = -0.34;
    hand.castShadow = true;
    elbow.add(hand);

    return { shoulder, elbow };
  }

  const leftArm = makeArm("L");
  const rightArm = makeArm("R");

  // Left & Right Articulated Legs
  function makeLeg(side) {
    const sign = side === "L" ? -1 : 1;
    const hipJoint = new THREE.Group();
    hipJoint.name = `${side}_Hip`;
    hipJoint.position.set(sign * 0.13, -0.06, 0);
    hips.add(hipJoint);

    const thighMesh = new THREE.Mesh(new THREE.CapsuleGeometry(0.105, 0.34, 6, 12), suitMat);
    thighMesh.position.y = -0.22;
    thighMesh.castShadow = true;
    hipJoint.add(thighMesh);

    const knee = new THREE.Group();
    knee.name = `${side}_Knee`;
    knee.position.y = -0.44;
    hipJoint.add(knee);

    const shinMesh = new THREE.Mesh(new THREE.CapsuleGeometry(0.088, 0.32, 6, 12), suitMat);
    shinMesh.position.y = -0.20;
    shinMesh.castShadow = true;
    knee.add(shinMesh);

    const boot = new THREE.Mesh(new THREE.BoxGeometry(0.16, 0.12, 0.28), bootMat);
    boot.position.set(0, -0.40, 0.05);
    boot.castShadow = true;
    knee.add(boot);

    return { hipJoint, knee };
  }

  const leftLeg = makeLeg("L");
  const rightLeg = makeLeg("R");

  root.userData.rig = { hips, chest, headGroup, leftArm, rightArm, leftLeg, rightLeg };
  root.userData.animate = (phase, isMoving) => {
    const swing = isMoving ? Math.sin(phase) * 0.65 : Math.sin(phase * 0.4) * 0.05;
    hips.position.y = 0.95 + (isMoving ? Math.abs(Math.cos(phase)) * 0.06 : Math.sin(phase * 0.8) * 0.015);
    leftLeg.hipJoint.rotation.x = -swing;
    rightLeg.hipJoint.rotation.x = swing;
    leftLeg.knee.rotation.x = Math.max(0, swing * 0.85);
    rightLeg.knee.rotation.x = Math.max(0, -swing * 0.85);

    leftArm.shoulder.rotation.x = swing * 0.7;
    rightArm.shoulder.rotation.x = -swing * 0.7;
    leftArm.elbow.rotation.x = -0.25 - Math.max(0, -swing * 0.5);
    rightArm.elbow.rotation.x = -0.25 - Math.max(0, swing * 0.5);

    headGroup.rotation.y = Math.sin(phase * 0.5) * 0.14;
    headGroup.rotation.x = Math.cos(phase * 0.35) * 0.05;
  };

  return root;
}

export const BUILTIN_ASSET_LIBRARY = [
  { id: "char_karma", name: "Host Karma (Articulated Rig)", category: "Characters", kind: "character", archetype: "host_karma" },
  { id: "char_justice", name: "Investigator Justice (Rig)", category: "Characters", kind: "character", archetype: "host_justice" },
  { id: "char_noir", name: "Noir Detective (Articulated)", category: "Characters", kind: "character", archetype: "detective_noir" },
  { id: "char_crush", name: "CrUsH-3d Runner (Articulated)", category: "Characters", kind: "character", archetype: "runner_crush" },
  { id: "prop_cam_rig", name: "Cinema Dolly Camera Rig", category: "Broadcast & Sets", kind: "prop", preset: "camera_rig" },
  { id: "prop_evidence_desk", name: "FOIA Evidence Desk & Lamp", category: "Broadcast & Sets", kind: "prop", preset: "evidence_desk" },
  { id: "prop_street_lamp", name: "Noir Streetlight & Signpost", category: "Broadcast & Sets", kind: "prop", preset: "street_lamp" },
  { id: "prop_holo_splat", name: "3DGS Hologram Scan Cloud", category: "3DGS & Neural", kind: "splat_demo" },
];

export function buildLibraryProp(preset) {
  const g = new THREE.Group();
  g.name = `Prop_${preset}`;
  if (preset === "camera_rig") {
    const tripod = new THREE.Mesh(
      new THREE.CylinderGeometry(0.08, 0.22, 1.35, 8),
      new THREE.MeshStandardMaterial({ color: 0x334155, metalness: 0.6, roughness: 0.3 })
    );
    tripod.position.y = 0.675;
    tripod.castShadow = true;
    const body = new THREE.Mesh(
      new THREE.BoxGeometry(0.34, 0.26, 0.46),
      new THREE.MeshStandardMaterial({ color: 0x0f172a, metalness: 0.5, roughness: 0.25 })
    );
    body.position.set(0, 1.45, 0);
    body.castShadow = true;
    const lens = new THREE.Mesh(
      new THREE.CylinderGeometry(0.11, 0.12, 0.28, 16),
      new THREE.MeshStandardMaterial({ color: 0x38bdf8, metalness: 0.8, roughness: 0.15 })
    );
    lens.rotation.x = Math.PI / 2;
    lens.position.set(0, 1.45, 0.34);
    g.add(tripod, body, lens);
  } else if (preset === "evidence_desk") {
    const desk = new THREE.Mesh(
      new THREE.BoxGeometry(2.2, 0.85, 1.0),
      new THREE.MeshStandardMaterial({ color: 0x1e293b, roughness: 0.6 })
    );
    desk.position.y = 0.425;
    desk.castShadow = true;
    const lampShade = new THREE.Mesh(
      new THREE.ConeGeometry(0.28, 0.25, 16),
      new THREE.MeshStandardMaterial({ color: 0x10b981, emissive: 0x064e3b, roughness: 0.3 })
    );
    lampShade.position.set(-0.65, 1.25, -0.1);
    lampShade.castShadow = true;
    g.add(desk, lampShade);
  } else {
    const pole = new THREE.Mesh(
      new THREE.CylinderGeometry(0.07, 0.11, 3.6, 10),
      new THREE.MeshStandardMaterial({ color: 0x1e293b, metalness: 0.7, roughness: 0.35 })
    );
    pole.position.y = 1.8;
    pole.castShadow = true;
    const lantern = new THREE.Mesh(
      new THREE.SphereGeometry(0.24, 14, 14),
      new THREE.MeshStandardMaterial({ color: 0xfef08a, emissive: 0xf59e0b, emissiveIntensity: 1.4 })
    );
    lantern.position.set(0.25, 3.55, 0);
    g.add(pole, lantern);
  }
  return g;
}
