// SINGULARITY ENGINE R&D — Real-Time 2D/2.5D Radiance Cascades GI (Zero-Bake)
struct CascadeUniforms {
    resolution: vec2<f32>,
    cascade_index: u32,
    total_cascades: u32,
    probe_spacing: f32,
    ray_count: u32,
    interval_start: f32,
    interval_end: f32,
};

@group(0) @binding(0) var<uniform> params: CascadeUniforms;
@group(0) @binding(1) var scene_sdf: texture_2d<f32>;
@group(0) @binding(2) var upper_cascade: texture_2d<f32>;
@group(0) @binding(3) var out_cascade: texture_storage_2d<rgba16float, write>;
@group(0) @binding(4) var linear_sampler: sampler;

const TAU: f32 = 6.28318530718;

fn march_sdf_interval(origin: vec2<f32>, dir: vec2<f32>, t_min: f32, t_max: f32) -> vec4<f32> {
    var t = t_min;
    for (var step = 0u; step < 32u; step++) {
        if (t >= t_max) { break; }
        let pos = origin + dir * t;
        let uv = pos / params.resolution;
        if (uv.x < 0.0 || uv.x > 1.0 || uv.y < 0.0 || uv.y > 1.0) {
            return vec4<f32>(0.02, 0.03, 0.06, 1.0);
        }
        let sample_data = textureSampleLevel(scene_sdf, linear_sampler, uv, 0.0);
        let dist = sample_data.r;
        if (dist <= 0.5) {
            return vec4<f32>(sample_data.gba, 0.0);
        }
        t += max(dist, 1.0);
    }
    return vec4<f32>(0.0, 0.0, 0.0, 1.0);
}

@compute @workgroup_size(8, 8, 1)
fn main(@builtin(global_invocation_id) gid: vec3<u32>) {
    let dims = textureDimensions(out_cascade);
    if (gid.x >= dims.x || gid.y >= dims.y) { return; }

    let probes_per_axis = vec2<u32>(params.resolution / params.probe_spacing);
    let probe_coord = gid.xy % probes_per_axis;
    let ray_sector = gid.xy / probes_per_axis;
    let ray_idx = ray_sector.y * u32(sqrt(f32(params.ray_count))) + ray_sector.x;

    let probe_center = (vec2<f32>(probe_coord) + 0.5) * params.probe_spacing;
    let angle = (f32(ray_idx) + 0.5) / f32(params.ray_count) * TAU;
    let dir = vec2<f32>(cos(angle), sin(angle));

    var radiance = march_sdf_interval(probe_center, dir, params.interval_start, params.interval_end);

    if (radiance.a > 0.01 && params.cascade_index + 1u < params.total_cascades) {
        let upper_uv = probe_center / params.resolution;
        let upper_rad = textureSampleLevel(upper_cascade, linear_sampler, upper_uv, 0.0);
        radiance = vec4<f32>(radiance.rgb + upper_rad.rgb * radiance.a, radiance.a * upper_rad.a);
    }

    textureStore(out_cascade, gid.xy, radiance);
}
