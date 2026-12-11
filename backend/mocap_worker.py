#!/usr/bin/env python3
# SINGULARITY ENGINE R&D — Local MediaPipe 52-ARKit Facial Capture, Pose Retargeting & Text-to-Motion Worker
import argparse
import json
import math
import time
import urllib.request
from pathlib import Path
from typing import Dict, List, Any

BASE_DIR = Path.home() / "Desktop" / "SINGULARITY_ENGINE_RD"
CLOUD_BUS = BASE_DIR / "cloud_drive_5tb"
ANIM_OUT_DIR = CLOUD_BUS / "shared_bus" / "animations"
MODEL_DIR = BASE_DIR / ".local_cache" / "mocap_models"

FACE_MODEL_URL = "https://storage.googleapis.com/mediapipe-models/face_landmarker/face_landmarker/float16/1/face_landmarker.task"
POSE_MODEL_URL = "https://storage.googleapis.com/mediapipe-models/pose_landmarker/pose_landmarker_lite/float16/1/pose_landmarker_lite.task"

ARKIT_52_BLENDSHAPES = [
    "browDownLeft", "browDownRight", "browInnerUp", "browOuterUpLeft", "browOuterUpRight",
    "cheekPuff", "cheekSquintLeft", "cheekSquintRight", "eyeBlinkLeft", "eyeBlinkRight",
    "eyeLookDownLeft", "eyeLookDownRight", "eyeLookInLeft", "eyeLookInRight", "eyeLookOutLeft",
    "eyeLookOutRight", "eyeLookUpLeft", "eyeLookUpRight", "eyeSquintLeft", "eyeSquintRight",
    "eyeWideLeft", "eyeWideRight", "jawForward", "jawLeft", "jawOpen", "jawRight",
    "mouthClose", "mouthDimpleLeft", "mouthDimpleRight", "mouthFrownLeft", "mouthFrownRight",
    "mouthFunnel", "mouthLeft", "mouthLowerDownLeft", "mouthLowerDownRight", "mouthPressLeft",
    "mouthPressRight", "mouthPucker", "mouthRight", "mouthRollLower", "mouthRollUpper",
    "mouthShrugLower", "mouthShrugUpper", "mouthSmileLeft", "mouthSmileRight", "mouthStretchLeft",
    "mouthStretchRight", "mouthUpperUpLeft", "mouthUpperUpRight", "noseSneerLeft", "noseSneerRight",
    "tongueOut",
]

POSE_JOINTS = {
    0: "Head", 11: "LeftShoulder", 12: "RightShoulder",
    13: "LeftElbow", 14: "RightElbow", 15: "LeftWrist", 16: "RightWrist",
    23: "LeftHip", 24: "RightHip", 25: "LeftKnee", 26: "RightKnee",
    27: "LeftAnkle", 28: "RightAnkle",
}


def ensure_models() -> tuple[Path, Path]:
    MODEL_DIR.mkdir(parents=True, exist_ok=True)
    face_path = MODEL_DIR / "face_landmarker.task"
    pose_path = MODEL_DIR / "pose_landmarker_lite.task"
    if not face_path.exists():
        urllib.request.urlretrieve(FACE_MODEL_URL, face_path)
    if not pose_path.exists():
        urllib.request.urlretrieve(POSE_MODEL_URL, pose_path)
    return face_path, pose_path


def _vec_sub(a, b):
    return [a[0] - b[0], a[1] - b[1], a[2] - b[2]]


def _euler_from_dir(v):
    vx, vy, vz = v
    yaw = math.atan2(vx, vz if abs(vz) > 1e-6 else 1e-6)
    pitch = math.atan2(-vy, math.hypot(vx, vz) + 1e-6)
    return [round(pitch, 4), round(yaw, 4), 0.0]


def retarget_pose_landmarks(landmarks) -> Dict[str, Any]:
    joints = {}
    for idx, name in POSE_JOINTS.items():
        lm = landmarks[idx]
        # Convert MediaPipe image coords (Y-down) to Y-up rig space
        joints[name] = [round(lm.x - 0.5, 4), round(0.5 - lm.y, 4), round(-lm.z, 4)]

    hips = [
        round((joints["LeftHip"][i] + joints["RightHip"][i]) * 0.5, 4) for i in range(3)
    ]
    chest = [
        round((joints["LeftShoulder"][i] + joints["RightShoulder"][i]) * 0.5, 4) for i in range(3)
    ]
    bones = {
        "Hips": {"pos": hips, "rot": _euler_from_dir(_vec_sub(chest, hips))},
        "Spine": {"pos": chest, "rot": _euler_from_dir(_vec_sub(joints["Head"], chest))},
        "LeftUpperArm": {"rot": _euler_from_dir(_vec_sub(joints["LeftElbow"], joints["LeftShoulder"]))},
        "LeftForeArm": {"rot": _euler_from_dir(_vec_sub(joints["LeftWrist"], joints["LeftElbow"]))},
        "RightUpperArm": {"rot": _euler_from_dir(_vec_sub(joints["RightElbow"], joints["RightShoulder"]))},
        "RightForeArm": {"rot": _euler_from_dir(_vec_sub(joints["RightWrist"], joints["RightElbow"]))},
        "LeftThigh": {"rot": _euler_from_dir(_vec_sub(joints["LeftKnee"], joints["LeftHip"]))},
        "RightThigh": {"rot": _euler_from_dir(_vec_sub(joints["RightKnee"], joints["RightHip"]))},
    }
    return {"joints": joints, "retargeted_bones": bones}


