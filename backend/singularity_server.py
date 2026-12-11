# SINGULARITY ENGINE R&D — Autonomous Studio, MLX Physics & Cinema Orchestrator
import json
import time
import uuid
import shutil
import threading
import subprocess
from pathlib import Path
from typing import List, Optional, Dict, Any, Set
from fastapi import FastAPI, BackgroundTasks, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from mlx_cognitive_actors import MLXCognitiveActorEngine
from mlx_physics_surrogate import MLXNeuralPhysicsSurrogate
from showrunner_pipeline import run_autonomous_episode

try:
    import mlx.core as mx
    HAS_MLX = True
except ImportError:
    HAS_MLX = False

try:
    import opentimelineio as otio
    HAS_OTIO = True
except ImportError:
    HAS_OTIO = False

app = FastAPI(title="SINGULARITY ENGINE R&D — Autonomous Studio & MLX Core")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

BASE_DIR = Path.home() / "Desktop" / "SINGULARITY_ENGINE_RD"
CLOUD_BUS = BASE_DIR / "cloud_drive_5tb"
TOOLS_DIR = CLOUD_BUS / "Tools_And_Enhancements"
LUTS_DIR = TOOLS_DIR / "luts"
MATERIALX_DIR = TOOLS_DIR / "materialx"
OPENUSD_DIR = TOOLS_DIR / "openusd"
BLENDER_PLUGINS_DIR = TOOLS_DIR / "Blender_Plugins_And_Assets"
BLENDER_SCRIPT = BASE_DIR / "backend" / "blender_cinema_master.py"
BLENDER_BIN = Path("/Applications/Blender.app/Contents/MacOS/Blender")
MOCAP_PYTHON = BASE_DIR / ".venv_mocap" / "bin" / "python3"
MOCAP_WORKER = BASE_DIR / "backend" / "mocap_worker.py"
PUBLISH_WORKER = BASE_DIR / "backend" / "publish_prep.py"
READY_TO_PUBLISH_DIR = CLOUD_BUS / "READY_TO_PUBLISH"
SHARED_BUS_DIR = CLOUD_BUS / "shared_bus"
ANIMATIONS_DIR = SHARED_BUS_DIR / "animations"
MOCAP_INBOX_DIR = SHARED_BUS_DIR / "mocap_inbox"

for sub in ["01_FOIA_INGEST", "02_NEURAL_ASSETS", "03_REPLAY_VAULT", "04_MASTERS"]:
    (CLOUD_BUS / sub).mkdir(parents=True, exist_ok=True)
ANIMATIONS_DIR.mkdir(parents=True, exist_ok=True)
MOCAP_INBOX_DIR.mkdir(parents=True, exist_ok=True)

app.mount("/masters", StaticFiles(directory=str(CLOUD_BUS / "04_MASTERS")), name="masters")


def scan_enhancements_bus() -> Dict[str, Any]:
    def list_exts(folder: Path, exts: tuple) -> List[Dict[str, str]]:
        if not folder.exists():
            return []
        return [
            {"name": p.name, "path": str(p)}
            for p in sorted(folder.iterdir())
            if p.is_file() and p.suffix.lower() in exts
        ]

    return {
        "luts": list_exts(LUTS_DIR, (".cube", ".3dl")),
        "materialx": list_exts(MATERIALX_DIR, (".mtlx",)),
        "openusd": list_exts(OPENUSD_DIR, (".usd", ".usda", ".usdc", ".usdz")),
        "blender_scripts": list_exts(BLENDER_PLUGINS_DIR, (".py", ".json")),
    }


def resolve_lookdev_assets(lookdev: str, lut_name: Optional[str], mtlx_name: Optional[str], usd_stage: Optional[str]):
    default_lut = "netflix_noir_35mm.cube" if lookdev == "noir" else "pixar_warm_agx.cube"
    default_mtlx = "noir_wet_asphalt.mtlx" if lookdev == "noir" else "pixar_sss_skin.mtlx"
    default_usd = "singularity_soundstage.usda"

    lut_path = LUTS_DIR / (lut_name or default_lut)
    mtlx_path = MATERIALX_DIR / (mtlx_name or default_mtlx)
    usd_path = OPENUSD_DIR / (usd_stage or default_usd)

    return (
        lut_path if lut_path.exists() else None,
        mtlx_path if mtlx_path.exists() else None,
        usd_path if usd_path.exists() else None,
    )


