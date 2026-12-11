#!/usr/bin/env python3
# SINGULARITY ENGINE R&D — Automated Multi-Platform Publishing, Word-Timed SRT & 9:16 Caption Burn-In
import argparse
import json
import shutil
import subprocess
import tempfile
import time
from pathlib import Path
from typing import List, Tuple, Dict, Any

BASE_DIR = Path.home() / "Desktop" / "SINGULARITY_ENGINE_RD"
CLOUD_BUS = BASE_DIR / "cloud_drive_5tb"
READY_ROOT = CLOUD_BUS / "READY_TO_PUBLISH"
YT_DIR = READY_ROOT / "16x9_YouTube"
SHORT_DIR = READY_ROOT / "9x16_TikTok_Reels_Shorts"
META_DIR = READY_ROOT / "Metadata"

FONT_CANDIDATES = [
    "/System/Library/Fonts/Supplemental/Impact.ttf",
    "/System/Library/Fonts/Supplemental/Arial Bold.ttf",
    "/System/Library/Fonts/Helvetica.ttc",
]


def _fmt_srt_time(seconds: float) -> str:
    ms = int(round(max(seconds, 0.0) * 1000))
    hrs, rem = divmod(ms, 3600000)
    mins, rem = divmod(rem, 60000)
    secs, millis = divmod(rem, 1000)
    return f"{hrs:02d}:{mins:02d}:{secs:02d},{millis:03d}"


def probe_duration(video_path: Path, default_s: float = 3.0) -> float:
    if not shutil.which("ffprobe") or not video_path.exists():
        return default_s
    res = subprocess.run(
        [
            "ffprobe", "-v", "error", "-show_entries", "format=duration",
            "-of", "default=noprint_wrappers=1:nokey=1", str(video_path),
        ],
        capture_output=True, text=True, check=False,
    )
    try:
        val = float(res.stdout.strip())
        return val if val > 0.1 else default_s
    except Exception:
        return default_s


def extract_dialogue_text(job_dir: Path, explicit_text: str = "") -> str:
    if explicit_text.strip():
        return explicit_text.strip()

    ep_script = job_dir / "episode_script.json"
    if ep_script.exists():
        try:
            data = json.loads(ep_script.read_text())
            beat = data.get("host_beat") or {}
            line = beat.get("dialogue") or beat.get("line") or ""
            if line:
                return line
        except Exception:
            pass

    foia_script = CLOUD_BUS / "01_FOIA_INGEST" / "latest_vetted_script.json"
    if foia_script.exists():
        try:
            data = json.loads(foia_script.read_text())
            beats = data.get("beats") or []
            joined = " ".join(b.get("line", "") for b in beats if b.get("line"))
            if joined.strip():
                return joined.strip()
        except Exception:
            pass

    return "UNSEALED RECORD CONFIRMS TIMESTAMP DISCREPANCY LIVE BROADCAST"


def build_word_timed_cues(text: str, duration_s: float, words_per_cue: int = 3) -> List[Tuple[float, float, str]]:
    words = [w.strip() for w in text.replace("\n", " ").split() if w.strip()]
    if not words:
        words = ["BREAKING", "INVESTIGATION", "LIVE"]
    chunks = [" ".join(words[i:i + words_per_cue]) for i in range(0, len(words), words_per_cue)]
    step = duration_s / max(len(chunks), 1)
    cues: List[Tuple[float, float, str]] = []
    for idx, chunk in enumerate(chunks):
        start = idx * step
        end = min(duration_s, (idx + 1) * step)
        if end - start < 0.08:
            end = start + 0.08
        cues.append((start, end, chunk.upper()))
    return cues


def write_srt(cues: List[Tuple[float, float, str]], srt_path: Path) -> Path:
    lines = []
    for i, (start, end, text) in enumerate(cues, start=1):
        lines.append(f"{i}\n{_fmt_srt_time(start)} --> {_fmt_srt_time(end)}\n{text}\n")
    srt_path.write_text("\n".join(lines), encoding="utf-8")
    return srt_path


def _load_font(size: int):
    from PIL import ImageFont
    for fp in FONT_CANDIDATES:
        if Path(fp).exists():
            try:
                return ImageFont.truetype(fp, size)
            except Exception:
                continue
    return ImageFont.load_default()


