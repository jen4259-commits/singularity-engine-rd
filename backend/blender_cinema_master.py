# SINGULARITY ENGINE R&D — Headless Blender 4.3+ EEVEE Next + Rhubarb Lip-Sync Master
import sys
import json
import argparse
import xml.etree.ElementTree as ET
from pathlib import Path
import bpy

SHIFT = 16
ONE = 1 << SHIFT
def to_fixed(f: float) -> int: return int(round(f * ONE))
def to_float(q: int) -> float: return q / ONE
def mul_fixed(a: int, b: int) -> int: return (a * b) >> SHIFT


def parse_args():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    p = argparse.ArgumentParser()
    p.add_argument("--replay", required=True)
    p.add_argument("--rhubarb", default="")
    p.add_argument("--lookdev", default="pixar", choices=["pixar", "spiderverse", "anime", "family_guy", "noir", "cnn_live"])
    p.add_argument("--usd", default="", help="Optional OpenUSD (.usd/.usda/.usdc) stage to import")
    p.add_argument("--mtlx", default="", help="Optional MaterialX (.mtlx) shader graph to apply")
    p.add_argument("--mocap", default="", help="Optional ARKit-52 + Skeletal Mocap JSON")
    p.add_argument("--max-frames", type=int, default=0, help="Optional frame cap for rapid lookdev tests")
    p.add_argument("--out", required=True)
    return p.parse_args(argv)


def apply_arkit52_mocap(hero_obj, mocap_path: Path):
    if not mocap_path.exists():
        return
    data = json.loads(mocap_path.read_text())
    frames = data.get("frames", [])
    if not frames:
        return
    if not hero_obj.data.shape_keys:
        hero_obj.shape_key_add(name="Basis")
    kb = hero_obj.data.shape_keys.key_blocks
    sample_bs = frames[0].get("arkit_blendshapes", {})
    for name in sample_bs.keys():
        if name not in kb:
            hero_obj.shape_key_add(name=name)
    for fr in frames:
        f_idx = int(fr.get("frame", 0)) + 1
        for name, val in fr.get("arkit_blendshapes", {}).items():
            if name in kb:
                kb[name].value = float(val)
                kb[name].keyframe_insert(data_path="value", frame=f_idx)
        skel = fr.get("skeleton") or {}
        hips = (skel.get("retargeted_bones") or {}).get("Hips")
        if hips and "pos" in hips:
            hx, hy, hz = hips["pos"]
            hero_obj.location = (float(hx), -float(hz), float(hy))
            hero_obj.keyframe_insert(data_path="location", frame=f_idx)


def apply_materialx_to_bsdf(bsdf, mtlx_path: Path):
    if not bsdf or not mtlx_path.exists():
        return
    try:
        root = ET.parse(mtlx_path).getroot()
        for inp in root.findall(".//standard_surface/input"):
            name, val = inp.attrib.get("name"), inp.attrib.get("value", "")
            if name == "base_color":
                rgb = [float(x.strip()) for x in val.split(",")[:3]]
                bsdf.inputs["Base Color"].default_value = (*rgb, 1.0)
            elif name == "specular_roughness":
                bsdf.inputs["Roughness"].default_value = float(val)
            elif name == "subsurface" and "Subsurface Weight" in bsdf.inputs:
                bsdf.inputs["Subsurface Weight"].default_value = float(val)
            elif name == "coat" and "Coat Weight" in bsdf.inputs:
                bsdf.inputs["Coat Weight"].default_value = float(val)
    except Exception as exc:
        print(f"MaterialX parse warning: {exc}")


def add_grease_pencil_lineart(scene, lookdev: str):
    """Creates a Grease Pencil 3.0 Line Art contour pass for Spider-Verse, Anime, and Family Guy 2D."""
    try:
        bpy.ops.object.grease_pencil_add(type="EMPTY", location=(0, 0, 0))
        gp = bpy.context.active_object
        gp.name = f"Singularity_LineArt_{lookdev}"
        layer = gp.data.layers.new("InkLines")
        layer.frames.new(1)

        ink_mat = bpy.data.materials.new("Singularity_Ink_Mat")
        bpy.data.materials.create_gpencil_data(ink_mat)
        ink_mat.grease_pencil.color = (0.01, 0.01, 0.015, 1.0)
        gp.data.materials.append(ink_mat)

        mod = gp.modifiers.new("LineArt", "LINEART")
        mod.source_type = "SCENE"
        mod.target_layer = "InkLines"
        mod.target_material = ink_mat
        mod.radius = 0.018 if lookdev == "family_guy" else (0.014 if lookdev == "spiderverse" else 0.010)
    except Exception as exc:
        print(f"Grease Pencil LineArt fallback warning: {exc}")
        scene.render.use_freestyle = True