physics_surrogate = MLXNeuralPhysicsSurrogate()
cognitive_engine = MLXCognitiveActorEngine()


class PhysicsSurrogateRequest(BaseModel):
    domain: str = "cloth"
    wind_vec: List[float] = [1.2, 0.0, -0.4]
    vel_vec: List[float] = [0.5, 0.0, 0.8]
    stiffness: float = 0.65
    steps: int = 8


class ShowrunnerRequest(BaseModel):
    title: str = "Autonomous_Episode"
    lookdev: str = "noir"
    dialogue: str
    lut_name: Optional[str] = None
    materialx_name: Optional[str] = None
    usd_stage: Optional[str] = None
    render_3d: bool = False


class TextToMotionRequest(BaseModel):
    prompt: str
    duration_s: float = 3.0


class CinemaRenderRequest(BaseModel):
    title: str
    lookdev: str
    total_frames: int
    input_log: List[int]
    lut_name: Optional[str] = None
    materialx_name: Optional[str] = None
    usd_stage: Optional[str] = None
    mocap_name: Optional[str] = None


@app.get("/api/enhancements")
async def get_enhancements_catalog():
    return {
        "tools_root": str(TOOLS_DIR),
        "catalog": scan_enhancements_bus(),
    }


@app.post("/api/swarm/ingest")
async def run_foia_watch_folder_swarm():
    indexed = list((CLOUD_BUS / "02_NEURAL_ASSETS").glob("*"))
    enh = scan_enhancements_bus()
    sample_script = {
        "case_id": "FOIA-2026-704",
        "source": "CourtListener / MuckRock Public Docket",
        "beats": [
            {"host": "Karma", "line": "Unsealed docket records confirm the timestamp discrepancy at 02:14 AM."},
            {"host": "Justice", "line": "Cross-referencing body-cam metadata against the 3D crime-scene reconstruction now."}
        ]
    }
    script_path = CLOUD_BUS / "01_FOIA_INGEST" / "latest_vetted_script.json"
    script_path.write_text(json.dumps(sample_script, indent=2))
    return {
        "status": "FOIA + 5TB Cloud Indexed",
        "assets_indexed": len(indexed) + len(enh["luts"]) + len(enh["materialx"]) + len(enh["openusd"]),
        "enhancements": {k: len(v) for k, v in enh.items()},
        "script": str(script_path),
    }


class DialogueRequest(BaseModel):
    character: str
    context: str
    use_llm: bool = True


@app.post("/api/actor/dialogue")
async def generate_mlx_actor_dialogue(req: DialogueRequest):
    sim_out = physics_surrogate.predict_batch(
        domain="cloth",
        wind_vec=[1.2, 0.0, -0.4],
        vel_vec=[0.5, 0.0, 0.8],
        stiffness=0.65,
        steps=4,
    )
    disp = sim_out["final_displacement"]
    result = cognitive_engine.promote_and_act(
        agent_id=req.character,
        role="Field Investigator",
        world_context=req.context,
        use_llm=req.use_llm,
    )
    return {
        "character": req.character,
        "line": result["dialogue"],
        "emotion": result["emotion"],
        "next_goal": result["next_goal"],
        "cloth_surrogate_offset": disp,
        "mlx_lm_active": result["mlx_lm_active"],
    }