def render_caption_plate(text: str, out_png: Path, width: int = 1080, height: int = 1920):
    from PIL import Image, ImageDraw
    img = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    font = _load_font(78)

    bbox = draw.textbbox((0, 0), text, font=font, stroke_width=6)
    tw = bbox[2] - bbox[0]
    th = bbox[3] - bbox[1]
    if tw > width - 100:
        font = _load_font(58)
        bbox = draw.textbbox((0, 0), text, font=font, stroke_width=5)
        tw = bbox[2] - bbox[0]
        th = bbox[3] - bbox[1]

    x = (width - tw) // 2
    y = int(height * 0.72) - (th // 2)

    # High-retention broadcast dark pill behind text
    pad_x, pad_y = 34, 22
    draw.rounded_rectangle(
        [x - pad_x, y - pad_y, x + tw + pad_x, y + th + pad_y],
        radius=22,
        fill=(8, 12, 22, 205),
        outline=(239, 68, 68, 235),
        width=4,
    )
    # High-contrast yellow caption text with crisp black stroke
    draw.text(
        (x, y),
        text,
        font=font,
        fill=(250, 204, 21, 255),
        stroke_width=6,
        stroke_fill=(0, 0, 0, 255),
    )
    img.save(out_png)


def burn_captions_9x16_videotoolbox(in_9x16: Path, out_9x16: Path, cues: List[Tuple[float, float, str]]) -> bool:
    if not in_9x16.exists() or not shutil.which("ffmpeg"):
        return False

    with tempfile.TemporaryDirectory(prefix="sing_cap_") as tmp:
        tmp_dir = Path(tmp)
        inputs = ["-i", str(in_9x16)]
        filter_parts = []
        last_stream = "[0:v]"

        for idx, (start, end, text) in enumerate(cues, start=1):
            plate = tmp_dir / f"cap_{idx:03d}.png"
            render_caption_plate(text, plate)
            inputs.extend(["-i", str(plate)])
            next_stream = f"[v{idx}]"
            filter_parts.append(
                f"{last_stream}[{idx}:v]overlay=0:0:enable='between(t,{start:.3f},{end:.3f})'{next_stream}"
            )
            last_stream = next_stream

        filter_complex = ";".join(filter_parts)
        cmd = [
            "ffmpeg", "-y", *inputs,
            "-filter_complex", filter_complex,
            "-map", last_stream,
            "-map", "0:a?",
            "-pix_fmt", "yuv420p",
            "-c:v", "h264_videotoolbox", "-b:v", "6M",
            "-c:a", "copy",
            str(out_9x16),
        ]
        res = subprocess.run(cmd, capture_output=True, text=True, check=False)
        return res.returncode == 0 and out_9x16.exists() and out_9x16.stat().st_size > 0


def stage_ready_to_publish(job_dir: Path, dialogue_override: str = "") -> Dict[str, Any]:
    for d in (YT_DIR, SHORT_DIR, META_DIR):
        d.mkdir(parents=True, exist_ok=True)

    job_id = job_dir.name
    src_16x9 = job_dir / "master_16x9.mp4"
    src_9x16 = job_dir / "tiktok_reels_9x16.mp4"

    duration_s = probe_duration(src_9x16 if src_9x16.exists() else src_16x9, default_s=3.0)
    dialogue = extract_dialogue_text(job_dir, dialogue_override)
    cues = build_word_timed_cues(dialogue, duration_s, words_per_cue=3)

    job_srt = write_srt(cues, job_dir / "captions.srt")
    staged_srt = write_srt(cues, META_DIR / f"{job_id}_captions.srt")

    staged_16x9 = YT_DIR / f"{job_id}_16x9_master.mp4"
    staged_16x9_srt = YT_DIR / f"{job_id}_16x9_master.srt"
    if src_16x9.exists():
        # Soft-mux SRT track into YouTube MP4 when possible, else clean copy
        mux = subprocess.run([
            "ffmpeg", "-y", "-i", str(src_16x9), "-i", str(job_srt),
            "-c:v", "copy", "-c:a", "copy", "-c:s", "mov_text",
            "-metadata:s:s:0", "language=eng", str(staged_16x9)
        ], capture_output=True, check=False)
        if mux.returncode != 0 or not staged_16x9.exists() or staged_16x9.stat().st_size == 0:
            shutil.copy2(src_16x9, staged_16x9)
        shutil.copy2(job_srt, staged_16x9_srt)

    job_captioned_9x16 = job_dir / "tiktok_reels_9x16_captioned.mp4"
    staged_9x16 = SHORT_DIR / f"{job_id}_9x16_captioned.mp4"
    burned_ok = False
    if src_9x16.exists():
        burned_ok = burn_captions_9x16_videotoolbox(src_9x16, job_captioned_9x16, cues)
        if burned_ok:
            shutil.copy2(job_captioned_9x16, staged_9x16)
        else:
            shutil.copy2(src_9x16, staged_9x16)

    otio_files = list(job_dir.glob("*.otio"))
    manifest = {
        "schema": "SINGULARITY_PUBLISH_MANIFEST_V1",
        "job_id": job_id,
        "staged_at": int(time.time()),
        "duration_s": round(duration_s, 3),
        "cue_count": len(cues),
        "captions_burned_9x16": burned_ok,
        "dialogue": dialogue,
        "deliverables": {
            "youtube_16x9": str(staged_16x9) if staged_16x9.exists() else None,
            "youtube_srt": str(staged_16x9_srt) if staged_16x9_srt.exists() else None,
            "shorts_9x16_captioned": str(staged_9x16) if staged_9x16.exists() else None,
            "metadata_srt": str(staged_srt),
            "otio_timeline": str(otio_files[0]) if otio_files else None,
        },
        "platforms": {
            "youtube": {"title": f"{job_id} — Investigative Reconstruction", "tags": ["TrueCrime", "FOIA", "BodyCam", "JiNXd"]},
            "tiktok_reels_shorts": {"caption": f"{dialogue[:110]} #TrueCrime #FOIA #Shorts #Reels"},
        },
    }
    manifest_path = META_DIR / f"{job_id}_publish_manifest.json"
    manifest_path.write_text(json.dumps(manifest, indent=2))
    return manifest


def main():
    p = argparse.ArgumentParser(description="Singularity Auto-Caption SRT Burn-In & READY_TO_PUBLISH Stager")
    p.add_argument("--job-dir", required=True, help="Path to rendered job folder inside 04_MASTERS/")
    p.add_argument("--dialogue", default="", help="Optional dialogue override for word-timed SRT")
    args = p.parse_args()

    manifest = stage_ready_to_publish(Path(args.job_dir), dialogue_override=args.dialogue)
    print(json.dumps(manifest, indent=2))


if __name__ == "__main__":
    main()
