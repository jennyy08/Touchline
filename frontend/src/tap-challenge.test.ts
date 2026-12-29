import { describe, expect, it } from "vitest";
import { pace, readScores, saveScore, splitsFor, TapRound, total } from "./tap-challenge";

const tap = (time: number) => ({ time, status: "counted" });

function memory() {
  let value: string | null = null;
  return { getItem: () => value, setItem: (_key: string, text: string) => { value = text; } };
}

describe("30-second toe taps", () => {
  it("scores by approach time and excludes the countdown, uncertain taps and overtime", () => {
    const events = [2.99, 3, 12.99, 13, 23, 32.99, 33].map(tap);
    const late = { ...tap(32.95), confirmed_time: 33.04 };
    expect(splitsFor([...events, late, { time: 15, status: "review" }])).toEqual([2, 1, 3]);
    expect(pace(1, 0)).toBeNull();
    expect(pace(5, 10)).toBe(30);
    expect(pace(5, 30.2)).toBe(10);
  });

  it("rejects stalled or completely untracked sessions and flags gaps", () => {
    const round = new TapRound();
    round.observe(1, true);
    round.observe(32.95, false);
    expect(round.finish([])).toBeNull();
    const stalled = new TapRound();
    stalled.observe(5, true);
    expect(stalled.finish([tap(4)])).toBeNull();
    const partial = new TapRound();
    partial.observe(3.2, true);
    partial.observe(32.8, true);
    expect(partial.finish([tap(5)])?.gaps).toBe(true);
    const complete = new TapRound();
    for (let i = 3; i < 33; i++) complete.observe(i + .2, true);
    expect(complete.finish([])?.gaps).toBe(false);
  });

  it("retains the best clean score beyond five rounds and labels interrupted rounds", () => {
    const storage = memory();
    const row = { completedAt: new Date().toISOString(), splits: splitsFor([tap(4), tap(15)]), gaps:false };
    expect(saveScore(row, storage).record).toBe(true);
    for (let i = 0; i < 5; i++) saveScore({ ...row, splits:[1,0,0] }, storage);
    const high = saveScore({ ...row, splits:[4,4,4], gaps:true }, storage);
    expect(high.record).toBe(false);
    const history = readScores(storage);
    expect(history.best).toBe(2);
    expect(history.recent).toHaveLength(5);
    expect(total(history.recent[0].splits)).toBe(12);
    expect(history.recent[0].gaps).toBe(true);
  });

  it("handles malformed scores and storage failures", () => {
    const storage = memory();
    storage.setItem("", JSON.stringify({best:-1, recent:[null, {splits:["bad"]}]}));
    expect(readScores(storage)).toEqual({ best:null, recent:[] });
    const blocked = () => { throw new Error("Unavailable"); };
    const row = { completedAt:new Date().toISOString(), splits:splitsFor([]), gaps:false };
    expect(saveScore(row, {getItem:blocked, setItem:blocked}).saved).toBe(false);
  });
});