def process_video_to_mocap(video_path: Path, out_dir: Path = ANIM_OUT_DIR, max_frames: int = 360) -> Path:
    import cv2
    import mediapipe as mp
    from mediapipe.tasks import python as mp_python
    from mediapipe.tasks.python import vision

    face_model, pose_model = ensure_models()
    out_dir.mkdir(parents=True, exist_ok=True)

    face_opts = vision.FaceLandmarkerOptions(
        base_options=mp_python.BaseOptions(model_asset_path=str(face_model)),
        output_face_blendshapes=True,
        output_facial_transformation_matrixes=True,
        num_faces=1,
        running_mode=vision.RunningMode.VIDEO,
    )
    pose_opts = vision.PoseLandmarkerOptions(
        base_options=mp_python.BaseOptions(model_asset_path=str(pose_model)),
        running_mode=vision.RunningMode.VIDEO,
    )

    cap = cv2.VideoCapture(str(video_path))
    if not cap.isOpened():
        raise RuntimeError(f"Unable to open video: {video_path}")

    fps = cap.get(cv2.CAP_PROP_FPS) or 24.0
    frames_out: List[Dict[str, Any]] = []

    with vision.FaceLandmarker.create_from_options(face_opts) as face_lm, \
         vision.PoseLandmarker.create_from_options(pose_opts) as pose_lm:
        frame_idx = 0
        while frame_idx < max_frames:
            ok, bgr = cap.read()
            if not ok:
                break
            rgb = cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB)
            mp_img = mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb)
            ts_ms = int((frame_idx / fps) * 1000)

            f_res = face_lm.detect_for_video(mp_img, ts_ms)
            p_res = pose_lm.detect_for_video(mp_img, ts_ms)

            blendshapes = {k: 0.0 for k in ARKIT_52_BLENDSHAPES}
            if f_res.face_blendshapes:
                for cat in f_res.face_blendshapes[0]:
                    if cat.category_name in blendshapes:
                        blendshapes[cat.category_name] = round(float(cat.score), 4)

            pose_data = None
            if p_res.pose_world_landmarks:
                pose_data = retarget_pose_landmarks(p_res.pose_world_landmarks[0])
            elif p_res.pose_landmarks:
                pose_data = retarget_pose_landmarks(p_res.pose_landmarks[0])

            frames_out.append({
                "frame": frame_idx,
                "time_s": round(frame_idx / fps, 4),
                "arkit_blendshapes": blendshapes,
                "skeleton": pose_data,
            })
            frame_idx += 1

    cap.release()

    payload = {
        "schema": "SINGULARITY_MOCAP_ARKIT52_V1",
        "source_type": "video_to_mocap",
        "source_file": video_path.name,
        "fps": round(fps, 2),
        "frame_count": len(frames_out),
        "blendshape_count": len(ARKIT_52_BLENDSHAPES),
        "created_at": int(time.time()),
        "frames": frames_out,
    }
    out_file = out_dir / f"{video_path.stem}_arkit52_mocap.json"
    out_file.write_text(json.dumps(payload, indent=2))
    return out_file