def _set_input(node, name: str, val):
    if name in node.inputs:
        node.inputs[name].default_value = val


def configure_eevee_next_metal_oidn(scene, lookdev: str, out_dir: Path):
    engines = [item.identifier for item in scene.render.bl_rna.properties["engine"].enum_items]
    scene.render.engine = "BLENDER_EEVEE_NEXT" if "BLENDER_EEVEE_NEXT" in engines else "BLENDER_EEVEE"
    if hasattr(scene, "eevee"):
        if hasattr(scene.eevee, "use_raytracing"):
            scene.eevee.use_raytracing = True
        if hasattr(scene.eevee, "taa_render_samples"):
            scene.eevee.taa_render_samples = 32
    scene.render.resolution_x = 1920
    scene.render.resolution_y = 1080
    scene.render.fps = 24
    scene.render.image_settings.file_format = "PNG"
    scene.render.filepath = str(out_dir / "frame_")

    # True ACEScg working color space + AgX / ACES display transform
    try:
        scene.sequencer_colorspace_settings.name = "ACEScg"
    except Exception:
        pass
    for vt in ("ACES 2.0", "AgX", "Filmic"):
        try:
            scene.view_settings.view_transform = vt
            break
        except Exception:
            continue

    # Enable Metal GPU-accelerated Compositor (Blender 5.x)
    if hasattr(scene.render, "compositor_device"):
        scene.render.compositor_device = "GPU"

    # Build Blender 5.x CompositorNodeTree (or 4.x scene.node_tree fallback)
    if hasattr(scene, "compositing_node_group"):
        tree = bpy.data.node_groups.new(f"SingularityComp_{lookdev}", "CompositorNodeTree")
        tree.interface.new_socket(name="Image", in_out="OUTPUT", socket_type="NodeSocketColor")
        scene.compositing_node_group = tree
        out_node = tree.nodes.new("NodeGroupOutput")
        out_socket = out_node.inputs[0]
    else:
        scene.use_nodes = True
        tree = scene.node_tree
        tree.nodes.clear()
        out_node = tree.nodes.new("CompositorNodeComposite")
        out_socket = out_node.inputs["Image"]

    rl = tree.nodes.new("CompositorNodeRLayers")
    denoise = tree.nodes.new("CompositorNodeDenoise")
    _set_input(denoise, "HDR", True)
    tree.links.new(rl.outputs["Image"], denoise.inputs["Image"])
    tail = denoise.outputs["Image"]

    if lookdev == "noir":
        # Anamorphic horizontal lens streaks + warm 35mm film halation bloom + high contrast
        streaks = tree.nodes.new("CompositorNodeGlare")
        _set_input(streaks, "Type", "Streaks")
        _set_input(streaks, "Quality", "High")
        _set_input(streaks, "Threshold", 0.85)
        _set_input(streaks, "Strength", 0.35)
        _set_input(streaks, "Streaks", 2)
        _set_input(streaks, "Streaks Angle", 0.0)
        _set_input(streaks, "Tint", (0.55, 0.78, 1.0, 1.0))

        halation = tree.nodes.new("CompositorNodeGlare")
        _set_input(halation, "Type", "Fog Glow")
        _set_input(halation, "Quality", "High")
        _set_input(halation, "Threshold", 0.72)
        _set_input(halation, "Strength", 0.28)
        _set_input(halation, "Size", 7)
        _set_input(halation, "Tint", (1.0, 0.48, 0.28, 1.0))

        bc = tree.nodes.new("CompositorNodeBrightContrast")
        _set_input(bc, "Contrast", 22.0)

        tree.links.new(tail, streaks.inputs["Image"])
        tree.links.new(streaks.outputs["Image"], halation.inputs["Image"])
        tree.links.new(halation.outputs["Image"], bc.inputs["Image"])
        tail = bc.outputs["Image"]

    elif lookdev in ("spiderverse", "anime", "family_guy"):
        # Grease Pencil 3.0 Vector Ink-Line Contours + Cel Posterize + Rim Glow
        add_grease_pencil_lineart(scene, lookdev)
        poster = tree.nodes.new("CompositorNodePosterize")
        _set_input(poster, "Steps", 6.0 if lookdev == "spiderverse" else 4.0)

        glow = tree.nodes.new("CompositorNodeGlare")
        _set_input(glow, "Type", "Fog Glow")
        _set_input(glow, "Threshold", 1.0)
        _set_input(glow, "Strength", 0.18 if lookdev == "spiderverse" else 0.08)

        tree.links.new(tail, poster.inputs["Image"])
        tree.links.new(poster.outputs["Image"], glow.inputs["Image"])
        tail = glow.outputs["Image"]

    else:
        # Pixar SSS / CNN Broadcast: clean ACEScg/AgX + subtle optical bloom
        glow = tree.nodes.new("CompositorNodeGlare")
        _set_input(glow, "Type", "Fog Glow")
        _set_input(glow, "Threshold", 1.1)
        _set_input(glow, "Strength", 0.14)
        tree.links.new(tail, glow.inputs["Image"])
        tail = glow.outputs["Image"]

    tree.links.new(tail, out_socket)


