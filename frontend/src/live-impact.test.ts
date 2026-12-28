import { expect, it } from "vitest";
import { ImpactDetector, SoundAssist } from "./live-impact";

const seen = (time: number, y = 80) => ({
  time, status: "observed", box: [20, y, 40, y + 20], diameter: 20,
});
const lost = (time: number) => ({ time, status: "lost", box: null, diameter: null });
const touch = (time: number) => ({ time, status: "counted", reason: "observed_reversal_near_leg" });

function runIn(touches = 4) {
  const state = new SoundAssist();
  for (let i = 0; i < touches; i++) {
    const t = i * 0.5;
    state.update(seen(t + 0.15), [touch(t)], 160);
  }
  state.update(seen(1.8), [], 160);
  return state;
}

it("requires a noise history, rejects steady sound and debounces a double peak", () => {
  const detector = new ImpactDetector();
  for (let n = 0; n < 150; n++) expect(detector.update(n / 100, 0.003)).toBeNull();
  expect(detector.update(1.5, 0.02)).toBeNull();
  expect(detector.update(1.51, 0.003)).toBe(1.5);
  expect(detector.update(1.55, 0.04)).toBeNull();
  expect(detector.update(1.56, 0.002)).toBeNull();
  expect(detector.update(NaN, 999)).toBeNull();
});

it("waits for a return, reports the original impact time and only counts it once", () => {
  const state = runIn();
  state.impact(2);
  state.impact(2.01);
  expect(state.update(lost(1.95), [], 160)).toEqual([]);
  expect(state.update(lost(2.06), [], 160)).toEqual([]);
  expect(state.update(seen(2.3), [], 160)).toEqual([]);
  expect(state.update(seen(2.42), [], 160)).toEqual([
    { time: 2, confirmedAt: 2.42, status: "counted", reason: "sound_supported_gap" },
  ]);
  expect(state.update(seen(2.5), [], 160)).toEqual([]);
  expect(state.heard).toBe(1);
});

it("vetoes a visual touch, a review flag, a floor bounce and continuous tracking", () => {
  for (const variant of ["touch", "review", "floor", "continuous", "no floor", "lost", "predicted"]) {
    const state = runIn();
    state.update(lost(1.95), [], 160);
    state.impact(2);
    state.update(variant === "floor" ? seen(2, 140) : lost(2), [], 160);
    if (variant === "continuous") {
      for (const t of [2.01, 2.04, 2.09]) state.update(seen(t), [], 160);
    }
    const events = variant === "touch" ? [touch(2)] : variant === "review"
      ? [{ ...touch(2), status: "review", reason: "possible_floor_contact" }] : [];
    const frame = variant === "lost" ? lost(2.2) : variant === "predicted"
      ? { ...seen(2.2), status: "predicted" } : seen(2.2);
    state.update(frame, events, 160);
    expect(state.update(lost(2.43), [], variant === "no floor" ? null : 160), variant).toEqual([]);
    expect(state.heard).toBe(0);
  }
});

it("rejects noise without a visual rhythm, off-beat sounds and stale gaps", () => {
  for (const [count, at, delay] of [[3, 2, 0.42], [4, 2.6, 0.43], [4, 2, 1]]) {
    const session = runIn(count);
    session.impact(at);
    session.update(lost(at - 0.05), [], 160);
    session.update(lost(at), [], 160);
    session.update(seen(at + 0.15), [], 160);
    expect(session.update(lost(at + delay), [], 160)).toEqual([]);
  }
});

it("requires two observed top-edge frames when the ball has not returned", () => {
  for (const anchored of [true, false]) {
    const state = runIn();
    state.update(anchored ? seen(1.82, 0) : lost(1.82), [], 160);
    state.update(seen(1.88, 0), [], 160);
    state.impact(2);
    state.update(lost(1.95), [], 160);
    state.update(lost(2.04), [], 160);
    expect(state.update(lost(2.42), [], 160)).toHaveLength(anchored ? 1 : 0);
  }
});

it("caps an off-camera streak even when the noise stays on beat", () => {
  const state = runIn();
  state.update(seen(1.86, 0), [], 160);
  state.update(seen(1.92, 0), [], 160);
  for (const t of [2, 2.5, 3]) {
    state.impact(t);
    state.update(lost(t - 0.04), [], 160);
    state.update(lost(t + 0.03), [], 160);
    state.update(lost(t + 0.42), [], 160);
  }
  expect(state.heard).toBe(2);
});

it("rejects a microphone peak delivered after a conflicting review", () => {
  const state = runIn();
  state.update(lost(1.95), [], 160);
  state.update(lost(2.09), [{ ...touch(2), status: "review" }], 160);
  state.impact(2);
  state.update(seen(2.2), [], 160);
  expect(state.update(seen(2.45), [], 160)).toEqual([]);
});

it("rejects a cadence-matched sound when both low-rate frames have a visible ball", () => {
  const state = runIn();
  state.impact(2);
  state.update(seen(1.93), [], 160);
  state.update(seen(2.07), [], 160);
  expect(state.update(seen(2.42), [], 160)).toEqual([]);
});

it("clears the old rhythm between sequences", () => {
  const state = runIn();
  state.update(seen(10), [], 160);
  state.impact(10.5);
  state.update(lost(10.44), [], 160);
  state.update(lost(10.58), [], 160);
  state.update(seen(10.75), [], 160);
  expect(state.update(seen(11), [], 160)).toEqual([]);
});
