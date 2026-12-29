import { countdown, duration, inRound, pace, readScores, saveScore, TapRound, total } from "./tap-challenge";
import layout from "./live-layout.html?raw";
import "./style.css";
import "./live.css";
import { framePacket, FrameFlight, frameTime } from "./live-protocol";
import meterUrl from "./live-meter.ts?worker&url";
import { ImpactDetector, SoundAssist } from "./live-impact";

document.querySelector("#app")!.innerHTML = layout;
const el = <T extends HTMLElement>(id: string) => document.getElementById(id) as T;
const video = el<HTMLVideoElement>("camera");
const overlay = el<HTMLCanvasElement>("live-overlay");
const toggle = el<HTMLInputElement>("live-show-overlay");
const start = el<HTMLButtonElement>("live-start");
const stop = el<HTMLButtonElement>("live-stop");
const mic = el<HTMLInputElement>("live-mic");
const evidence = el("live-evidence");
const drill = el<HTMLSelectElement>("live-drill");
const taps = new URLSearchParams(location.search).get("drill") === "toe_taps";
drill.value = taps ? "toe_taps" : "juggling";
drill.onchange = () => location.assign(drill.value === "toe_taps" ? "/live.html?drill=toe_taps" : "/live.html");
if (taps) {
  document.title = "Live toe taps · Touchline";
  el<HTMLAnchorElement>("upload-drill").href = "/toe-taps.html";
  el("score-title").textContent = "ESTIMATED TAPS";
  el("live-tip").textContent = "Face the camera. Keep both legs and the ball in view. Start with both feet on the ground.";
  el("live-feedback").textContent = "Waiting for a tap";
  el("live-events").replaceChildren();
  el("tracking-note").textContent = "Green marks the observed ball. The two dots track your ankles. A tap needs a visible approach over the ball on consecutive frames. Fast switches and overlapping feet can cause misses.";
  el("sound-option").hidden = el("sound-note").hidden = true;
  mic.disabled = true;
}
let context: AudioContext | null = null;
let assist: SoundAssist | null = null;
let micOrigin = 0;

function closeMic() {
  const current = context;
  context = null;
  if (current) void current.close().catch(() => {});
  stream?.getAudioTracks().forEach(track => track.stop());
}

async function prepareMic(session: AudioContext, input: MediaStream) {
  await session.audioWorklet.addModule(meterUrl);
  if (session !== context) return;
  const source = session.createMediaStreamSource(input);
  const meter = new AudioWorkletNode(session, "impact-meter", {
    channelCount: 1, channelCountMode: "explicit",
  });
  const detector = new ImpactDetector();
  meter.port.onmessage = ({ data }) => {
    if (context !== session || !assist || !active || stopping || data.time < micOrigin) return;
    const peak = detector.update(data.time - micOrigin, data.energy);
    if (peak !== null) assist.impact(peak);
  };
  const unavailable = () => {
    if (context !== session || stopping) return;
    closeMic();
    fail("Microphone stopped. Only visual touches will be added from now on.");
  };
  meter.onprocessorerror = unavailable;
  const track = input.getAudioTracks()[0];
  if (!track || track.readyState !== "live") throw new Error("Missing microphone");
  track.onended = unavailable;
  source.connect(meter);
  meter.connect(session.destination); // Worklet emits silence.
}

function score(visual: number) {
  const extra = assist?.heard ?? 0;
  el("live-count").textContent = String(visual + extra);
  evidence.textContent = assist ? `${visual} visual · ${extra} sound-assisted` : "Visual evidence only";
}

const format = el<HTMLSelectElement>("tap-format");
const timed = () => taps && format.value === "timed";
const clock = el("tap-clock");
const result = el("tap-result");
const board = el("live-count").parentElement!;
let round: TapRound | null = null;
let roundTimer = 0, roundCount = 0, timeUp = false;

