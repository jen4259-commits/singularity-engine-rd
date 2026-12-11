# SINGULARITY ENGINE R&D

WebGPU-native Open-World Game Engine & Autonomous Studio Production OS built for Apple Silicon (macOS Metal), iPadOS Safari, and 5 TB Cloud Drive streaming.

## Architecture

- **Frontend (`frontend/`)**
  - `index.html`: Deterministic Q16.16 fixed-point ECS with rollback ring buffer, timeline scrubber, SDF crater carving, 6-DoF iPad Virtual Camera, and live Lookdev switcher (Pixar SSS, Spider-Verse 2.5D, Anime Grease Pencil, HBO/Netflix 35mm Noir, CNN/Dick Wolf Live).
  - `js/webgpu_compute.js`: WebGPU compute device loader, 100k-agent storage buffers, continuous SDF voxel volume, and multi-cascade Radiance Cascades dispatch.
  - `shaders/radiance_cascades.wgsl`: Real-time 2D/2.5D Radiance Cascades Global Illumination compute shader.
  - `shaders/world_sim.wgsl`: GPU crowd flocking, Utility-GOAP state evaluation, and SDF boolean carving shader.
- **Backend (`backend/`)**
  - `singularity_server.py`: FastAPI orchestrator bridging MLX physics surrogates, FOIA watch-folder indexing, 5 TB `Tools_And_Enhancements` (3D LUTs, MaterialX, OpenUSD), headless Blender EEVEE rendering, Sony OpenTimelineIO (OTIO), and Apple VideoToolbox (`h264_videotoolbox`) 16:9 + 9:16 encoding.
  - `mlx_cognitive_actors.py`: 4-bit Apple Silicon MLX + LanceDB persistent episodic memory engine with strict 8 GB unified memory cache clearing.
  - `blender_cinema_master.py`: Headless Blender 4.x/5.x EEVEE + Metal OIDN + OpenUSD + MaterialX + Rhubarb Lip-Sync render script.
- **Utilities**
  - `mount_5tb_cloud.command`: macOS launcher to mount `gdrive5tb:JiNXd_Studio_5TB` via `rclone nfsmount` with a 2 GB VFS cache cap.
  - `run_all_tests.py`: End-to-end verification suite covering cloud mount layout, LUT/MaterialX/OpenUSD validation, WGSL shaders, HTTP/API endpoints, Q16.16 JS/Python parity, Blender CLI, and FFmpeg VideoToolbox.

## Quick Start (macOS)

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install fastapi uvicorn pydantic

# Optional Apple Silicon MLX + LanceDB + OTIO upgrades:
# pip install mlx mlx-lm lancedb pyarrow opentimelineio

# Start Backend (:8000)
python3 backend/singularity_server.py

# Start Frontend (:3001)
python3 -m http.server 3001 --directory frontend
```
