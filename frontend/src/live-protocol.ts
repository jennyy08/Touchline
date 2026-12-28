export function framePacket(seconds: number, jpeg: ArrayBuffer): ArrayBuffer {
  if (!Number.isFinite(seconds) || seconds < 0) throw new Error("Invalid capture time");
  const packet = new ArrayBuffer(8 + jpeg.byteLength);
  new DataView(packet).setFloat64(0, seconds, true);
  new Uint8Array(packet, 8).set(new Uint8Array(jpeg));
  return packet;
}

// One request on the wire and one replaceable, already encoded camera frame.
export class FrameFlight {
  busy = false;
  private latest?: { capturedAt: number; packet: ArrayBuffer };

  offer(capturedAt: number, packet: ArrayBuffer) {
    this.latest = { capturedAt, packet };
  }

  take(now: number) {
    if (this.busy) return;
    const next = this.latest;
    this.latest = undefined;
    // After a tab suspension, wait for a fresh camera observation.
    if (!next || now - next.capturedAt > 100) return;
    this.busy = true;
    return next;
  }

  complete() { this.busy = false; }

  reset() {
    this.complete();
    this.latest = undefined;
  }
}

// Camera and presentation timestamps share performance.now()'s millisecond
// clock. Callback dispatch may be a display refresh late even on a steady camera.
export function frameTime(now: number, captureTime?: number, presentationTime?: number) {
  for (const time of [captureTime, presentationTime]) {
    if (time !== undefined && Number.isFinite(time) && time >= 0 && time <= now) return time;
  }
  return now;
}
