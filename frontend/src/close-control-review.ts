/** Player annotations live separately from automatic close-control analysis. */
export const reviewLabels = ["left_foot", "right_foot", "unclear_foot", "control_break", "recovery"] as const;
export type ReviewLabel = (typeof reviewLabels)[number];
export const cueLabels = ["left_touch", "right_touch", "unclear_touch", "not_touch"] as const;
export type CueLabel = (typeof cueLabels)[number];
export interface CoachingMarker {
  id: string;
  time: number;
  label: ReviewLabel;
  source?: "missed_touch";
}
export interface CueReview {
  cue_id: string;
  cue_time: number;
  label: CueLabel;
}
export interface CoachingReview {
  schema_version: 1;
  video_sha256: string;
  markers: CoachingMarker[];
  cue_reviews?: CueReview[];
}

export function readReview(value: unknown, sha: string, duration: number): CoachingReview {
  if (!value || typeof value !== "object") throw new Error("Review JSON must be an object.");
  const candidate = value as Partial<CoachingReview>;
  if (candidate.schema_version !== 1 || candidate.video_sha256 !== sha || !Array.isArray(candidate.markers))
    throw new Error("Review JSON does not match this video or review format.");
  if (candidate.markers.some((marker) => !marker || typeof marker.id !== "string" ||
      !Number.isFinite(marker.time) || marker.time < 0 || marker.time > duration ||
      !reviewLabels.includes(marker.label) ||
      (marker.source !== undefined && marker.source !== "missed_touch")))
    throw new Error("Review JSON contains an invalid marker.");
  if (new Set(candidate.markers.map((marker) => marker.id)).size !== candidate.markers.length)
    throw new Error("Review JSON contains duplicate marker IDs.");
  const cues = candidate.cue_reviews ?? [];
  if (!Array.isArray(cues) || cues.some((cue) => !cue || typeof cue.cue_id !== "string" ||
      !Number.isFinite(cue.cue_time) || cue.cue_time < 0 || cue.cue_time > duration ||
      !cueLabels.includes(cue.label)))
    throw new Error("Review JSON contains an invalid cue verdict.");
  if (new Set(cues.map((cue) => cue.cue_id)).size !== cues.length)
    throw new Error("Review JSON contains duplicate cue verdicts.");
  return { schema_version: 1, video_sha256: sha,
    markers: [...candidate.markers].sort((a, b) => a.time - b.time),
    cue_reviews: [...cues] };
}

export function cueVerdict(review: CoachingReview, cue: { id: string; time: number }): CueLabel | null {
  const saved = review.cue_reviews?.find((item) => item.cue_id === cue.id);
  return saved && Math.abs(saved.cue_time - cue.time) <= .05 ? saved.label : null;
}

export function cueReviewSummary(review: CoachingReview, cues: { id: string; time: number }[]) {
  const labels = cues.map((cue) => cueVerdict(review, cue));
  return {
    reviewed: labels.filter((label) => label !== null).length,
    left: labels.filter((label) => label === "left_touch").length,
    right: labels.filter((label) => label === "right_touch").length,
    unclear: labels.filter((label) => label === "unclear_touch").length,
    rejected: labels.filter((label) => label === "not_touch").length,
    stale: (review.cue_reviews ?? []).length - labels.filter((label) => label !== null).length,
  };
}

export function reviewSummary(markers: CoachingMarker[]) {
  const ordered = [...markers].sort((a, b) => a.time - b.time);
  let openBreak: number | null = null;
  const recoverySeconds: number[] = [];
  for (const marker of ordered) {
    if (marker.label === "control_break" && openBreak === null) openBreak = marker.time;
    if (marker.label === "recovery" && openBreak !== null && marker.time >= openBreak) {
      recoverySeconds.push(marker.time - openBreak);
      openBreak = null;
    }
  }
  return {
    left: ordered.filter((marker) => marker.label === "left_foot").length,
    right: ordered.filter((marker) => marker.label === "right_foot").length,
    unclear: ordered.filter((marker) => marker.label === "unclear_foot").length,
    breaks: ordered.filter((marker) => marker.label === "control_break").length,
    recoverySeconds,
    openBreak: openBreak !== null,
  };
}
