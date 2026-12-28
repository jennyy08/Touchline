import { describe, expect, it } from "vitest";
import { cueReviewSummary, cueVerdict, readReview, reviewSummary } from "./close-control-review";

const sha = "video-hash";

describe("close-control player review", () => {
  it("keeps left/right labels separate from automatic counts and pairs recovery times", () => {
    const markers = [
      { id: "a", time: 3, label: "recovery" as const },
      { id: "b", time: 1, label: "control_break" as const },
      { id: "c", time: 4, label: "left_foot" as const },
      { id: "d", time: 5, label: "right_foot" as const },
    ];
    expect(reviewSummary(markers)).toEqual({
      left: 1, right: 1, unclear: 0, breaks: 1, recoverySeconds: [2], openBreak: false,
    });
  });

  it("does not invent a recovery for an unpaired break", () => {
    expect(reviewSummary([{ id: "a", time: 2, label: "control_break" }]))
      .toMatchObject({ breaks: 1, recoverySeconds: [], openBreak: true });
  });

  it("retains a reported contact whose foot is unclear", () => {
    expect(reviewSummary([{ id: "a", time: 7.3, label: "unclear_foot" }]))
      .toMatchObject({ left: 0, right: 0, unclear: 1 });
  });

  it("accepts matching review JSON and rejects another video or invalid timing", () => {
    const review = { schema_version: 1, video_sha256: sha,
      markers: [{ id: "a", time: 2, label: "left_foot" }] };
    expect(readReview(review, sha, 5).markers).toHaveLength(1);
    expect(() => readReview(review, "another-video", 5)).toThrow(/does not match/);
    expect(() => readReview({ ...review, markers: [{ ...review.markers[0], time: 6 }] }, sha, 5))
      .toThrow(/invalid marker/);
  });

  it("round-trips cue verdicts and a missed touch separately from automatic cues", () => {
    const review = readReview({ schema_version: 1, video_sha256: sha,
      markers: [{ id: "missed", time: 2.15, label: "right_foot", source: "missed_touch" }],
      cue_reviews: [{ cue_id: "cue-1", cue_time: 2, label: "not_touch" }] }, sha, 5);
    expect(review.markers[0].source).toBe("missed_touch");
    expect(cueVerdict(review, { id: "cue-1", time: 2 })).toBe("not_touch");
    expect(cueReviewSummary(review, [{ id: "cue-1", time: 2 }, { id: "cue-2", time: 3 }]))
      .toMatchObject({ reviewed: 1, rejected: 1, left: 0, right: 0, stale: 0 });
    expect(cueVerdict(review, { id: "cue-1", time: 2.2 })).toBeNull();
  });

  it("rejects malformed or duplicate cue verdicts without discarding valid older reviews", () => {
    const old = { schema_version: 1, video_sha256: sha, markers: [] };
    expect(readReview(old, sha, 5).cue_reviews).toEqual([]);
    const cue = { cue_id: "one", cue_time: 2, label: "left_touch" };
    expect(() => readReview({ ...old, cue_reviews: [cue, cue] }, sha, 5))
      .toThrow(/duplicate cue/);
    expect(() => readReview({ ...old, cue_reviews: [{ ...cue, label: "counted" }] }, sha, 5))
      .toThrow(/invalid cue/);
    expect(() => readReview({ ...old, cue_reviews: [{ ...cue, cue_time: 6 }] }, sha, 5))
      .toThrow(/invalid cue/);
  });
});