function showHistory(history = readScores()) {
  el("tap-best").textContent = history.best === null ? "No personal best yet" : `Best · ${history.best} taps`;
  const list = el("tap-rounds");
  list.replaceChildren();
  for (const row of history.recent) {
    const li = document.createElement("li");
    const date = new Date(row.completedAt).toLocaleString(undefined, { month:"short", day:"numeric", hour:"numeric", minute:"2-digit" });
    li.textContent = `${date} · ${total(row.splits)} taps · ${row.splits.join(" / ")}${row.gaps ? " · Tracking gaps" : ""}`;
    list.append(li);
  }
}

function chooseMode() {
  el("tap-instructions").hidden = el("tap-history").hidden = !timed();
  start.textContent = timed() ? "Start challenge ↗" : "Start camera ↗";
  stop.textContent = timed() ? "Cancel round" : "Stop session";
  result.hidden = true;
  board.hidden = false;
  el("camera-placeholder").hidden = false;
  el("live-count").textContent = "0";
  el("live-feedback").textContent = "Waiting for a tap";
  evidence.textContent = "Visual evidence only";
  el("live-events").replaceChildren();
  if (timed()) showHistory();
}
if (taps) {
  el("tap-mode").hidden = false;
  format.onchange = chooseMode;
  chooseMode();
}

function tickRound() {
  const elapsed = (performance.now() - origin) / 1000 - countdown;
  if (elapsed >= duration) {
    timeUp = true;
    el("tap-time").textContent = "0";
    el("tap-phase").textContent = "Time’s up";
    clearInterval(roundTimer);
    // Let the final in-window approach receive a confirming camera frame.
    stop.disabled = true;
    roundTimer = window.setTimeout(endSession, 200);
    return;
  }
  const remaining = Math.ceil(elapsed < 0 ? -elapsed : duration - elapsed);
  el("tap-time").textContent = elapsed < 0 ? String(remaining) : `0:${String(remaining).padStart(2, "0")}`;
  el("tap-phase").textContent = elapsed < 0 ? "Get ready" : `Split ${Math.floor(elapsed / 10) + 1} of 3`;
  const rate = pace(roundCount, elapsed);
  evidence.textContent = rate === null ? "Get ready" : `${rate} taps/min`;
}

function finishRound(finished: TapRound, contacts: Contact[]) {
  const completed = finished.finish(contacts);
  if (!completed) {
    fail("Too little camera coverage to save this round. Keep the ball and both feet in view and try again.");
    return;
  }
  const { history, record, saved } = saveScore(completed);
  const count = total(completed.splits);
  score(count);
  board.hidden = el("camera-placeholder").hidden = true;
  result.hidden = false;
  el("tap-outcome").textContent = record ? "New personal best" : "30 seconds complete";
  el("tap-total").textContent = `${count} taps · ${pace(count, duration)} taps/min`;
  const splits = el("tap-splits");
  splits.replaceChildren();
  completed.splits.forEach((value, i) => {
    const cell = document.createElement("div");
    const number = document.createElement("strong");
    number.textContent = String(value);
    cell.append(`${10*i}–${10*(i+1)}s`, number);
    splits.append(cell);
  });
  el("tap-note").textContent = completed.gaps ? "Tracking gaps may have caused missed taps." : "Estimated from camera tracking";
  if (saved) showHistory(history);
  else fail("Couldn’t save this score. Browser storage is unavailable.");
  start.textContent = "Try again ↗";
  el("live-state").textContent = "Round complete";
}

