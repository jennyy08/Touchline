import { describe, expect, it } from "vitest";
import { readReview, reviewSummary } from "./close-control-review";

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
});