def execute_showrunner_job(job_id: str, req: ShowrunnerRequest):
    cognitive_engine.unload_for_blender_render()
    job_dir = CLOUD_BUS / "04_MASTERS" / job_id
    job_dir.mkdir(parents=True, exist_ok=True)
    replay_file = CLOUD_BUS / "03_REPLAY_VAULT" / f"{job_id}_replay.json"
    replay_file.write_text(json.dumps({"engine": "SINGULARITY_Q16", "inputs": [1, 1, 8, 8, 2, 4, 1, 8]}, indent=2))

    lut_path, mtlx_path, usd_path = resolve_lookdev_assets(
        req.lookdev, req.lut_name, req.materialx_name, req.usd_stage
    )

    if req.render_3d and BLENDER_BIN.exists():
        cmd = [
            str(BLENDER_BIN), "--background", "--python", str(BLENDER_SCRIPT), "--",
            "--replay", str(replay_file),
            "--lookdev", req.lookdev,
            "--max-frames", "24",
            "--out", str(job_dir),
        ]
        if usd_path:
            cmd.extend(["--usd", str(usd_path)])
        if mtlx_path:
            cmd.extend(["--mtlx", str(mtlx_path)])
        subprocess.run(cmd, check=False)

    run_autonomous_episode(
        job_dir=job_dir,
        title=req.title,
        lookdev=req.lookdev,
        dialogue=req.dialogue,
        lut_path=lut_path,
    )


@app.post("/api/showrunner/assemble")
async def assemble_showrunner_episode(req: ShowrunnerRequest, bg: BackgroundTasks):
    job_id = f"EP_{req.title[:16].upper().replace(' ', '_')}_{uuid.uuid4().hex[:4].upper()}"
    bg.add_task(execute_showrunner_job, job_id, req)
    return {
        "status": "queued",
        "job_id": job_id,
        "output_dir": str(CLOUD_BUS / "04_MASTERS" / job_id),
    }


@app.post("/api/physics/surrogate")
async def run_mlx_physics_surrogate(req: PhysicsSurrogateRequest):
    return physics_surrogate.predict_batch(
        domain=req.domain,
        wind_vec=req.wind_vec,
        vel_vec=req.vel_vec,
        stiffness=req.stiffness,
        steps=req.steps,
    )


def execute_cinema_pipeline(job_id: str, req: CinemaRenderRequest):
    # Free MLX weights before launching Blender or FFmpeg to stay under 8GB RAM
    cognitive_engine.unload_for_blender_render()

    job_dir = CLOUD_BUS / "04_MASTERS" / job_id
    job_dir.mkdir(parents=True, exist_ok=True)

    replay_file = CLOUD_BUS / "03_REPLAY_VAULT" / f"{job_id}_replay.json"
    replay_file.write_text(json.dumps(req.model_dump(), indent=2))

    otio_path = job_dir / f"{req.title}.otio"
    if HAS_OTIO:
        try:
            tl = otio.schema.Timeline(name=req.title)
            v_track = otio.schema.Track(name="V1_EEVEE_Next_Master", kind=otio.schema.TrackKind.Video)
            clip = otio.schema.Clip(
                name=f"{req.title}_{req.lookdev}",
                media_reference=otio.schema.ExternalReference(target_url=str(job_dir / "master_16x9.mp4")),
                source_range=otio.opentime.TimeRange(
                    start_time=otio.opentime.RationalTime(0, 24),
                    duration=otio.opentime.RationalTime(max(req.total_frames, 120), 24)
                )
            )
            v_track.append(clip)
            tl.tracks.append(v_track)
            otio_path.write_text(tl.to_json_string())
        except Exception:
            otio_path.write_text(json.dumps({
                "OTIO_SCHEMA": "Timeline.1",
                "name": req.title,
                "tracks": {
                    "OTIO_SCHEMA": "Stack.1",
                    "name": "tracks",
                    "children": [{
                        "OTIO_SCHEMA": "Track.1",
                        "name": "V1_EEVEE_Next_Master",
                        "kind": "Video",
                        "children": [{
                            "OTIO_SCHEMA": "Clip.2",
                            "name": f"{req.title}_{req.lookdev}",
                            "media_reference": {
                                "OTIO_SCHEMA": "ExternalReference.1",
                                "target_url": str(job_dir / "master_16x9.mp4")
                            }
                        }]
                    }]
                }
            }, indent=2))

    lut_path, mtlx_path, usd_path = resolve_lookdev_assets(
        req.lookdev, req.lut_name, req.materialx_name, req.usd_stage
    )

    if BLENDER_BIN.exists():
        cmd = [
            str(BLENDER_BIN), "--background", "--python", str(BLENDER_SCRIPT), "--",
            "--replay", str(replay_file),
            "--lookdev", req.lookdev,
            "--out", str(job_dir),
        ]
        if usd_path:
            cmd.extend(["--usd", str(usd_path)])
        if mtlx_path:
            cmd.extend(["--mtlx", str(mtlx_path)])
        if req.mocap_name:
            mocap_path = ANIMATIONS_DIR / req.mocap_name
            if mocap_path.exists():
                cmd.extend(["--mocap", str(mocap_path)])
        subprocess.run(cmd, check=False)

    if shutil.which("ffmpeg"):
        master_16x9 = job_dir / "master_16x9.mp4"
        short_9x16 = job_dir / "tiktok_reels_9x16.mp4"
        vf_16x9 = f"lut3d=file='{lut_path}'" if lut_path else "null"
        png_frames = sorted(job_dir.glob("frame_*.png"))
        if png_frames:
            ffmpeg_in = ["-framerate", "24", "-i", str(job_dir / "frame_%04d.png")]
        else:
            ffmpeg_in = ["-f", "lavfi", "-i", "color=c=0x0b101b:s=1920x1080:d=3"]
        subprocess.run([
            "ffmpeg", "-y", *ffmpeg_in,
            "-vf", vf_16x9,
            "-pix_fmt", "yuv420p",
            "-c:v", "h264_videotoolbox", "-b:v", "8M", str(master_16x9)
        ], check=False)
        subprocess.run([
            "ffmpeg", "-y", "-i", str(master_16x9),
            "-vf", "crop=ih*(9/16):ih,scale=1080:1920",
            "-pix_fmt", "yuv420p",
            "-c:v", "h264_videotoolbox", "-b:v", "6M", str(short_9x16)
        ], check=False)

    if PUBLISH_WORKER.exists():
        py_exec = str(MOCAP_PYTHON) if MOCAP_PYTHON.exists() else "python3"
        subprocess.run([
            py_exec, str(PUBLISH_WORKER),
            "--job-dir", str(job_dir),
        ], check=False)


