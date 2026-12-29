export const countdown = 3;
export const duration = 30;
export const roundEnd = countdown + duration;
export type Splits = [number, number, number];
export type TapEvent = { time: number; status: string };
export type Result = { completedAt: string; splits: Splits; gaps: boolean };
type History = { best: number | null; recent: Result[] };
const key = "touchline:toe-taps:30:v1";

// Use the approach timestamp, even if the confirmation arrives in a later split.
export function inRound(event: TapEvent) {
  return event.status === "counted" && event.time >= countdown && event.time < roundEnd;
}

export function splitsFor(events: TapEvent[]): Splits {
  const splits: Splits = [0, 0, 0];
  for (const event of events) {
    if (inRound(event)) splits[Math.floor((event.time - countdown) / 10)]++;
  }
  return splits;
}

export function total(splits: Splits) {
  return splits[0] + splits[1] + splits[2];
}

export function pace(count: number, elapsed: number) {
  return elapsed < 1 ? null : Math.round(count * 60 / Math.min(elapsed, duration));
}

export class TapRound {
  private lastVisible: number | null = null;
  private lastSample = 0;
  private gaps = false;

  observe(time: number, visible: boolean) {
    this.lastSample = time;
    if (time < countdown || time >= roundEnd || !visible) return;
    if (Math.round((time - (this.lastVisible ?? countdown)) * 1000) > 1000) this.gaps = true;
    this.lastVisible = time;
  }

  finish(events: TapEvent[]): Result | null {
    // A suspended tab or stalled camera may never have supplied the final second.
    if (this.lastSample < roundEnd - 1 || this.lastVisible === null) return null;
    return {
      completedAt: new Date().toISOString(),
      splits: splitsFor(events),
      gaps: this.gaps || this.lastVisible < roundEnd - 1,
    };
  }
}

function validScore(n: unknown): n is number {
  return typeof n === "number" && Number.isSafeInteger(n) && n >= 0;
}

function validResult(row: unknown): row is Result {
  if (!row || typeof row !== "object") return false;
  const r = row as Partial<Result>;
  return typeof r.completedAt === "string" && Number.isFinite(Date.parse(r.completedAt))
    && Array.isArray(r.splits) && r.splits.length === 3 && r.splits.every(validScore)
    && typeof r.gaps === "boolean";
}

export function readScores(storage?: Pick<Storage, "getItem">): History {
  try {
    const saved = JSON.parse((storage ?? localStorage).getItem(key) ?? "null");
    if (Array.isArray(saved?.recent)) {
      return {
        best: validScore(saved.best) ? saved.best : null,
        recent: saved.recent.filter(validResult).slice(0, 5),
      };
    }
  } catch { /* Private browsing and invalid data can make scores unavailable. */ }
  return { best: null, recent: [] };
}

export function saveScore(result: Result, storage?: Pick<Storage, "getItem" | "setItem">) {
  const history = readScores(storage);
  const record = !result.gaps && (history.best === null || total(result.splits) > history.best);
  if (record) history.best = total(result.splits);
  history.recent = [result, ...history.recent.slice(0, 4)];
  try {
    (storage ?? localStorage).setItem(key, JSON.stringify(history));
    return { history, record, saved: true };
  } catch {
    return { history, record: false, saved: false };
  }
}
