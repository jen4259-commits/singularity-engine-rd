// SINGULARITY ENGINE R&D — Bit-Exact Q16.16 Fixed-Point Rollback & Replay Bridge
export const SHIFT = 16;
export const ONE = 1 << SHIFT;

export const toFixed = (f) => Math.round(f * ONE) | 0;
export const toFloat = (q) => q / ONE;
export const mulFixed = (a, b) => Number((BigInt(a) * BigInt(b)) >> BigInt(SHIFT)) | 0;

export class DeterministicReplayBridge {
  constructor(snapshotInterval = 10, maxHistoryTicks = 7200) {
    this.snapshotInterval = snapshotInterval;
    this.maxHistoryTicks = maxHistoryTicks;
    this.tick = 0;
    this.paused = false;
    this.inputLog = [];
    this.snapshots = {};
    this.accel = toFixed(0.025);
    this.damping = toFixed(0.88);
    this.state = {
      px: toFixed(0),
      py: toFixed(1),
      pz: toFixed(0),
      vx: 0,
      vz: 0,
    };
  }

  _integrateState(st, inputMask) {
    let { px, py, pz, vx, vz } = st;
    if (inputMask & 1) vz = (vz - this.accel) | 0; // W / Up
    if (inputMask & 2) vz = (vz + this.accel) | 0; // S / Down
    if (inputMask & 4) vx = (vx - this.accel) | 0; // A / Left
    if (inputMask & 8) vx = (vx + this.accel) | 0; // D / Right
    vx = mulFixed(vx, this.damping);
    vz = mulFixed(vz, this.damping);
    px = (px + vx) | 0;
    pz = (pz + vz) | 0;
    return { px, py, pz, vx, vz };
  }

  step(inputMask) {
    this.inputLog[this.tick] = inputMask & 0xff;
    if (this.tick % this.snapshotInterval === 0) {
      this.snapshots[this.tick] = { ...this.state };
    }
    this.state = this._integrateState(this.state, inputMask);
    this.tick++;
  }

  scrubTo(targetTick) {
    const clamped = Math.max(0, Math.min(targetTick, this.tick));
    const snapTick = Math.floor(clamped / this.snapshotInterval) * this.snapshotInterval;
    const baseSnap = this.snapshots[snapTick] || {
      px: toFixed(0), py: toFixed(1), pz: toFixed(0), vx: 0, vz: 0,
    };
    let cur = { ...baseSnap };
    for (let t = snapTick; t < clamped; t++) {
      cur = this._integrateState(cur, this.inputLog[t] || 0);
    }
    this.state = cur;
    return this.state;
  }

  rollbackAndResimulate(rollbackTick, correctedMask) {
    if (rollbackTick < 0 || rollbackTick >= this.tick) return;
    this.inputLog[rollbackTick] = correctedMask & 0xff;
    this.scrubTo(this.tick);
  }

  exportReplay(title = "Singularity_Replay") {
    return {
      schema: "SINGULARITY_Q16_REPLAY_V1",
      title,
      q_shift: SHIFT,
      ticks: this.tick,
      byte_size_est: this.inputLog.length,
      inputs: this.inputLog,
    };
  }

  importReplay(replayObj) {
    if (!replayObj || !Array.isArray(replayObj.inputs)) return false;
    this.tick = 0;
    this.inputLog = [];
    this.snapshots = {};
    this.state = { px: toFixed(0), py: toFixed(1), pz: toFixed(0), vx: 0, vz: 0 };
    for (let i = 0; i < replayObj.inputs.length; i++) {
      this.step(replayObj.inputs[i] || 0);
    }
    return true;
  }
}
