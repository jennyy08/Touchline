// The microphone stays in the browser. The worklet reports a single high-frequency
// energy value per 10 ms; this detector only uses past values to estimate noise.
export class ImpactDetector {
  private history: number[] = [];
  private threshold = Infinity;
  private last = -Infinity;
  private previous = 0;
  private rising = false;
  private previousTime = 0;

  update(time: number, energy: number): number | null {
    if (!Number.isFinite(time) || !Number.isFinite(energy) || energy < 0 || time < 0) return null;
    if (this.history.length >= 100 && this.history.length % 10 === 0) {
      const sorted = this.history.slice(-400).sort((a, b) => a - b);
      this.threshold = Math.max(0.001, 3 * sorted[Math.ceil(sorted.length * 0.95) - 1]);
    }
    const peak = this.rising && energy < this.previous && this.previous >= this.threshold
      && this.previousTime - this.last > 0.2;
    if (peak) this.last = this.previousTime;
    this.rising = energy >= this.previous;
    this.previous = energy;
    this.previousTime = time;
    this.history.push(energy);
    if (this.history.length >= 410) this.history.splice(0, 10);
    return peak ? this.last : null;
  }
}

type Sample = {
  time: number;
  status: string;
  box: number[] | null;
  diameter: number | null;
};
type VisualEvent = { time: number; status: string; reason: string };
export type Heard = { time: number; status: "counted"; reason: "sound_supported_gap"; confirmedAt: number };

// Keep sound estimates separate from confirmed visual events. Wait for the
// motion window and the visual debounce period before crediting an impact.
export class SoundAssist {
  private frames: Sample[] = [];
  private visual: number[] = [];
  private recent: number[] = [];
  private blocked: number[] = [];
  private pending: number[] = [];
  private lastImpact = -Infinity;
  private consecutive = 0;
  heard = 0;

  impact(time: number) {
    if (!Number.isFinite(time) || time < 0 || time - this.lastImpact < 0.2) return;
    this.lastImpact = time;
    if (this.blocked.some(v => Math.abs(v - time) <= 0.22)) return;
    this.pending.push(time);
    if (this.pending.length > 10) this.pending.shift();
  }

  update(sample: Sample, events: VisualEvent[], floor: number | null): Heard[] {
    const now = sample.time;
    this.frames.push(sample);
    this.frames = this.frames.filter(s => now - s.time <= 2);
    for (const event of events) {
      // Even a review flag can be a bounce. Never override a visual judgement.
      this.blocked.push(event.time);
      this.pending = this.pending.filter(t => Math.abs(event.time - t) > 0.22);
      if (event.status === "counted") {
        this.consecutive = 0;
        this.visual.push(event.time);
        this.recent.push(event.time);
      }
    }
    this.blocked = this.blocked.filter(t => now - t <= 2);
    this.visual = this.visual.filter(t => now - t <= 5).slice(-8);
    this.recent = this.recent.filter(t => now - t <= 5);
    const added: Heard[] = [];
    while (this.pending.length && now - this.pending[0] >= 0.4) {
      const t = this.pending.shift()!;
      if (this.consecutive >= 2 || now - t > 0.8 || floor === null || !Number.isFinite(floor) || this.visual.length < 4) continue;
      if (this.recent.some(v => Math.abs(t - v) <= 0.22)) continue;
      const preceding = this.recent.filter(v => v < t).at(-1);
      if (preceding === undefined || t - preceding > 1.2) continue;
      const gaps = this.visual.slice(1).map((v, i) => v - this.visual[i]).sort((a,b) => a-b);
      const beat = gaps[Math.floor(gaps.length / 2)];
      if (t - preceding < beat * 0.6 || t - preceding > beat * 1.6) continue;
      const observed = this.frames.filter(s => s.status === "observed" && s.box && s.diameter);
      const window = this.frames.filter(s => Math.abs(s.time - t) <= 0.12);
      if (window.length < 2) continue;
      const near = window.filter(s => s.status === "observed" && s.box && s.diameter);
      if (near.some(s => s.box![3] >= floor - 0.12 * s.diameter!)) continue;
      // A loud noise during continuous tracking is insufficient. Require
      // missing observations or a ball clipped by the top of the frame.
      const clipped = (s: Sample) => s.box![1] <= Math.max(2, 0.05 * s.diameter!);
      // A slow camera can have only two frames here, both perfectly tracked.
      // A low frame count alone does not establish a tracking gap.
      const gap = near.length < 3 && near.length < window.length;
      if (!gap && !near.some(clipped)) continue;
      const returned = observed.some(s => s.time > t && s.time <= t + 0.4);
      const anchored = observed.filter(s => s.time <= t && t - s.time <= 1.25);
      const exit = anchored.at(-1);
      if (!exit) continue;
      if (!returned && (!clipped(exit) || !anchored.some(s =>
        s.time < exit.time && exit.time - s.time <= 0.12 && clipped(s)))) continue;
      this.consecutive++;
      this.heard++;
      this.recent.push(t);
      added.push({ time: t, status: "counted", reason: "sound_supported_gap", confirmedAt: now });
    }
    return added;
  }
}
