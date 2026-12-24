import { header, footer } from "./library-shared";
import { AnnotatedPlayer } from "./player";
import { cueReviewSummary, cueVerdict, readReview, reviewSummary,
  type CoachingReview, type CueLabel, type ReviewLabel } from "./close-control-review";
import type { Result } from "./types";
import "./library.css";
import "./close-control.css";

interface SideChange {
  id: string;
  from_side: "left" | "right";
  to_side: "left" | "right";
  start: number;
  end: number;
  confirmed_at: number;
}
interface PaceCrossing {
  id: string;
  direction: "left" | "right";
  start: number;
  end: number;
  duration_seconds: number;
  unobserved_frames: number;
}
interface FootCandidate {
  id: string;
  time: number;
  start: number;
  end: number;
  foot: "left" | "right" | "unclear";
  observed_frames: number;
  reason: string;
  ambiguous_times?: number[];
  both_feet_near_times?: number[];
}
interface CloseResult extends Result {
  drill: "close_control";
  close_control: {
    side_changes: SideChange[];
    pace?: { crossings: PaceCrossing[]; median_seconds: number | null; basis: string };
    foot_contacts?: { candidates: FootCandidate[]; basis: string };
    observed_frames: number;
    notes: string[];
    setup: { markers: [number, number] };
  };
}
const app = document.querySelector<HTMLElement>("#app")!;
app.innerHTML = `${header}<main class="close-page"><a class="back-link" href="/#drills">← Practice library</a><section class="close-heading"><p class="overline">CLOSE CONTROL / EXPERIMENTAL</p><h1>Work the space.<br><em>Keep the ball close.</em></h1><p>Move between your two markers at your own pace. This first analysis shows visible left/right changes and where the ball was tracked; it does not count forward/back runs or judge your technique.</p></section><section class="close-panel"><div><h2>Start with a clip.</h2><p>Use a fixed camera with both markers and the ball visible. Select the two markers on a paused frame before analysis.</p><label for="file">Practice video</label><input id="file" type="file" accept="video/*,.mov,.mp4"/><p id="error" role="alert" hidden></p></div><div id="setup" hidden><div class="close-preview"><video id="preview" controls playsinline></video><canvas id="marker-canvas" aria-label="Marker placement"></canvas></div><button id="choose-markers">Select two marker positions</button><div class="marker-inputs"><label>Left marker, % of frame <input id="left-marker" type="number" min="0" max="100" step="0.1"/></label><label>Right marker, % of frame <input id="right-marker" type="number" min="0" max="100" step="0.1"/></label></div><p id="setup-status" role="status">Click Select, then click each marker on the video. You can also enter positions above.</p><button id="analyze" class="action">Analyze clip →</button></div></section><div id="progress" role="status" hidden><p id="stage"></p><progress id="bar"></progress></div><section id="result" class="close-results" hidden><div class="close-result-heading"><div><p class="overline">YOUR REPLAY</p><h2>See what happened.</h2><p id="summary"></p></div><button id="export">Export analysis JSON</button></div><div class="close-result-grid"><div><div class="close-video"><video id="video" controls playsinline></video><canvas id="overlay"></canvas><canvas id="guides"></canvas></div><div class="close-controls"><button id="previous">← Frame</button><button id="next">Frame →</button><label>Speed <select id="speed"><option value="1">1×</option><option value="0.5">0.5×</option><option value="0.25">0.25×</option></select></label><label><input id="tracking" type="checkbox" checked/> Show tracking</label></div><p id="tracking-status" role="status"></p></div><aside><h3>Visible side changes</h3><p>Each change means the observed ball moved across the dashed midpoint and stayed on the other side briefly. It does not prove the ball reached either marker. Select one to replay it.</p><div id="changes" class="close-changes"></div><details><summary>Tracking details</summary><p id="tracking-summary"></p><div id="gaps"></div></details><details><summary>What this can and cannot show</summary><ul id="notes"></ul></details></aside></div></section><section id="export-fallback" hidden><label for="export-json">Copy analysis JSON if the download did not work</label><textarea id="export-json" readonly rows="6"></textarea></section></main>${footer}`;
const pacePanel = document.createElement("section");
pacePanel.className = "close-pace";
pacePanel.innerHTML = `<h3>Crossing pace</h3><p id="pace-summary"></p><div id="pace-list"></div>`;
document.querySelector("#changes")!.after(pacePanel);
const contactPanel = document.createElement("section");
contactPanel.className = "close-contacts";
contactPanel.innerHTML = `<h3>Foot-use cues</h3><p id="contact-summary"></p><p id="cue-review-summary"></p><div id="cue-verdict" class="cue-verdict"><p id="cue-selection">Select an interval, then replay it before deciding.</p><div class="cue-verdict-buttons"><button data-verdict="left_touch">Left touch</button><button data-verdict="right_touch">Right touch</button><button data-verdict="unclear_touch">Touch, foot unclear</button><button data-verdict="not_touch">No touch</button><button id="cue-clear">Clear decision</button></div><button id="cue-next">Next unchecked cue →</button></div><div id="contact-list"></div><div class="missed-touch"><p>A long interval can contain multiple touches. Pause near each touch the cue did not isolate, then add it here. You can adjust its time afterward.</p><select id="missed-foot" aria-label="Foot for missed touch"><option value="unclear_foot">Foot unclear</option><option value="left_foot">Left foot</option><option value="right_foot">Right foot</option></select><button id="add-missed">Add missed touch at playhead</button></div>`;
pacePanel.after(contactPanel);
const reviewPanel = document.createElement("section");
reviewPanel.className = "close-review";
reviewPanel.innerHTML = `<h3>Your review</h3><p>Mark visible foot contacts or moments when you lost and regained control. These are your labels, separate from the automatic analysis.</p><div class="review-add"><select id="review-label" aria-label="Marker type"><option value="left_foot">Left foot contact</option><option value="right_foot">Right foot contact</option><option value="unclear_foot">Foot unclear</option><option value="control_break">Lost control</option><option value="recovery">Regained control</option></select><button id="review-add">Mark current time</button></div><p id="review-summary"></p><div id="review-list"></div><div class="review-files"><button id="review-export">Export review JSON</button><label>Import review JSON <input id="review-import" type="file" accept="application/json,.json"/></label></div>`;
contactPanel.after(reviewPanel);