def synthesize_text_to_motion(prompt: str, duration_s: float = 3.0, fps: int = 24, out_dir: Path = ANIM_OUT_DIR) -> Path:
    """Zero-cost neural-style procedural Text-to-Motion clip generator outputting 52 ARKit + Skeletal Rig JSON."""
    out_dir.mkdir(parents=True, exist_ok=True)
    p = prompt.lower()
    if any(k in p for k in ("run", "sprint", "chase")):
        style = "run"
    elif any(k in p for k in ("walk", "patrol", "approach")):
        style = "walk"
    elif any(k in p for k in ("point", "evidence", "brief", "host", "news", "anchor")):
        style = "broadcast_host"
    elif any(k in p for k in ("crouch", "cover", "duck", "blast")):
        style = "crouch_cover"
    else:
        style = "dramatic_idle"

    total_frames = max(int(round(duration_s * fps)), 24)
    frames_out: List[Dict[str, Any]] = []

    for f in range(total_frames):
        t = f / fps
        phase = t * (9.0 if style == "run" else 4.8 if style == "walk" else 2.6)
        bs = {k: 0.0 for k in ARKIT_52_BLENDSHAPES}

        # Natural blink every ~2.4s + speaking cadence for broadcast_host
        blink = 1.0 if (abs((t % 2.4) - 1.2) < 0.06) else 0.0
        bs["eyeBlinkLeft"] = blink
        bs["eyeBlinkRight"] = blink

        if style == "broadcast_host":
            bs["jawOpen"] = round(max(0.0, math.sin(t * 14.0) * 0.35 + math.sin(t * 6.5) * 0.25), 4)
            bs["browInnerUp"] = round(0.18 + 0.12 * math.sin(t * 2.1), 4)
            bs["mouthSmileLeft"] = 0.14
            bs["mouthSmileRight"] = 0.14
        elif style in ("run", "crouch_cover"):
            bs["browDownLeft"] = 0.45
            bs["browDownRight"] = 0.45
            bs["jawOpen"] = round(0.15 + 0.1 * abs(math.sin(phase)), 4)

        hip_y = 0.72 if style == "crouch_cover" else (1.0 + 0.06 * abs(math.sin(phase)))
        fwd_z = (t * 3.2) if style == "run" else ((t * 1.35) if style == "walk" else 0.0)
        arm_swing = math.sin(phase) * (0.95 if style == "run" else 0.45 if style == "walk" else 0.22)
        leg_swing = math.sin(phase) * (0.85 if style == "run" else 0.48 if style == "walk" else 0.0)

        bones = {
            "Hips": {"pos": [0.0, round(hip_y, 4), round(-fwd_z, 4)], "rot": [0.0, round(math.sin(phase * 0.5) * 0.08, 4), 0.0]},
            "Spine": {"pos": [0.0, round(hip_y + 0.42, 4), round(-fwd_z, 4)], "rot": [0.18 if style == "crouch_cover" else 0.04, 0.0, 0.0]},
            "LeftUpperArm": {"rot": [round(arm_swing, 4), 0.0, -0.15]},
            "RightUpperArm": {"rot": [round(-arm_swing if style != "broadcast_host" else -0.55 + 0.25 * math.sin(t * 3.0), 4), 0.0, 0.15]},
            "LeftThigh": {"rot": [round(-leg_swing, 4), 0.0, 0.0]},
            "RightThigh": {"rot": [round(leg_swing, 4), 0.0, 0.0]},
        }
        frames_out.append({
            "frame": f,
            "time_s": round(t, 4),
            "arkit_blendshapes": bs,
            "skeleton": {"retargeted_bones": bones},
        })

    slug = "".join(c if c.isalnum() else "_" for c in prompt.strip().lower())[:32].strip("_") or style
    out_file = out_dir / f"t2m_{slug}_{int(time.time()) % 10000}.json"
    payload = {
        "schema": "SINGULARITY_MOCAP_ARKIT52_V1",
        "source_type": "text_to_motion",
        "prompt": prompt,
        "motion_style": style,
        "fps": fps,
        "frame_count": len(frames_out),
        "blendshape_count": len(ARKIT_52_BLENDSHAPES),
        "created_at": int(time.time()),
        "frames": frames_out,
    }
    out_file.write_text(json.dumps(payload, indent=2))
    return out_file


def main():
    p = argparse.ArgumentParser(description="Singularity MediaPipe ARKit-52 Mocap & Text-to-Motion Worker")
    p.add_argument("--video", type=str, default="", help="Input iPhone/camera video (.mov/.mp4) for ARKit-52 + Pose capture")
    p.add_argument("--prompt", type=str, default="", help="Text-to-Motion prompt to synthesize animation JSON")
    p.add_argument("--duration", type=float, default=3.0, help="Duration in seconds for text-to-motion")
    p.add_argument("--out", type=str, default=str(ANIM_OUT_DIR), help="Output animations directory")
    args = p.parse_args()

    out_dir = Path(args.out)
    if args.video:
        out_path = process_video_to_mocap(Path(args.video), out_dir=out_dir)
        print(json.dumps({"status": "ok", "mode": "video_to_mocap", "output": str(out_path)}))
    elif args.prompt:
        out_path = synthesize_text_to_motion(args.prompt, duration_s=args.duration, out_dir=out_dir)
        print(json.dumps({"status": "ok", "mode": "text_to_motion", "output": str(out_path)}))
    else:
        raise SystemExit("Provide --video <path> or --prompt <text>")


if __name__ == "__main__":
    main()