// Rotate buffers so the overlay always uses the exact image sent for analysis.
let capture = document.createElement("canvas");
let waiting = document.createElement("canvas");
let staging = document.createElement("canvas");
let cameraCallback = 0, encoding = false, encodeTimeout = 0;
const flight = new FrameFlight();
let stream: MediaStream | null = null;
let socket: WebSocket | null = null;
let active = false, stopping = false, generation = 0;
let origin = 0, sentAt = 0, lastReply = 0, timer = 0;
let lastFrameTime = -1, lastCapture = -1;
let watchdog = 0;
try { toggle.checked = localStorage.getItem("touchline:live-overlay") !== "false"; } catch {}
function view() {
  overlay.hidden = !toggle.checked || !active;
  video.hidden = toggle.checked && active;
  el("view-label").textContent = toggle.checked && active ? "Last analyzed frame" : "Live preview";
}
toggle.onchange = () => {
  try { localStorage.setItem("touchline:live-overlay", String(toggle.checked)); } catch {}
  view();
};
function fail(message: string) {
  el("live-error").textContent = message;
  el("live-error").hidden = false;
}
function cleanup() {
  ++generation; // Invalidate permission promises and replies from the old session.
  active = false;
  clearInterval(roundTimer);
  round = null;
  clock.hidden = true;
  format.disabled = false;
  closeMic(); assist = null; mic.checked = false; mic.disabled = taps; drill.disabled = false;
  cancelCapture(); clearTimeout(watchdog);
  stream?.getTracks().forEach(t => t.stop());
  stream = null; video.srcObject = null;
  flight.reset();
  start.disabled = false; stop.disabled = true;
  el("live-state").textContent = stopping ? "Session ended" : "Ready to restart";
  el("camera-placeholder").hidden = false;
  view();
}
function sendStop() {
  if (socket?.readyState === WebSocket.OPEN) {
    socket.send(JSON.stringify({type: "stop"}));
    watchdog = window.setTimeout(() => { socket?.close(); cleanup(); fail("Stopping timed out. Start a new session."); }, 10000);
  }
}
function cancelCapture() {
  clearTimeout(timer);
  clearTimeout(encodeTimeout);
  if (cameraCallback) video.cancelVideoFrameCallback(cameraCallback);
  cameraCallback = 0;
  encoding = false;
}

function sendLatest() {
  if (!active || stopping || socket?.readyState !== WebSocket.OPEN) return;
  const next = flight.take(performance.now());
  if (!next) return;
  [capture, waiting] = [waiting, capture];
  sentAt = performance.now();
  socket.send(next.packet);
  watchdog = window.setTimeout(() => { fail("Analysis timed out. Check the server and restart."); socket?.close(); cleanup(); }, 15000);
}

function watchCamera(token: number) {
  if (token !== generation || !active || stopping) return;
  if (typeof video.requestVideoFrameCallback === "function") {
    cameraCallback = video.requestVideoFrameCallback((_, metadata) => {
      watchCamera(token);
      const time = frameTime(performance.now(), metadata.captureTime, metadata.presentationTime);
      void captureFrame(token, time, metadata.mediaTime);
    });
  } else {
    timer = window.setTimeout(() => {
      watchCamera(token);
      void captureFrame(token);
    }, 1000/30);
  }
}

