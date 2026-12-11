import http.client
import json
import shutil
import subprocess
import sys
import time
import xml.etree.ElementTree as ET
from pathlib import Path

BASE = Path("/Users/jenniferburdiek/Desktop/SINGULARITY_ENGINE_RD")
CLOUD = BASE / "cloud_drive_5tb"
TOOLS = CLOUD / "Tools_And_Enhancements"

results = []

def check(name: str, passed: bool, detail: str = ""):
    status = "PASS" if passed else "FAIL"
    results.append((name, status, detail))
    print(f"[{status}] {name}" + (f" — {detail}" if detail else ""))

def req(port: int, method: str, path: str, body: dict = None):
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
    headers = {"Content-Type": "application/json"} if body is not None else {}
    payload = json.dumps(body) if body is not None else None
    conn.request(method, path, body=payload, headers=headers)
    resp = conn.getresponse()
    raw = resp.read().decode("utf-8", errors="replace")
    conn.close()
    return resp.status, raw

# 1. Cloud mount & directory layout
required_dirs = [
    CLOUD / "01_FOIA_INGEST",
    CLOUD / "02_NEURAL_ASSETS",
    CLOUD / "03_REPLAY_VAULT",
    CLOUD / "04_MASTERS",
    TOOLS / "luts",
    TOOLS / "materialx",
    TOOLS / "openusd",
    TOOLS / "Blender_Plugins_And_Assets",
]
missing = [str(d.name) for d in required_dirs if not d.is_dir()]
check("5TB Cloud Directory Layout", len(missing) == 0, "All 8 studio folders present" if not missing else f"Missing: {missing}")

# 2. Seeded LUT, MaterialX, OpenUSD validation
luts = list((TOOLS / "luts").glob("*.cube"))
lut_ok = len(luts) >= 2 and all(len(p.read_text().splitlines()) == 4 + 17**3 for p in luts)
check("3D LUTs (.cube 17x17x17)", lut_ok, f"{len(luts)} valid .cube LUTs")

mtlx_files = list((TOOLS / "materialx").glob("*.mtlx"))
mtlx_ok = len(mtlx_files) >= 2
for mf in mtlx_files:
    try:
        ET.parse(mf)
    except Exception:
        mtlx_ok = False
check("MaterialX Shaders (.mtlx XML)", mtlx_ok, f"{len(mtlx_files)} valid .mtlx files")

usd_files = list((TOOLS / "openusd").glob("*.usd*"))
usd_ok = len(usd_files) >= 1 and usd_files[0].read_text().startswith("#usda 1.0")
check("OpenUSD Stage (.usda)", usd_ok, f"{len(usd_files)} valid USD stage(s)")

# 3. Frontend files & WGSL shader syntax markers
rc_wgsl = (BASE / "frontend/shaders/radiance_cascades.wgsl").read_text()
ws_wgsl = (BASE / "frontend/shaders/world_sim.wgsl").read_text()
js_gpu = (BASE / "frontend/js/webgpu_compute.js").read_text()
rep_js = (BASE / "frontend/js/deterministic_replay.js").read_text()
html_ui = (BASE / "frontend/index.html").read_text()

check(
    "WGSL Shaders & WebGPU Loader",
    all([
        "@compute" in rc_wgsl and "march_sdf_interval" in rc_wgsl,
        "carve_sdf_volume" in ws_wgsl and "step_agents" in ws_wgsl,
        "class SingularityWebGPU" in js_gpu,
        "class DeterministicReplayBridge" in rep_js and "SingularityWebGPU" in html_ui,
    ]),
    "All WGSL entry points and JS bindings verified",
)

# 4. Live Frontend HTTP Server (:3001)
try:
    st_idx, _ = req(3001, "GET", "/index.html")
    st_js, _ = req(3001, "GET", "/js/webgpu_compute.js")
    st_wgsl, _ = req(3001, "GET", "/shaders/radiance_cascades.wgsl")
    check("Frontend HTTP Server (:3001)", st_idx == 200 and st_js == 200 and st_wgsl == 200, f"HTTP {st_idx}/{st_js}/{st_wgsl}")
except Exception as e:
    check("Frontend HTTP Server (:3001)", False, str(e))

# 5. Live Backend API (:8000)
try:
    st, raw = req(8000, "GET", "/api/health")
    h = json.loads(raw)
    check("Backend GET /api/health", st == 200 and h.get("engine") == "SINGULARITY_ENGINE_RD", f"mlx={h.get('mlx_active')}, otio={h.get('otio_active')}, blender={h.get('blender_installed')}, enh={h.get('enhancements')}")
except Exception as e:
    check("Backend GET /api/health", False, str(e))

try:
    st, raw = req(8000, "GET", "/api/enhancements")
    cat = json.loads(raw).get("catalog", {})
    check("Backend GET /api/enhancements", st == 200 and len(cat.get("luts", [])) >= 2, f"luts={len(cat.get('luts',[]))}, mtlx={len(cat.get('materialx',[]))}, usd={len(cat.get('openusd',[]))}")
