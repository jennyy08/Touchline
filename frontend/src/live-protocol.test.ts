import { describe, expect, it } from "vitest";
import { framePacket, FrameFlight, frameTime } from "./live-protocol";

describe("live frame transport", () => {
  it("encodes seconds in little endian before exact JPEG bytes", () => {
    const bytes = new Uint8Array([255,216,255,217]);
    const packet = framePacket(1.25, bytes.buffer);
    expect(new DataView(packet).getFloat64(0,true)).toBe(1.25);
    expect([...new Uint8Array(packet,8)]).toEqual([...bytes]);
  });
  it("rejects invalid timestamps", () => {
    for (const n of [NaN,Infinity,-1]) expect(() => framePacket(n,new ArrayBuffer(0))).toThrow();
  });
  it("overlaps encoding with inference and keeps only the newest waiting frame", () => {
    const flight = new FrameFlight();
    const first = new ArrayBuffer(1), latest = new ArrayBuffer(3);
    flight.offer(0, first);
    expect(flight.take(2)?.packet).toBe(first);
    flight.offer(33, new ArrayBuffer(2));
    flight.offer(66, latest);
    expect(flight.take(67)).toBeUndefined();
    flight.complete();
    expect(flight.take(70)).toEqual({ capturedAt: 66, packet: latest });
    flight.complete();
    expect(flight.take(71)).toBeUndefined();
  });

  it("discards stale frames and pending work from stopped sessions", () => {
    const flight = new FrameFlight();
    flight.offer(10, new ArrayBuffer(1));
    expect(flight.take(120)).toBeUndefined();
    flight.offer(130, new ArrayBuffer(1));
    flight.take(131);
    flight.offer(160, new ArrayBuffer(1));
    flight.reset();
    expect(flight.busy).toBe(false);
    expect(flight.take(161)).toBeUndefined();
  });
});

describe("camera timing", () => {
  it("preserves the camera interval when callbacks arrive one display refresh apart", () => {
    const first = frameTime(120, 100, 110);
    const second = frameTime(137, 133, 135);
    expect(second - first).toBe(33);
  });

  it("uses presentation or local time when the capture clock is unavailable", () => {
    expect(frameTime(170, undefined, 160)).toBe(160);
    expect(frameTime(170, NaN, 160)).toBe(160);
    expect(frameTime(170, 999, -1)).toBe(170);
    expect(frameTime(170)).toBe(170);
  });
});