async function captureFrame(token: number, capturedAt = performance.now(), mediaTime = video.currentTime) {
  if (token !== generation || stopping || !active || encoding || video.readyState < 2
      || mediaTime === lastFrameTime || capturedAt < origin || capturedAt <= lastCapture) return;
  encoding = true;
  lastCapture = capturedAt;
  encodeTimeout = window.setTimeout(() => { fail("Camera encoding timed out. Restart the session."); socket?.close(); cleanup(); }, 15000);
  try {
    const scale = Math.min(1, 640 / Math.max(video.videoWidth, video.videoHeight));
    staging.width = Math.round(video.videoWidth * scale);
    staging.height = Math.round(video.videoHeight * scale);
    staging.getContext("2d")!.drawImage(video, 0, 0, staging.width, staging.height);
    lastFrameTime = mediaTime;
    const blob = await new Promise<Blob>((resolve, reject) => staging.toBlob(b => b ? resolve(b) : reject(new Error("Camera frame could not be encoded.")), "image/jpeg", .85));
    const jpeg = await blob.arrayBuffer();
    if (token !== generation || stopping || !active) return;
    [staging, waiting] = [waiting, staging];
    flight.offer(capturedAt, framePacket((capturedAt - origin) / 1000, jpeg));
    sendLatest();
  } catch (error) {
    if (token === generation && !stopping) { fail(String(error)); socket?.close(); cleanup(); }
  } finally {
    if (token === generation) { clearTimeout(encodeTimeout); encoding = false; }
  }
}
type Contact = {time: number; status: string; reason: string};
function events(rows: Contact[]) {
  const list = el("live-events");
  if (rows.length && !list.querySelector("li[data-event]")) list.replaceChildren();
  for (const e of rows) {
    const item = document.createElement("li");
    item.dataset.event = "true";
    item.className = e.status === "counted" ? "live-counted" : "live-review";
    item.textContent = `${e.time.toFixed(2)}s · ${e.status === "counted" ? (taps ? "Estimated tap" : "Estimated touch") : "Needs review"} · ${taps ? (e.reason.startsWith("left") ? "Left foot" : "Right foot") : e.reason.replaceAll("_", " ")}`;
    list.prepend(item);
    while (list.children.length > 8) list.lastElementChild?.remove();
  }
}
function draw(sample: {status: string; box: number[] | null; pose: Record<string, number[]>}) {
  overlay.width = capture.width; overlay.height = capture.height;
  const ctx = overlay.getContext("2d")!;
  ctx.drawImage(capture, 0, 0);
  ctx.lineWidth = 2;
  ctx.strokeStyle = sample.status === "observed" ? "#a7f35b" : "#ffc567";
  ctx.setLineDash(sample.status === "predicted" ? [6, 5] : []);
  if (sample.box) { const [x,y,x2,y2] = sample.box; ctx.strokeRect(x,y,x2-x,y2-y); }
  ctx.setLineDash([]); ctx.fillStyle = "#73dfe0";
  for (const [name, [x,y]] of Object.entries(sample.pose)) {
    if (taps) {
      if (!name.endsWith("_ankle")) continue;
      ctx.fillStyle = name.startsWith("left") ? "#73dfe0" : "#ffae89";
    } else if (name.includes("wrist")) continue;
    ctx.beginPath(); ctx.arc(x,y,taps ? 5 : 3,0,2*Math.PI); ctx.fill();
  }
}
start.onclick = async () => {
  const token = ++generation;
  socket = null;
  format.disabled = true;
  timeUp = false;
  result.hidden = true;
  board.hidden = false;
  const sound = !taps && mic.checked;
  drill.disabled = true;
  mic.disabled = true;
  start.disabled = true; stop.disabled = false; stopping = false;
  el("live-error").hidden = true;
  el("live-metrics").textContent = "";
  score(0);
  el("live-events").replaceChildren();
  el("live-feedback").textContent = taps ? "Waiting for a tap" : "Waiting for a touch";
  el("live-state").textContent = sound ? "Requesting camera and microphone access…" : "Requesting camera permission…";
  try {
    if (!navigator.mediaDevices?.getUserMedia) throw new Error("Camera access needs localhost in a supported browser.");
    if (sound) {
      context = new AudioContext();
      await context.resume();
      if (token !== generation || stopping) return;
    }
    const acquired = await navigator.mediaDevices.getUserMedia({
      video: { width: {ideal:1280}, height: {ideal:720}, frameRate: {ideal:30,max:30} },
      audio: sound && { echoCancellation: false, noiseSuppression: false, autoGainControl: false },
    });
    if (token !== generation || stopping) { acquired.getTracks().forEach(t=>t.stop()); return; }
    stream = acquired;
    video.srcObject = new MediaStream(acquired.getVideoTracks());
    await video.play();
    if (token !== generation || stopping) return;
    if (sound && context) {
      try {
        await prepareMic(context, acquired);
      } catch {
        if (token !== generation || stopping) return;
        closeMic();
        fail("Sound assist is unavailable. Continuing with camera only.");
      }
      if (token !== generation || stopping) return;
    }
    el("camera-placeholder").hidden = true;
    el("live-state").textContent = "Loading local models…";
    const ws = new WebSocket(`${location.protocol === "https:" ? "wss" : "ws"}://${location.host}/api/live`);
    socket = ws;
    watchdog = window.setTimeout(() => { fail("Models took too long to load. Check the server."); ws.close(); cleanup(); }, 60000);
    ws.onopen = () => ws.send(JSON.stringify({type:"start",feet:"off",drill:drill.value}));
    ws.onmessage = (message) => {
      if (token !== generation) return;
      const reply = JSON.parse(message.data);
      if (reply.type === "ready") {
        clearTimeout(watchdog); active = true; origin = performance.now(); lastReply = 0; lastFrameTime = -1; lastCapture = -1;
        if (context && context.state !== "running") {
          closeMic();
          fail("Sound assist paused. Continuing with visual tracking only.");
        }
        if (context && !stopping) {
          micOrigin = context.currentTime;
          assist = new SoundAssist();
          score(0);
        }
        view();
        if (timed() && !stopping) {
          round = new TapRound();
          roundCount = 0;
          clock.hidden = false;
          tickRound();
          roundTimer = window.setInterval(tickRound, 100);
        }
        if (stopping) sendStop(); else watchCamera(token);
      } else if (reply.type === "frame") {
        clearTimeout(watchdog); flight.complete();
        const now = performance.now();
        const fps = lastReply ? 1000 / (now-lastReply) : 0; lastReply = now;
        const additions = !stopping && context && assist
          ? assist.update(reply.sample, reply.new_events, reply.floor_y) : [];
        const ankles = Object.keys(reply.sample.pose).filter(name => name.endsWith("_ankle"));
        if (round) {
          round.observe(reply.sample.time, reply.sample.status === "observed" && ankles.length === 2);
          roundCount += reply.new_events.filter(inRound).length;
          el("live-count").textContent = String(roundCount);
        } else score(reply.count);
        el("live-state").textContent = taps
          ? reply.sample.status !== "observed" ? "Bring the ball into view"
            : ankles.length < 2 ? "Keep both feet visible" : "Tracking toe taps"
          : reply.sample.status === "lost" ? "Tracking lost · hidden touches may be missed" : reply.sample.status === "predicted" ? "Ball predicted · waiting for observation" : reply.floor_y === null ? "Finding floor · contacts may need review" : "Ball observed";
        el("live-metrics").textContent = `${fps.toFixed(1)} processed fps · ${Math.round(now-sentAt)} ms round trip`;
        draw(reply.sample);
        const contacts: Contact[] = [...additions, ...reply.new_events].sort((a, b) => a.time - b.time);
        if (round) {
          events(contacts.filter(inRound).map(e => ({ ...e, time: e.time - countdown })));
        } else events(contacts);
        const latest = contacts.filter(e => round ? inRound(e) : e.status === "counted").at(-1);
        if (latest) {
          const delay = Math.round(performance.now() - origin - latest.time * 1000);
          el("live-feedback").textContent = taps
            ? `${latest.reason.startsWith("left") ? "Left" : "Right"} foot · ${delay} ms after approach`
            : `Last estimate: ${delay} ms after contact`;
        }
        if (stopping) sendStop();
        else sendLatest();
      } else if (reply.type === "stopped") {
        const finished = round;
        if (!finished) { score(reply.count); events(reply.new_events); }
        cleanup();
        if (finished && timeUp) finishRound(finished, reply.events);
        else if (finished) el("live-state").textContent = "Round canceled";
      } else if (reply.type === "error") { fail(reply.message); ws.close(); cleanup(); }
    };
    ws.onerror = () => { if (token === generation) fail("Could not connect to local analysis. Check that the server is running."); };
    ws.onclose = () => { if (token === generation) { if (!stopping && active) fail("Connection closed. Start a new session."); cleanup(); } };
  } catch (error) {
    if (token === generation) {
      const message = error instanceof Error ? error.message : String(error);
      fail(sound ? `${message} Restart with sound assist off to use just the camera.` : message);
      cleanup();
    }
  }
};
stop.onclick = endSession;
function endSession() {
  clearInterval(roundTimer);
  closeMic();
  stopping = true; stop.disabled = true; cancelCapture();
  el("live-state").textContent = "Finishing the last contact…";
  stream?.getTracks().forEach(t=>t.stop());
  if (!socket || socket.readyState !== WebSocket.OPEN) { ++generation; socket?.close(); cleanup(); }
  else if (active && !flight.busy) sendStop();
}
window.addEventListener("pagehide", () => { ++generation; socket?.close(); cleanup(); });