@app.post("/api/cinema/render_master")
async def render_cinema_master(req: CinemaRenderRequest, bg: BackgroundTasks):
    job_id = f"SING_{uuid.uuid4().hex[:6].upper()}"
    lut_path, mtlx_path, usd_path = resolve_lookdev_assets(
        req.lookdev, req.lut_name, req.materialx_name, req.usd_stage
    )
    bg.add_task(execute_cinema_pipeline, job_id, req)
    return {
        "status": "queued",
        "job_id": job_id,
        "output_dir": str(CLOUD_BUS / "04_MASTERS" / job_id),
        "applied_assets": {
            "lut": lut_path.name if lut_path else None,
            "materialx": mtlx_path.name if mtlx_path else None,
            "openusd": usd_path.name if usd_path else None,
        },
    }


WATCH_DIR = CLOUD_BUS / "watch_cases"
WATCH_STATE_FILE = BASE_DIR / ".local_cache" / "processed_watch_cases.json"


def _load_processed() -> set:
    if WATCH_STATE_FILE.exists():
        try:
            return set(json.loads(WATCH_STATE_FILE.read_text()))
        except Exception:
            return set()
    return set()


def _save_processed(seen: set):
    WATCH_STATE_FILE.parent.mkdir(parents=True, exist_ok=True)
    WATCH_STATE_FILE.write_text(json.dumps(sorted(seen), indent=2))


def run_video_mocap(video_path: Path):
    if not MOCAP_PYTHON.exists() or not MOCAP_WORKER.exists():
        return
    subprocess.run([
        str(MOCAP_PYTHON), str(MOCAP_WORKER),
        "--video", str(video_path),
        "--out", str(ANIMATIONS_DIR),
    ], check=False)


