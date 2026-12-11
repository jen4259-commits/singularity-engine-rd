// SINGULARITY ENGINE R&D — WebGPU Compute Pipeline Loader
export class SingularityWebGPU {
  constructor(agentCount = 100000, rcResolution = 512, cascadeCount = 4) {
    this.agentCount = agentCount;
    this.rcResolution = rcResolution;
    this.cascadeCount = cascadeCount;
    this.device = null;
    this.ready = false;
  }

  async init(worldSimWgslUrl, rcWgslUrl) {
    if (!navigator.gpu) {
      throw new Error("WebGPU not supported in this browser.");
    }
    const adapter = await navigator.gpu.requestAdapter({ powerPreference: "high-performance" });
    if (!adapter) throw new Error("No WebGPU adapter available.");

    this.device = await adapter.requestDevice({
      requiredLimits: {
        maxStorageBufferBindingSize: Math.min(adapter.limits.maxStorageBufferBindingSize, 256 * 1024 * 1024),
      },
    });

    const [worldCode, rcCode] = await Promise.all([
      fetch(worldSimWgslUrl).then((r) => r.text()),
      fetch(rcWgslUrl).then((r) => r.text()),
    ]);

    this._initWorldSimPipelines(worldCode);
    this._initRadianceCascadePipeline(rcCode);
    this.ready = true;
    return this;
  }

  _initWorldSimPipelines(wgslCode) {
    const module = this.device.createShaderModule({ code: wgslCode });

    this.carvePipeline = this.device.createComputePipeline({
      layout: "auto",
      compute: { module, entryPoint: "carve_sdf_volume" },
    });

    this.agentPipeline = this.device.createComputePipeline({
      layout: "auto",
      compute: { module, entryPoint: "step_agents" },
    });

    const agentByteSize = this.agentCount * 48;
    const initAgents = new Float32Array(this.agentCount * 12);
    for (let i = 0; i < this.agentCount; i++) {
      const angle = Math.random() * Math.PI * 2;
      const radius = 8 + Math.random() * 52;
      const base = i * 12;
      initAgents[base + 0] = Math.cos(angle) * radius;
      initAgents[base + 1] = 0.0;
      initAgents[base + 2] = Math.sin(angle) * radius;
      initAgents[base + 3] = angle;
      initAgents[base + 7] = 1.0;
    }

    this.agentsBuffer = this.device.createBuffer({
      size: agentByteSize,
      usage: GPUBufferUsage.STORAGE | GPUBufferUsage.COPY_SRC | GPUBufferUsage.COPY_DST,
      mappedAtCreation: true,
    });
    new Float32Array(this.agentsBuffer.getMappedRange()).set(initAgents);
    this.agentsBuffer.unmap();

    this.readbackBuffer = this.device.createBuffer({
      size: 64 * 48,
      usage: GPUBufferUsage.MAP_READ | GPUBufferUsage.COPY_DST,
    });

    const sdfCount = 128 * 64 * 128;
    const initSdf = new Float32Array(sdfCount);
    for (let y = 0; y < 64; y++) {
      for (let z = 0; z < 128; z++) {
        for (let x = 0; x < 128; x++) {
          initSdf[y * 128 * 128 + z * 128 + x] = y - 1.0;
        }
      }
    }

    this.sdfBuffer = this.device.createBuffer({
      size: sdfCount * 4,
      usage: GPUBufferUsage.STORAGE | GPUBufferUsage.COPY_DST,
      mappedAtCreation: true,
    });
    new Float32Array(this.sdfBuffer.getMappedRange()).set(initSdf);
    this.sdfBuffer.unmap();

    this.simConfigBuffer = this.device.createBuffer({
      size: 48,
      usage: GPUBufferUsage.UNIFORM | GPUBufferUsage.COPY_DST,
    });

    this.worldBindGroup = this.device.createBindGroup({
      layout: this.agentPipeline.getBindGroupLayout(0),
      entries: [
        { binding: 0, resource: { buffer: this.simConfigBuffer } },
        { binding: 1, resource: { buffer: this.agentsBuffer } },
        { binding: 2, resource: { buffer: this.sdfBuffer } },
      ],
    });
  }