const $ = <T extends HTMLElement>(id: string) => document.getElementById(id) as T;
const preview = $<HTMLVideoElement>("preview");
const video = $<HTMLVideoElement>("video");
const canvas = $<HTMLCanvasElement>("marker-canvas");
const player = new AnnotatedPlayer(video, $<HTMLCanvasElement>("overlay"), $("tracking-status"));
let sourceUrl = "";
let markerClicks: number[] = [];
let selecting = false;
let busy = false;
let result: CloseResult | null = null;
let review: CoachingReview | null = null;
let selectedCueId: string | null = null;

function showError(message: unknown) {
  $("error").textContent = message instanceof Error ? message.message : String(message);
  $("error").hidden = false;
}
const reviewKey = (sha: string) => `touchline.close-control.review.${sha}`;
const markerName = (label: ReviewLabel) => ({ left_foot: "Left foot contact", right_foot: "Right foot contact", unclear_foot: "Foot unclear",
  control_break: "Lost control", recovery: "Regained control" })[label];
function saveReview() {
  if (!review) return;
  review.markers.sort((a, b) => a.time - b.time);
  try { localStorage.setItem(reviewKey(review.video_sha256), JSON.stringify(review)); }
  catch { showError("This browser could not save your review. Export the JSON to keep a copy."); }
  renderReview();
  renderCueReview();
}
function renderReview() {
  if (!review || !result) return;
  const summary = reviewSummary(review.markers);
  $("review-summary").textContent = `${summary.left} left · ${summary.right} right · ${summary.unclear} unclear contacts marked by you · ${summary.breaks} control break${summary.breaks === 1 ? "" : "s"}${summary.recoverySeconds.length ? ` · recovery times ${summary.recoverySeconds.map((t) => t.toFixed(2) + "s").join(", ")}` : ""}${summary.openBreak ? " · one break still awaiting a recovery marker" : ""}`;
  $("review-list").replaceChildren();
  for (const marker of review.markers) {
    const row = document.createElement("div");
    row.className = "review-row";
    const seek = document.createElement("button");
    seek.textContent = `${marker.source === "missed_touch" ? "Missed · " : ""}${markerName(marker.label)}`;
    seek.onclick = () => player.seek(Math.max(0, marker.time - .3));
    const time = document.createElement("input");
    time.type = "number"; time.min = "0"; time.max = String(result.video.duration); time.step = ".01";
    time.value = marker.time.toFixed(2); time.setAttribute("aria-label", `Time for ${markerName(marker.label)}`);
    const commitTime = () => {
      if (!result || !Number.isFinite(time.valueAsNumber) || time.valueAsNumber < 0 || time.valueAsNumber > result.video.duration) {
        showError("Review time must be inside the video."); time.value = marker.time.toFixed(2); return;
      }
      marker.time = time.valueAsNumber; saveReview();
    };
    time.onchange = commitTime;
    time.onblur = commitTime;
    const remove = document.createElement("button");
    remove.textContent = "Remove"; remove.setAttribute("aria-label", `Remove ${markerName(marker.label)} at ${marker.time.toFixed(2)} seconds`);
    remove.onclick = () => { review!.markers = review!.markers.filter((m) => m.id !== marker.id); saveReview(); };
    row.append(seek, time, remove);
    $("review-list").append(row);
  }
  if (!review.markers.length) $("review-list").textContent = "No moments marked yet. Pause on a clear contact or control break to add one.";
}
const verdictName = (label: CueLabel) => ({ left_touch: "Left touch", right_touch: "Right touch",
  unclear_touch: "Touch, foot unclear", not_touch: "No touch" })[label];
