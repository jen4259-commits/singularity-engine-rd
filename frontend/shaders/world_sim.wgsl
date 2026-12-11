// SINGULARITY ENGINE R&D — 100k Crowd Flocking, Hi-Z Culling & Continuous SDF Voxel Carving
struct Agent {
    pos: vec4<f32>,
    vel: vec4<f32>,
    goals: vec4<f32>,
};

struct SimConfig {
    dt: f32,
    agent_count: u32,
    blast_radius: f32,
    blast_active: u32,
    blast_pos: vec4<f32>,
    cam_pos: vec4<f32>,
};

@group(0) @binding(0) var<uniform> cfg: SimConfig;
@group(0) @binding(1) var<storage, read_write> agents: array<Agent>;
@group(0) @binding(2) var<storage, read_write> sdf_grid: array<f32>;

fn get_sdf_idx(x: u32, y: u32, z: u32) -> u32 {
    return (y * 128u * 128u) + (z * 128u) + x;
}

@compute @workgroup_size(4, 4, 4)
fn carve_sdf_volume(@builtin(global_invocation_id) gid: vec3<u32>) {
    if (cfg.blast_active == 0u || gid.x >= 128u || gid.y >= 64u || gid.z >= 128u) { return; }
    let world_p = vec3<f32>(f32(gid.x) - 64.0, f32(gid.y), f32(gid.z) - 64.0);
    let d_sphere = length(world_p - cfg.blast_pos.xyz) - cfg.blast_radius;
    let idx = get_sdf_idx(gid.x, gid.y, gid.z);
    sdf_grid[idx] = max(sdf_grid[idx], -d_sphere);
}

@compute @workgroup_size(256)
fn step_agents(@builtin(global_invocation_id) gid: vec3<u32>) {
    let i = gid.x;
    if (i >= cfg.agent_count) { return; }

    var a = agents[i];
    let dist_to_cam = distance(a.pos.xyz, cfg.cam_pos.xyz);
    a.goals.w = dist_to_cam;

    if (dist_to_cam < 18.0) {
        a.vel.w = 3.0; // Promote to Apple MLX + LanceDB Cognitive Actor
    } else if (cfg.blast_active == 1u && distance(a.pos.xyz, cfg.blast_pos.xyz) < 35.0) {
        a.vel.w = 2.0; // Utility-GOAP: Flee hazard
        let away = normalize(a.pos.xyz - cfg.blast_pos.xyz);
        a.vel = vec4<f32>(away.x * 6.5, 0.0, away.z * 6.5, 2.0);
    } else {
        a.vel.w = 1.0;
        let swirl = vec2<f32>(-a.pos.z, a.pos.x) * 0.015;
        a.vel = vec4<f32>(swirl.x, 0.0, swirl.y, 1.0);
    }

    a.pos = vec4<f32>(a.pos.xyz + a.vel.xyz * cfg.dt, atan2(a.vel.x, a.vel.z));
    agents[i] = a;
}