def watch_cases_loop():
    WATCH_DIR.mkdir(parents=True, exist_ok=True)
    SHARED_BUS_DIR.mkdir(parents=True, exist_ok=True)
    MOCAP_INBOX_DIR.mkdir(parents=True, exist_ok=True)
    seen = _load_processed()
    while True:
        try:
            # 1. Watch for iPhone / camera videos across watch_cases, shared_bus, and shared_bus/mocap_inbox
            for vdir in (WATCH_DIR, SHARED_BUS_DIR, MOCAP_INBOX_DIR):
                if not vdir.exists():
                    continue
                for vf in sorted(vdir.iterdir()):
                    if not vf.is_file() or vf.suffix.lower() not in (".mov", ".mp4", ".m4v"):
                        continue
                    vkey = f"video:{vf.name}:{int(vf.stat().st_mtime)}"
                    if vkey in seen:
                        continue
                    seen.add(vkey)
                    _save_processed(seen)
                    run_video_mocap(vf)

            # 2. Watch for case files (.txt/.md/.pdf)
            for f in sorted(WATCH_DIR.iterdir()):
                if not f.is_file() or f.suffix.lower() not in (".txt", ".md", ".pdf"):
                    continue
                key = f"{f.name}:{int(f.stat().st_mtime)}"
                if key in seen:
                    continue
                seen.add(key)
                _save_processed(seen)
                snippet = f.read_text(errors="ignore")[:400] if f.suffix.lower() != ".pdf" else f"PDF Case File: {f.name}"
                beat = cognitive_engine.promote_and_act(
                    agent_id="Karma",
                    role="Investigative Host",
                    world_context=snippet,
                    use_llm=False,
                )
                job_id = f"CASE_{f.stem[:18].upper()}_{uuid.uuid4().hex[:4].upper()}"
                req = CinemaRenderRequest(
                    title=f.stem,
                    lookdev="noir",
                    total_frames=24,
                    input_log=[1, 1, 8, 8, 2, 4, 1, 8],
                )
                job_dir = CLOUD_BUS / "04_MASTERS" / job_id
                job_dir.mkdir(parents=True, exist_ok=True)
                (job_dir / "episode_script.json").write_text(json.dumps({
                    "source_file": f.name,
                    "host_beat": beat,
                }, indent=2))
                execute_cinema_pipeline(job_id, req)
        except Exception as exc:
            print(f"[watch_cases] error: {exc}")
        time.sleep(5)


@app.on_event("startup")
def start_watch_folder_daemon():
    t = threading.Thread(target=watch_cases_loop, daemon=True)
    t.start()


@app.get("/api/mocap/animations")
async def list_mocap_animations():
    clips = []
    if ANIMATIONS_DIR.exists():
        files = sorted(ANIMATIONS_DIR.glob("*.json"), key=lambda p: p.stat().st_mtime, reverse=True)
        for f in files[:50]:
            clips.append({
                "name": f.name,
                "size_bytes": f.stat().st_size,
                "updated_at": int(f.stat().st_mtime),
            })
    return {"animations_dir": str(ANIMATIONS_DIR), "animations": clips}


@app.post("/api/mocap/text2motion")
async def generate_text_to_motion(req: TextToMotionRequest):
    py_exec = str(MOCAP_PYTHON) if MOCAP_PYTHON.exists() else "python3"
    res = subprocess.run([
        py_exec, str(MOCAP_WORKER),
        "--prompt", req.prompt,
        "--duration", str(req.duration_s),
        "--out", str(ANIMATIONS_DIR),
    ], capture_output=True, text=True, check=False)
    if res.returncode != 0:
        return {"status": "error", "detail": res.stderr.strip()}
    return json.loads(res.stdout.strip().splitlines()[-1])