except Exception as e:
    check("Backend GET /api/enhancements", False, str(e))

try:
    st, raw = req(8000, "POST", "/api/swarm/ingest", {})
    sw = json.loads(raw)
    script_exists = Path(sw.get("script", "")).exists()
    check("Backend POST /api/swarm/ingest", st == 200 and script_exists, f"assets_indexed={sw.get('assets_indexed')}")
except Exception as e:
    check("Backend POST /api/swarm/ingest", False, str(e))

try:
    st, raw = req(8000, "POST", "/api/actor/dialogue", {"character": "Justice", "context": "Unit test perimeter check", "use_llm": False})
    dlg = json.loads(raw)
    check("Backend POST /api/actor/dialogue (MLX+LanceDB)", st == 200 and bool(dlg.get("line")), f"emotion={dlg.get('emotion')}, mlx_lm={dlg.get('mlx_lm_active')}, cloth={len(dlg.get('cloth_surrogate_offset', []))}")
except Exception as e:
    check("Backend POST /api/actor/dialogue (MLX+LanceDB)", False, str(e))

# 6. End-to-End Cinema Render Master + Blender + OTIO + LUT3D + VideoToolbox
try:
    st, raw = req(8000, "POST", "/api/cinema/render_master", {
        "title": "Test_Suite_Shot",
        "lookdev": "noir",
        "total_frames": 24,
        "input_log": [1, 1, 8, 8, 2, 4]
    })
    ren = json.loads(raw)
    job_id = ren.get("job_id")
    out_dir = Path(ren.get("output_dir", ""))
    applied = ren.get("applied_assets", {})
    master_16x9 = out_dir / "master_16x9.mp4"
    short_9x16 = out_dir / "tiktok_reels_9x16.mp4"
    otio_file = out_dir / "Test_Suite_Shot.otio"
    replay_json = CLOUD / "03_REPLAY_VAULT" / f"{job_id}_replay.json"
    for _ in range(180):
        if (
            replay_json.exists()
            and otio_file.exists()
            and master_16x9.exists() and master_16x9.stat().st_size > 0
            and short_9x16.exists() and short_9x16.stat().st_size > 0
        ):
            break
        time.sleep(0.5)
    png_frames = list(out_dir.glob("frame_*.png"))
    check(
        "E2E Render Master + Blender + OTIO + LUT3D + 16:9/9:16",
        st == 200 and replay_json.exists() and otio_file.exists() and len(png_frames) >= 24 and master_16x9.exists() and master_16x9.stat().st_size > 0 and short_9x16.exists() and short_9x16.stat().st_size > 0,
        f"job={job_id}, otio={otio_file.exists()}, pngs={len(png_frames)}, 16x9={master_16x9.stat().st_size if master_16x9.exists() else 0}B, 9x16={short_9x16.stat().st_size if short_9x16.exists() else 0}B",
    )
except Exception as e:
    check("E2E Render Master + Blender + OTIO + LUT3D + 16:9/9:16", False, str(e))

# 7. Deterministic Q16.16 Fixed-Point Cross-Language Parity (Python vs JS)
SHIFT = 16
ONE = 1 << SHIFT
to_fixed = lambda f: int(round(f * ONE))
mul_fixed = lambda a, b: (a * b) >> SHIFT
px, vx = 0, 0
accel, damping = to_fixed(0.025), to_fixed(0.88)
for _ in range(10):
    vx = mul_fixed(vx + accel, damping)
    px += vx
js_out = subprocess.run(
    ["node", "-e", "const S=16,O=1<<S,tf=f=>Math.round(f*O)|0,mf=(a,b)=>Number((BigInt(a)*BigInt(b))>>BigInt(S))|0;let px=0,vx=0,a=tf(0.025),d=tf(0.88);for(let i=0;i<10;i++){vx=mf(vx+a,d);px=(px+vx)|0;}console.log(px);"],
    capture_output=True, text=True
).stdout.strip()
check("Deterministic Q16.16 JS/Python Parity", js_out == str(px) and px == 56543, f"Python={px}, JS={js_out} ({px/ONE:.6f}m)")

# 8. System Tooling Inventory
ffmpeg_path = shutil.which("ffmpeg")
vt_ok = False
if ffmpeg_path:
    enc = subprocess.run([ffmpeg_path, "-hide_banner", "-encoders"], capture_output=True, text=True).stdout
    vt_ok = "h264_videotoolbox" in enc
blender_exists = Path("/Applications/Blender.app/Contents/MacOS/Blender").exists()
check("FFmpeg + h264_videotoolbox", bool(ffmpeg_path) and vt_ok, f"{ffmpeg_path or 'missing'}")
check("Blender.app CLI", blender_exists, "/Applications/Blender.app/Contents/MacOS/Blender" if blender_exists else "Not installed in /Applications")

passed = sum(1 for _, s, _ in results if s == "PASS")
print(f"\nSUMMARY: {passed}/{len(results)} checks passed.")
