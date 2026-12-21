/** Player annotations live separately from automatic close-control analysis. */
export const reviewLabels = ["left_foot", "right_foot", "unclear_foot", "control_break", "recovery"] as const;
export type ReviewLabel = (typeof reviewLabels)[number];
export interface CoachingMarker {
  id: string;
  time: number;
  label: ReviewLabel;
}
export interface CoachingReview {
  schema_version: 1;
  video_sha256: string;
  markers: CoachingMarker[];
}

export function readReview(value: unknown, sha: string, duration: number): CoachingReview {
  if (!value || typeof value !== "object") throw new Error("Review JSON must be an object.");
  const candidate = value as Partial<CoachingReview>;
  if (candidate.schema_version !== 1 || candidate.video_sha256 !== sha || !Array.isArray(candidate.markers))
    throw new Error("Review JSON does not match this video or review format.");
  if (candidate.markers.some((marker) => !marker || typeof marker.id !== "string" ||
      !Number.isFinite(marker.time) || marker.time < 0 || marker.time > duration ||
      !reviewLabels.includes(marker.label)))
    throw new Error("Review JSON contains an invalid marker.");
  if (new Set(candidate.markers.map((marker) => marker.id)).size !== candidate.markers.length)
    throw new Error("Review JSON contains duplicate marker IDs.");
  return { schema_version: 1, video_sha256: sha,
    markers: [...candidate.markers].sort((a, b) => a.time - b.time) };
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