@app.get("/api/masters")
async def list_rendered_masters():
    masters_root = CLOUD_BUS / "04_MASTERS"
    jobs = []
    if masters_root.exists():
        dirs = [d for d in masters_root.iterdir() if d.is_dir()]
        dirs.sort(key=lambda d: d.stat().st_mtime, reverse=True)
        for d in dirs[:30]:
            m16 = d / "master_16x9.mp4"
            m9_cap = d / "tiktok_reels_9x16_captioned.mp4"
            m9 = m9_cap if (m9_cap.exists() and m9_cap.stat().st_size > 0) else (d / "tiktok_reels_9x16.mp4")
            otio_files = list(d.glob("*.otio"))
            pngs = list(d.glob("frame_*.png"))
            jobs.append({
                "job_id": d.name,
                "updated_at": int(d.stat().st_mtime),
                "has_16x9": m16.exists() and m16.stat().st_size > 0,
                "has_9x16": m9.exists() and m9.stat().st_size > 0,
                "captioned": m9 == m9_cap and m9_cap.exists(),
                "url_16x9": f"/masters/{d.name}/master_16x9.mp4" if m16.exists() else None,
                "url_9x16": f"/masters/{d.name}/{m9.name}" if m9.exists() else None,
                "otio": otio_files[0].name if otio_files else None,
                "png_count": len(pngs),
            })
    return {"masters": jobs}


@app.get("/api/publish/ready")
async def list_ready_to_publish():
    meta_dir = READY_TO_PUBLISH_DIR / "Metadata"
    manifests = []
    if meta_dir.exists():
        for mf in sorted(meta_dir.glob("*_publish_manifest.json"), key=lambda p: p.stat().st_mtime, reverse=True)[:30]:
            try:
                manifests.append(json.loads(mf.read_text()))
            except Exception:
                continue
    return {"ready_dir": str(READY_TO_PUBLISH_DIR), "count": len(manifests), "items": manifests}


@app.post("/api/publish/stage/{job_id}")
async def stage_job_for_publish(job_id: str):
    job_dir = CLOUD_BUS / "04_MASTERS" / job_id
    if not job_dir.exists():
        return {"status": "not_found", "job_id": job_id}
    py_exec = str(MOCAP_PYTHON) if MOCAP_PYTHON.exists() else "python3"
    res = subprocess.run([py_exec, str(PUBLISH_WORKER), "--job-dir", str(job_dir)], capture_output=True, text=True, check=False)
    if res.returncode != 0:
        return {"status": "error", "detail": res.stderr.strip()}
    return json.loads(res.stdout)


class CoDirectorRelay:
    def __init__(self):
        self.clients: Set[WebSocket] = set()
        self.latest_state: Dict[str, Any] = {
            "type": "director_sync",
            "cam_angle": "WIDE",
            "lookdev": "pixar",
            "vcam": None,
            "updated_at": int(time.time()),
        }

    async def connect(self, ws: WebSocket):
        await ws.accept()
        self.clients.add(ws)
        await ws.send_json(self.latest_state)

    def disconnect(self, ws: WebSocket):
        self.clients.discard(ws)

    async def broadcast(self, sender: WebSocket, payload: Dict[str, Any]):
        payload["updated_at"] = int(time.time())
        self.latest_state = {**self.latest_state, **payload}
        dead: List[WebSocket] = []
        for client in list(self.clients):
            if client is sender:
                continue
            try:
                await client.send_json(self.latest_state)
            except Exception:
                dead.append(client)
        for d in dead:
            self.disconnect(d)


codirector_relay = CoDirectorRelay()


@app.websocket("/ws/codirector")
async def ws_codirector(ws: WebSocket):
    await codirector_relay.connect(ws)
    try:
        while True:
            msg = await ws.receive_json()
            if isinstance(msg, dict):
                await codirector_relay.broadcast(ws, msg)
    except WebSocketDisconnect:
        codirector_relay.disconnect(ws)
    except Exception:
        codirector_relay.disconnect(ws)


@app.get("/api/health")
async def health():
    enh = scan_enhancements_bus()
    anim_count = len(list(ANIMATIONS_DIR.glob("*.json"))) if ANIMATIONS_DIR.exists() else 0
    return {
        "engine": "SINGULARITY_ENGINE_RD",
        "mlx_active": HAS_MLX,
        "otio_active": HAS_OTIO,
        "blender_installed": BLENDER_BIN.exists(),
        "mocap_ready": MOCAP_PYTHON.exists() and MOCAP_WORKER.exists(),
        "animations_count": anim_count,
        "watch_folder": str(WATCH_DIR),
        "enhancements": {k: len(v) for k, v in enh.items()},
    }


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)