function selectedCue(): FootCandidate | undefined {
  return result?.close_control.foot_contacts?.candidates.find((cue) => cue.id === selectedCueId);
}
function renderCueReview() {
  if (!result || !review) return;
  const cues = result.close_control.foot_contacts?.candidates ?? [];
  const summary = cueReviewSummary(review, cues);
  $("cue-review-summary").textContent = `${summary.reviewed}/${cues.length} cues checked · ${summary.left} left · ${summary.right} right · ${summary.unclear} unclear touches · ${summary.rejected} ruled out${summary.stale ? ` · ${summary.stale} saved decisions no longer match this analysis` : ""}. These are decisions on cues, not a complete touch count.`;
  const selected = selectedCue();
  $("cue-selection").textContent = selected
    ? `${selected.start.toFixed(1)}–${selected.end.toFixed(1)}s selected · ${cueVerdict(review, selected) ? verdictName(cueVerdict(review, selected)!) : "unchecked"}.${selected.both_feet_near_times?.length ? ` Both feet appear near the ball around ${selected.both_feet_near_times.slice(0, 3).map((time) => time.toFixed(1) + "s").join(", ")}; the suggested foot may be wrong.` : ""} Replay and choose what you actually saw.`
    : "Select an interval, then replay it before deciding.";
  for (const button of document.querySelectorAll<HTMLButtonElement>("[data-verdict], #cue-clear")) {
    button.disabled = !selected;
    button.setAttribute("aria-pressed", String(Boolean(selected && button.dataset.verdict === cueVerdict(review, selected))));
  }
  $<HTMLButtonElement>("cue-next").disabled = cues.every((cue) => cueVerdict(review!, cue) !== null);
  $("contact-list").replaceChildren();
  for (const candidate of cues) {
    const button = document.createElement("button");
    const decision = cueVerdict(review, candidate);
    button.textContent = `${candidate.start.toFixed(1)}–${candidate.end.toFixed(1)}s · ${candidate.foot === "unclear" ? "foot unclear" : candidate.foot + " foot nearby"}${candidate.both_feet_near_times?.length && candidate.foot !== "unclear" ? " · both feet near briefly" : ""}${candidate.observed_frames === 1 ? " · one observed frame" : ""}${decision ? ` · Reviewed: ${verdictName(decision)}` : ""}`;
    button.classList.toggle("selected", candidate.id === selectedCueId);
    button.classList.toggle("reviewed", decision !== null);
    button.onclick = () => { selectedCueId = candidate.id; player.seek(Math.max(0, candidate.start - 0.2)); renderCueReview(); };
    $("contact-list").append(button);
  }
  if (!cues.length) $("contact-list").textContent = "No foot/ball proximity episode found. This does not mean there were no touches.";
}
for (const button of document.querySelectorAll<HTMLButtonElement>("[data-verdict]")) {
  button.onclick = () => {
    const cue = selectedCue();
    if (!cue || !review) return;
    review.cue_reviews = (review.cue_reviews ?? []).filter((item) => item.cue_id !== cue.id);
    review.cue_reviews.push({ cue_id: cue.id, cue_time: cue.time, label: button.dataset.verdict as CueLabel });
    saveReview();
  };
}
$("cue-clear").onclick = () => {
  const cue = selectedCue();
  if (!cue || !review) return;
  review.cue_reviews = (review.cue_reviews ?? []).filter((item) => item.cue_id !== cue.id);
  saveReview();
};
$("cue-next").onclick = () => {
  if (!result || !review) return;
  const cue = result.close_control.foot_contacts?.candidates.find((item) => cueVerdict(review!, item) === null);
  if (!cue) return;
  selectedCueId = cue.id;
  player.seek(Math.max(0, cue.start - 0.2));
  renderCueReview();
};
$("add-missed").onclick = () => {
  if (!result || !review) return;
  if (video.readyState === 0) return showError("Wait for the video to load, then pause near the missed touch.");
  const time = video.currentTime;
  if (!Number.isFinite(time) || time < 0 || time > result.video.duration) return showError("Wait for the video to load, then pause near the missed touch.");
  const label = $<HTMLSelectElement>("missed-foot").value as ReviewLabel;
  review.markers.push({ id: crypto.randomUUID(), time, label, source: "missed_touch" });
  saveReview();
};
function positions(): [number, number] | null {
  const left = $<HTMLInputElement>("left-marker").valueAsNumber / 100;
  const right = $<HTMLInputElement>("right-marker").valueAsNumber / 100;
  return Number.isFinite(left) && Number.isFinite(right) &&
    left >= 0 && right <= 1 && right - left >= 0.1 ? [left, right] : null;
}
function drawLines(target: HTMLCanvasElement, markers: [number, number] | null) {
  const ctx = target.getContext("2d")!;
  ctx.clearRect(0, 0, target.width, target.height);
  if (!markers) return;
  ctx.strokeStyle = "#b8f96a";
  ctx.lineWidth = Math.max(3, target.width / 400);
  for (const x of markers) {
    ctx.beginPath();
    ctx.moveTo(x * target.width, 0);
    ctx.lineTo(x * target.width, target.height);
    ctx.stroke();
  }
  ctx.strokeStyle = "rgba(255, 255, 255, 0.75)";
  ctx.setLineDash([12, 10]);
  ctx.beginPath();
  ctx.moveTo(((markers[0] + markers[1]) / 2) * target.width, 0);
  ctx.lineTo(((markers[0] + markers[1]) / 2) * target.width, target.height);
  ctx.stroke();
  ctx.setLineDash([]);
}
function updateMarkers() {
  const selected = positions();
  drawLines(canvas, selected);
  $("setup-status").textContent = selected
    ? "Markers set. The analysis will use their midpoint for visible side changes."
    : "Select two markers at least 10% of the frame apart.";
}
for (const id of ["left-marker", "right-marker"])
  $<HTMLInputElement>(id).oninput = updateMarkers;