def bake_deterministic_replay(hero_obj, replay_path: Path, scene):
    data = json.loads(replay_path.read_text())
    inputs = data.get("inputs", data.get("input_log", []))
    px, py, pz = to_fixed(0), to_fixed(1), to_fixed(0)
    vx, vz = 0, 0
    accel = to_fixed(0.025)
    damping = to_fixed(0.88)

    scene.frame_start = 1
    scene.frame_end = max(len(inputs), 24)

    for frame_idx, mask in enumerate(inputs, start=1):
        if mask & 1: vz -= accel
        if mask & 2: vz += accel
        if mask & 4: vx -= accel
        if mask & 8: vx += accel
        vx = mul_fixed(vx, damping)
        vz = mul_fixed(vz, damping)
        px += vx
        pz += vz

        hero_obj.location = (to_float(px), -to_float(pz), to_float(py))
        hero_obj.keyframe_insert(data_path="location", frame=frame_idx)


def apply_rhubarb_lipsync(hero_obj, rhubarb_path: Path, fps: int = 24):
    if not rhubarb_path.exists():
        return
    cues = json.loads(rhubarb_path.read_text()).get("mouthCues", [])
    visemes = ["A", "B", "C", "D", "E", "F", "G", "H", "X"]

    if not hero_obj.data.shape_keys:
        hero_obj.shape_key_add(name="Basis")
    kb = hero_obj.data.shape_keys.key_blocks
    for v in visemes:
        if f"Viseme_{v}" not in kb:
            hero_obj.shape_key_add(name=f"Viseme_{v}")

    for cue in cues:
        start_f = int(round(cue["start"] * fps)) + 1
        active = cue["value"]
        for v in visemes:
            sk = kb[f"Viseme_{v}"]
            sk.value = 1.0 if v == active else 0.0
            sk.keyframe_insert(data_path="value", frame=start_f)


def main():
    args = parse_args()
    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)

    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene

    if args.usd and Path(args.usd).exists():
        bpy.ops.wm.usd_import(filepath=str(Path(args.usd)))
    else:
        bpy.ops.mesh.primitive_plane_add(size=80, location=(0, 0, 0))
    bpy.ops.mesh.primitive_uv_sphere_add(radius=0.6, location=(0, 0, 1))
    hero = bpy.context.active_object
    hero.name = "Singularity_Hero"

    mat = bpy.data.materials.new("Hero_Lookdev_Mat")
    mat.use_nodes = True
    bsdf = mat.node_tree.nodes.get("Principled BSDF")
    if args.mtlx:
        apply_materialx_to_bsdf(bsdf, Path(args.mtlx))
    elif bsdf and args.lookdev == "pixar":
        bsdf.inputs["Subsurface Weight"].default_value = 0.35
    hero.data.materials.append(mat)

    bpy.ops.object.light_add(type="SUN", location=(10, -10, 18))
    bpy.context.active_object.data.energy = 3.5

    cam_data = bpy.data.cameras.new("CinemaCam")
    cam_data.lens = 50.0
    cam_obj = bpy.data.objects.new("CinemaCam", cam_data)
    scene.collection.objects.link(cam_obj)
    cam_obj.location = (0, -9, 3.2)
    track = cam_obj.constraints.new(type="TRACK_TO")
    track.target = hero
    track.track_axis = "TRACK_NEGATIVE_Z"
    track.up_axis = "UP_Y"
    scene.camera = cam_obj

    configure_eevee_next_metal_oidn(scene, args.lookdev, out_dir)
    bake_deterministic_replay(hero, Path(args.replay), scene)
    if args.rhubarb:
        apply_rhubarb_lipsync(hero, Path(args.rhubarb), fps=scene.render.fps)
    if args.mocap:
        apply_arkit52_mocap(hero, Path(args.mocap))
    if args.max_frames > 0:
        scene.frame_end = min(scene.frame_end, args.max_frames)

    bpy.ops.render.render(animation=True)
    print(f"ACEScg + GPU Compositor ({args.lookdev}) render completed -> {out_dir}")


if __name__ == "__main__":
    main()