  _initRadianceCascadePipeline(wgslCode) {
    const module = this.device.createShaderModule({ code: wgslCode });
    this.rcPipeline = this.device.createComputePipeline({
      layout: "auto",
      compute: { module, entryPoint: "main" },
    });

    this.rcSampler = this.device.createSampler({ magFilter: "linear", minFilter: "linear" });

    this.sceneSdfTex = this.device.createTexture({
      size: [this.rcResolution, this.rcResolution],
      format: "rgba16float",
      usage: GPUTextureUsage.TEXTURE_BINDING | GPUTextureUsage.COPY_DST,
    });

    this.cascadeTextures = Array.from({ length: this.cascadeCount }, () =>
      this.device.createTexture({
        size: [this.rcResolution, this.rcResolution],
        format: "rgba16float",
        usage: GPUTextureUsage.STORAGE_BINDING | GPUTextureUsage.TEXTURE_BINDING,
      })
    );

    this.rcUniformBuffer = this.device.createBuffer({
      size: 32,
      usage: GPUBufferUsage.UNIFORM | GPUBufferUsage.COPY_DST,
    });
  }

  stepFrame({ dt, camPos, blastPos = [0, 0, 0], blastRadius = 4.5, blastActive = 0 }) {
    if (!this.ready) return;

    const cfgBuf = new ArrayBuffer(48);
    const f32 = new Float32Array(cfgBuf);
    const u32 = new Uint32Array(cfgBuf);
    f32[0] = dt;
    u32[1] = this.agentCount;
    f32[2] = blastRadius;
    u32[3] = blastActive;
    f32.set([blastPos[0], blastPos[1], blastPos[2], 0], 4);
    f32.set([camPos[0], camPos[1], camPos[2], 0], 8);
    this.device.queue.writeBuffer(this.simConfigBuffer, 0, cfgBuf);

    const encoder = this.device.createCommandEncoder();

    if (blastActive === 1) {
      const carvePass = encoder.beginComputePass();
      carvePass.setPipeline(this.carvePipeline);
      carvePass.setBindGroup(0, this.worldBindGroup);
      carvePass.dispatchWorkgroups(128 / 4, 64 / 4, 128 / 4);
      carvePass.end();
    }

    const agentPass = encoder.beginComputePass();
    agentPass.setPipeline(this.agentPipeline);
    agentPass.setBindGroup(0, this.worldBindGroup);
    agentPass.dispatchWorkgroups(Math.ceil(this.agentCount / 256));
    agentPass.end();

    for (let c = this.cascadeCount - 1; c >= 0; c--) {
      const probeSpacing = Math.pow(2, c + 1);
      const rayCount = 4 * Math.pow(4, c);
      const intervalStart = c === 0 ? 0.0 : Math.pow(4, c - 1) * 4.0;
      const intervalEnd = Math.pow(4, c) * 4.0;

      const uBuf = new ArrayBuffer(32);
      const uf = new Float32Array(uBuf);
      const uu = new Uint32Array(uBuf);
      uf[0] = this.rcResolution;
      uf[1] = this.rcResolution;
      uu[2] = c;
      uu[3] = this.cascadeCount;
      uf[4] = probeSpacing;
      uu[5] = rayCount;
      uf[6] = intervalStart;
      uf[7] = intervalEnd;
      this.device.queue.writeBuffer(this.rcUniformBuffer, 0, uBuf);

      const upperTex = this.cascadeTextures[Math.min(c + 1, this.cascadeCount - 1)];
      const rcBindGroup = this.device.createBindGroup({
        layout: this.rcPipeline.getBindGroupLayout(0),
        entries: [
          { binding: 0, resource: { buffer: this.rcUniformBuffer } },
          { binding: 1, resource: this.sceneSdfTex.createView() },
          { binding: 2, resource: upperTex.createView() },
          { binding: 3, resource: this.cascadeTextures[c].createView() },
          { binding: 4, resource: this.rcSampler },
        ],
      });

      const rcPass = encoder.beginComputePass();
      rcPass.setPipeline(this.rcPipeline);
      rcPass.setBindGroup(0, rcBindGroup);
      rcPass.dispatchWorkgroups(this.rcResolution / 8, this.rcResolution / 8);
      rcPass.end();
    }

    this.device.queue.submit([encoder.finish()]);
  }

  async pollPromotedAgents() {
    if (!this.ready || this.readbackBuffer.mapState !== "unmapped") return [];
    const encoder = this.device.createCommandEncoder();
    encoder.copyBufferToBuffer(this.agentsBuffer, 0, this.readbackBuffer, 0, 64 * 48);
    this.device.queue.submit([encoder.finish()]);

    await this.readbackBuffer.mapAsync(GPUMapMode.READ);
    const data = new Float32Array(this.readbackBuffer.getMappedRange());
    const promoted = [];
    for (let i = 0; i < 64; i++) {
      if (data[i * 12 + 7] === 3.0) {
        promoted.push({
          agent_id: `NPC_${i}`,
          pos: [data[i * 12], data[i * 12 + 1], data[i * 12 + 2]],
          camera_dist: data[i * 12 + 11],
        });
      }
    }
    this.readbackBuffer.unmap();
    return promoted;
  }
}