$("choose-markers").onclick = () => {
  if (!preview.videoWidth) return showError("Wait for the preview to load first.");
  selecting = true;
  markerClicks = [];
  preview.pause();
  canvas.classList.add("selecting");
  $("setup-status").textContent = "Click the left marker, then the right marker.";
};
canvas.onclick = (event) => {
  if (!selecting) return;
  const rect = canvas.getBoundingClientRect();
  markerClicks.push((event.clientX - rect.left) / rect.width);
  if (markerClicks.length < 2) {
    $("setup-status").textContent = "Now click the other marker.";
    return;
  }
  const sorted = markerClicks.sort((a, b) => a - b);
  $<HTMLInputElement>("left-marker").value = (sorted[0] * 100).toFixed(1);
  $<HTMLInputElement>("right-marker").value = (sorted[1] * 100).toFixed(1);
  selecting = false;
  canvas.classList.remove("selecting");
  updateMarkers();
};
$<HTMLInputElement>("file").onchange = () => {
  const file = $<HTMLInputElement>("file").files?.[0];
  if (!file) return;
  if (file.size > 250 * 1024 * 1024) return showError("Video exceeds 250 MB. Trim it first.");
  if (sourceUrl) URL.revokeObjectURL(sourceUrl);
  sourceUrl = URL.createObjectURL(file);
  preview.src = sourceUrl;
  $("setup").hidden = false;
  $("result").hidden = true;
  $("error").hidden = true;
  for (const id of ["left-marker", "right-marker"]) $<HTMLInputElement>(id).value = "";
  updateMarkers();
};
preview.onloadedmetadata = () => {
  canvas.width = preview.videoWidth;
  canvas.height = preview.videoHeight;
  updateMarkers();
};
preview.onerror = () => showError("This browser cannot preview the video. Re-export it as H.264 MP4.");

async function request(url: string, options?: RequestInit) {
  const response = await fetch(url, options);
  if (!response.ok) {
    const body = await response.json().catch(() => ({}));
    throw new Error(body.detail ?? `Request failed (${response.status}).`);
  }
  return response.json();
}
function show(data: CloseResult, id: string) {
  if (data.drill !== "close_control") throw new Error("This result belongs to another drill.");
  result = data;
  selectedCueId = null;
  review = { schema_version: 1, video_sha256: data.video.sha256, markers: [] };
  let saved: string | null = null;
  try { saved = localStorage.getItem(reviewKey(data.video.sha256)); }
  catch { showError("This browser could not read your saved review. Import a JSON copy if you have one."); }
  if (saved) {
    try { review = readReview(JSON.parse(saved), data.video.sha256, data.video.duration); }
    catch { showError("Saved review could not be read. Export any other copy before replacing it."); }
  }
  player.load(data, `/api/jobs/${id}/video`);
  $("result").hidden = false;
  const changes = data.close_control.side_changes;
  $("summary").textContent = `${changes.length} visible side change${changes.length === 1 ? "" : "s"} · ${data.video.duration.toFixed(1)}s clip`;
  const guides = $<HTMLCanvasElement>("guides");
  guides.width = data.video.width;
  guides.height = data.video.height;
  drawLines(guides, data.close_control.setup.markers);
  $("changes").replaceChildren();
  for (const change of changes) {
    const button = document.createElement("button");
    button.textContent = `${change.start.toFixed(1)}–${change.end.toFixed(1)}s · ${change.from_side} to ${change.to_side}`;
    button.onclick = () => player.seek(Math.max(0, change.start - 0.3));
    $("changes").append(button);
  }
  if (!changes.length) $("changes").textContent = "No supported side change found. Review the video and tracking before interpreting that result.";
  const pace = data.close_control.pace;
  $("pace-list").replaceChildren();
  if (!pace?.crossings.length) {
    $("pace-summary").textContent = "No complete, continuously tracked marker-to-marker crossing to time.";
  } else {
    $("pace-summary").textContent = `${pace.crossings.length} measured crossing${pace.crossings.length === 1 ? "" : "s"} · median ${pace.median_seconds!.toFixed(2)}s. Timed over the inner 70% of marker spacing, not metres per second. Brief tracking gaps and different routes can affect the comparison.`;
    for (const crossing of pace.crossings) {
      const button = document.createElement("button");
      button.textContent = `${crossing.duration_seconds.toFixed(2)}s · toward ${crossing.direction} · ${crossing.start.toFixed(1)}–${crossing.end.toFixed(1)}s${crossing.unobserved_frames ? ` · ${crossing.unobserved_frames} unobserved frame${crossing.unobserved_frames === 1 ? "" : "s"}` : ""}`;
      button.onclick = () => player.seek(Math.max(0, crossing.start - 0.3));
      $("pace-list").append(button);
    }
  }
  const contacts = data.close_control.foot_contacts;
  if (!contacts) {
    $("contact-summary").textContent = "This saved analysis predates foot-contact candidates. Reanalyze the clip to inspect them.";
  } else {
    $("contact-summary").textContent = `${contacts.candidates.length} nearby-foot intervals to inspect. Image proximity is not proof of a touch; these do not affect your review or side-change total.`;
  }
  $("tracking-summary").textContent = `${data.close_control.observed_frames} of ${data.video.frames} frames had an observed ball position. Gaps are tracking limitations, not proof of a mistake.`;
  $("gaps").replaceChildren();
  for (const gap of data.tracking_gaps) {
    const button = document.createElement("button");
    button.textContent = `${gap.start.toFixed(1)}–${gap.end.toFixed(1)}s · tracking missing`;
    button.onclick = () => player.seek(Math.max(0, gap.start - 0.3));
    $("gaps").append(button);
  }
  $("notes").replaceChildren();
  for (const message of [...data.close_control.notes, ...data.warnings]) {
    const item = document.createElement("li");
    item.textContent = message;
    $("notes").append(item);
  }
  renderReview();
  renderCueReview();
  history.replaceState(null, "", `?job=${encodeURIComponent(id)}`);
}
async function follow(id: string) {
  for (;;) {
    const status = await request(`/api/jobs/${id}`);
    $("stage").textContent = `${status.stage.replaceAll("_", " ")} · ${status.frames} / ${status.total || "?"} frames`;
    const bar = $<HTMLProgressElement>("bar");
    if (status.total) { bar.max = status.total; bar.value = status.frames; }
    else bar.removeAttribute("value");
    if (status.stage === "error" || status.stage === "cancelled") throw new Error(status.error);
    if (status.stage === "complete") { show(await request(`/api/jobs/${id}/result`), id); return; }
    await new Promise((resolve) => setTimeout(resolve, 700));
  }
}
$("analyze").onclick = async () => {
  const file = $<HTMLInputElement>("file").files?.[0];
  const markers = positions();
  if (!file) return showError("Choose a video first.");
  if (!markers) return showError("Select two separated marker positions first.");
  if (busy) return;
  busy = true;
  $<HTMLButtonElement>("analyze").disabled = true;
  $("error").hidden = true;
  $("result").hidden = true;
  $("progress").hidden = false;
  $("stage").textContent = "Uploading locally…";
  try {
    const body = new FormData();
    body.append("file", file);
    body.append("drill", "close_control");
    body.append("setup", JSON.stringify({ roi: [0, 0, 1, 1], markers, require_markers: true }));
    const job = await request("/api/jobs", { method: "POST", body });
    await follow(job.id);
  } catch (error) { showError(error); }
  finally {
    busy = false;
    $<HTMLButtonElement>("analyze").disabled = false;
    $("progress").hidden = true;
  }
};
$("previous").onclick = () => player.step(-1);
$("next").onclick = () => player.step(1);
$<HTMLSelectElement>("speed").onchange = () => video.playbackRate = Number($<HTMLSelectElement>("speed").value);
$<HTMLInputElement>("tracking").onchange = () => {
  player.enabled = $<HTMLInputElement>("tracking").checked;
  $("guides").hidden = !player.enabled;
};
$("export").onclick = () => {
  if (!result) return;
  const json = JSON.stringify(result, null, 2);
  const url = URL.createObjectURL(new Blob([json], { type: "application/json" }));
  const link = document.createElement("a");
  link.href = url;
  link.download = "touchline-close-control.json";
  link.click();
  setTimeout(() => URL.revokeObjectURL(url), 10000);
  $("export-fallback").hidden = false;
  $<HTMLTextAreaElement>("export-json").value = json;
};
$("review-add").onclick = () => {
  if (!review || !result) return;
  review.markers.push({ id: crypto.randomUUID(), time: Math.min(video.currentTime, result.video.duration),
    label: $<HTMLSelectElement>("review-label").value as ReviewLabel });
  saveReview();
};
$("review-export").onclick = () => {
  if (!review) return;
  const url = URL.createObjectURL(new Blob([JSON.stringify(review, null, 2)], { type: "application/json" }));
  const link = document.createElement("a"); link.href = url; link.download = "touchline-close-control-review.json"; link.click();
  setTimeout(() => URL.revokeObjectURL(url), 10000);
};
$<HTMLInputElement>("review-import").onchange = async () => {
  const file = $<HTMLInputElement>("review-import").files?.[0];
  if (!file || !result) return;
  try { review = readReview(JSON.parse(await file.text()), result.video.sha256, result.video.duration); saveReview(); }
  catch (error) { showError(error); }
  $<HTMLInputElement>("review-import").value = "";
};
const job = new URLSearchParams(location.search).get("job");
if (job) follow(job).catch(showError);
