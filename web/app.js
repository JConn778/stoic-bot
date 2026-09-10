"use strict";

const thread = document.getElementById("thread");
const form = document.getElementById("composer");
const input = document.getElementById("input");
const sendButton = document.getElementById("send");
const drawer = document.getElementById("drawer");
const drawerBody = document.getElementById("drawer-body");
const statusRegion = document.getElementById("status-region");
const challengeButton = document.getElementById("challenge-start");
const startersBlock = document.getElementById("starters");

// The corpus summary line is filled in once /api/corpus answers; the fuller
// breakdown is built from the same payload, on demand, in openAbout() below.
let corpusInfo = null;

/* --------------------------------------------------------- conversation storage */

// One conversation, kept across a reload - not a history you can browse, just
// the thing you were in the middle of. "+" (see events below) is what starts
// a genuinely new one; there is no account behind any of this, so nothing here
// is shared between devices or people.
const CONVO_KEY = "stoic-conversation";

function persistConversation() {
  try {
    localStorage.setItem(CONVO_KEY, JSON.stringify({
      html: thread.innerHTML,
      history,
      citations: Array.from(citationsByTurn.entries()),
      turnCounter,
      challenge,
      closed,
    }));
  } catch (error) {
    // Private browsing, a full quota, or storage disabled outright. Not a
    // reason to fail the turn that got shown either way - it just will not
    // survive a reload.
  }
}

function clearPersistedConversation() {
  try {
    localStorage.removeItem(CONVO_KEY);
  } catch (error) {
    // As above.
  }
}

// True if a saved conversation was actually restored, so startup knows
// whether to leave the default opening and starters in place.
function restoreConversation() {
  let saved;
  try {
    const raw = localStorage.getItem(CONVO_KEY);
    if (!raw) return false;
    saved = JSON.parse(raw);
  } catch (error) {
    return false;
  }
  if (!saved || !saved.turnCounter) return false;

  thread.innerHTML = saved.html;
  history = saved.history || [];
  citationsByTurn.clear();
  for (const [turnId, citations] of saved.citations || []) {
    citationsByTurn.set(Number(turnId), citations);
  }
  turnCounter = saved.turnCounter;
  challenge = saved.challenge || null;
  closed = Boolean(saved.closed);
  startersBlock.hidden = true;

  if (closed) {
    input.disabled = true;
    sendButton.disabled = true;
    input.placeholder = "This conversation has ended";
  } else if (challenge) {
    input.placeholder = "Your answer";
  }
  return true;
}

let history = [];
let busy = false;
let closed = false;
let inFlight = null;      // AbortController for the current request
let elapsedTimer = null;
let statusGeneration = 0;
// When set, the composer is answering a challenge rather than asking a question.
let challenge = null;   // { text, form_id, presses }

// Citations are keyed by turn so that [1] in one answer never resolves to
// another answer's first source.
const citationsByTurn = new Map();
let turnCounter = 0;

/* ------------------------------------------------------------------ helpers */

function escapeHtml(text) {
  return text.replace(/[&<>"']/g, (c) => ({
    "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;",
  }[c]));
}

// Minimal inline emphasis. Work titles read as *Meditations*, and answers
// occasionally reach for emphasis; without this the asterisks show up raw.
// Applied after escaping, so it can never introduce markup from the model.
function inlineEmphasis(html) {
  return html
    .replace(/\*\*([^*]+)\*\*/g, "<strong>$1</strong>")
    .replace(/(^|[\s(])\*(\S[^*\n]*?)\*(?=[\s.,;:!?)]|$)/g, "$1<em>$2</em>");
}

function currentMode() {
  const picked = document.querySelector('input[name="mode"]:checked');
  return picked ? picked.value : "counsel";
}

function scrollToEnd() {
  window.scrollTo({ top: document.body.scrollHeight, behavior: "smooth" });
}

/* ------------------------------------------------------------- starters */

// Generated from stoic/starters.py - keep the two in step (tests/test_starters.py
// fails if they drift). They name a state rather than a situation, so that any
// day is a day one of them applies, and they do not change: the rail is a short
// standing list, not a source of novelty.
const STARTERS = [
  "What is actually mine to control here?",
  "I'm angry and it isn't fading.",
  "I care too much what other people think.",
  "I'm afraid of something that hasn't happened.",
  "What am I putting off, and why?",
  "I'm grieving and I don't know how to carry it.",
  "Nothing is wrong and I still feel restless.",
];

function renderStarters() {
  document.getElementById("starter-rail").innerHTML = STARTERS.map(
    (text) => `<button type="button" class="starter ghost">${escapeHtml(text)}</button>`
  ).join("");
}

/* ---------------------------------------------------------------- speech */

// Stoic-bot reads its answers aloud. Nothing here is a model or a service:
// speechSynthesis is the same machinery that reads a PDF aloud in Preview, it
// costs nothing, and only voices the browser reports as running on this
// machine are used - so an answer is never sent anywhere to be spoken.
//
// Citation numbers are not read. An audiobook does not read footnotes aloud;
// the numbers stay on screen, where they can be tapped.

const SPEECH_KEY = "stoic-speak";
const synth = window.speechSynthesis || null;

// Chrome stops mid-utterance somewhere past a quarter minute of speech, so a
// long answer is spoken as a run of short ones. Sentence-sized pieces also make
// Stop feel immediate rather than "at the end of this paragraph".
const SPEECH_CHUNK = 220;

// A voice per philosopher, so the room sounds like a room. Keyed on speaker id
// rather than assigned in arrival order, so Epictetus sounds the same tomorrow.
// Pitch and rate carry the difference when the machine has fewer voices than
// speakers, which is the common case.
const VOICE_TUNING = {
  epictetus: { index: 0, pitch: 0.95, rate: 1.0 },
  seneca: { index: 1, pitch: 1.06, rate: 0.94 },
  marcus: { index: 2, pitch: 0.88, rate: 0.9 },
};
const DEFAULT_TUNING = { index: 0, pitch: 1, rate: 0.96 };

let speechOn = false;
let localVoices = [];

try {
  speechOn = localStorage.getItem(SPEECH_KEY) === "on";
} catch (error) {
  speechOn = false; // Private browsing. Not a reason to fail.
}

function spokenText(text) {
  // The same reference pattern renderBody turns into buttons, taken out along
  // with the space before it, so "as he wrote [1]." is not read as
  // "as he wrote ."
  return text.replace(/\s*\[\d+\]/g, "").replace(/[ \t]{2,}/g, " ").trim();
}

function speechChunks(text) {
  const pieces = [];
  for (const paragraph of spokenText(text).split(/\n\s*\n/)) {
    let rest = paragraph.replace(/\s+/g, " ").trim();
    while (rest.length > SPEECH_CHUNK) {
      const head = rest.slice(0, SPEECH_CHUNK);
      const sentence = Math.max(
        head.lastIndexOf(". "), head.lastIndexOf("? "), head.lastIndexOf("! ")
      );
      // Prefer a sentence end, but not one so early it leaves a stub.
      const cut = sentence > 60 ? sentence + 1 : head.lastIndexOf(" ");
      if (cut <= 0) break;
      pieces.push(rest.slice(0, cut).trim());
      rest = rest.slice(cut).trim();
    }
    if (rest) pieces.push(rest);
  }
  return pieces.filter(Boolean);
}

function refreshVoices() {
  // localService is the browser stating that a voice synthesises here. Some
  // browsers list network-backed voices alongside the local ones, and those
  // would send the answer away to be read. A check, not a hope - the same
  // posture as verifying a citation rather than trusting it.
  localVoices = (synth ? synth.getVoices() || [] : []).filter(
    (voice) => voice.localService && /^en(-|_|$)/i.test(voice.lang)
  );
  updateSpeechToggle();
}

function updateSpeechToggle() {
  const button = document.getElementById("speak");
  if (!button) return;
  // No local voice means the only way to speak would be to send the text
  // somewhere. Then the feature is simply not offered.
  const usable = Boolean(synth) && localVoices.length > 0;
  button.hidden = !usable;
  if (!usable) {
    speechOn = false;
    return;
  }
  button.setAttribute("aria-pressed", String(speechOn));
  button.title = speechOn
    ? "Answers are read aloud"
    : "Answers are shown, not spoken";
}

function say(payload) {
  if (!speechOn || !synth || !localVoices.length || !payload.text) return;
  const tuning = VOICE_TUNING[payload.speaker_id] || DEFAULT_TUNING;
  const voice = localVoices[tuning.index % localVoices.length];
  for (const chunk of speechChunks(payload.text)) {
    const utterance = new SpeechSynthesisUtterance(chunk);
    utterance.voice = voice;
    utterance.pitch = tuning.pitch;
    utterance.rate = tuning.rate;
    // The platform queues these, so the room speaks in turn rather than at once.
    synth.speak(utterance);
  }
}

function hush() {
  if (synth) synth.cancel();
}

/* ------------------------------------------------------------- listening */

// Speaking to it, rather than typing. The audio goes to this machine's own
// server and no further: /api/listen runs whisper.cpp locally. The browser's
// built-in SpeechRecognition would have been far less code and uploads the
// recording to Apple or Google, which is the one thing this must not do.
//
// The decoding happens HERE, not on the server. Chrome records webm/opus and
// Safari records mp4/aac, and each browser already contains a decoder for the
// format it just chose - so it converts its own recording to the 16 kHz mono
// WAV whisper wants, and the Python side needs no ffmpeg and no codec at all.

const WHISPER_RATE = 16000;

let canListen = false;    // set from /api/corpus; no microphone without a model
let recorder = null;
let recordedChunks = [];

function writeAscii(view, offset, text) {
  for (let i = 0; i < text.length; i++) view.setUint8(offset + i, text.charCodeAt(i));
}

function encodeWav(samples) {
  const buffer = new ArrayBuffer(44 + samples.length * 2);
  const view = new DataView(buffer);
  writeAscii(view, 0, "RIFF");
  view.setUint32(4, 36 + samples.length * 2, true);
  writeAscii(view, 8, "WAVE");
  writeAscii(view, 12, "fmt ");
  view.setUint32(16, 16, true);   // PCM header length
  view.setUint16(20, 1, true);    // PCM
  view.setUint16(22, 1, true);    // mono
  view.setUint32(24, WHISPER_RATE, true);
  view.setUint32(28, WHISPER_RATE * 2, true);
  view.setUint16(32, 2, true);    // block align
  view.setUint16(34, 16, true);   // bits
  writeAscii(view, 36, "data");
  view.setUint32(40, samples.length * 2, true);
  let at = 44;
  for (let i = 0; i < samples.length; i++, at += 2) {
    const clamped = Math.max(-1, Math.min(1, samples[i]));
    view.setInt16(at, clamped < 0 ? clamped * 0x8000 : clamped * 0x7fff, true);
  }
  return new Blob([view], { type: "audio/wav" });
}

// Straight linear interpolation, used only when OfflineAudioContext refuses to
// run at 16 kHz - some Safari versions insist on 44100. Whisper is trained on
// speech recorded far worse than this; the resampling is not the weak link.
function downsample(channel, from) {
  const ratio = from / WHISPER_RATE;
  const out = new Float32Array(Math.floor(channel.length / ratio));
  for (let i = 0; i < out.length; i++) {
    const at = i * ratio;
    const low = Math.floor(at);
    const high = Math.min(low + 1, channel.length - 1);
    out[i] = channel[low] + (channel[high] - channel[low]) * (at - low);
  }
  return out;
}

async function toWav(blob) {
  const bytes = await blob.arrayBuffer();
  const Ctx = window.AudioContext || window.webkitAudioContext;
  const ctx = new Ctx();
  let decoded;
  try {
    decoded = await ctx.decodeAudioData(bytes);
  } finally {
    ctx.close();
  }
  try {
    const frames = Math.max(1, Math.round(decoded.duration * WHISPER_RATE));
    const offline = new OfflineAudioContext(1, frames, WHISPER_RATE);
    const source = offline.createBufferSource();
    source.buffer = decoded;
    source.connect(offline.destination);
    source.start();
    const rendered = await offline.startRendering();
    return encodeWav(rendered.getChannelData(0));
  } catch (error) {
    return encodeWav(downsample(decoded.getChannelData(0), decoded.sampleRate));
  }
}

function setMicState(state) {
  const button = document.getElementById("mic");
  if (!button) return;
  button.hidden = !canListen;
  button.dataset.state = state;
  button.setAttribute("aria-pressed", String(state === "recording"));
  button.title = {
    idle: "Speak your answer",
    recording: "Stop and send",
    working: "Working out what you said",
  }[state] || "Speak your answer";
  button.disabled = state === "working";
}

async function startRecording() {
  // getUserMedia needs a secure context; 127.0.0.1 counts as one, so this
  // works under `make serve` without any certificate.
  let stream;
  try {
    stream = await navigator.mediaDevices.getUserMedia({ audio: true });
  } catch (error) {
    setStatus("The microphone was not allowed.");
    return;
  }
  hush();  // Do not record the answer that is still being read aloud.
  recordedChunks = [];
  recorder = new MediaRecorder(stream);
  recorder.ondataavailable = (event) => {
    if (event.data && event.data.size) recordedChunks.push(event.data);
  };
  recorder.onstop = async () => {
    // Release the microphone as soon as it is no longer wanted; the browser
    // shows a recording indicator for as long as a track is live.
    stream.getTracks().forEach((track) => track.stop());
    await transcribe(new Blob(recordedChunks, { type: recorder.mimeType }));
  };
  recorder.start();
  setMicState("recording");
  setStatus("Listening…");
}

async function transcribe(blob) {
  setMicState("working");
  setStatus("Working out what you said…");
  try {
    const wav = await toWav(blob);
    const response = await fetch("/api/listen", {
      method: "POST",
      headers: { "Content-Type": "audio/wav" },
      body: wav,
    });
    if (!response.ok) {
      const detail = await response.json().catch(() => ({}));
      throw new Error(detail.detail || `server returned ${response.status}`);
    }
    const heard = await response.json();
    const said = (heard.text || "").trim();
    if (!said) {
      setStatus("Nothing was said, or it was too quiet to make out.");
      return;
    }
    // Shown before it is sent, so a mis-hearing is visible rather than
    // mysterious - and Stop is there if it got it wrong.
    input.value = said;
    setStatus("");
    form.requestSubmit();
  } catch (error) {
    setStatus(`Could not transcribe: ${error.message}`);
  } finally {
    setMicState("idle");
  }
}

function toggleRecording() {
  if (recorder && recorder.state === "recording") {
    recorder.stop();
    recorder = null;
    return;
  }
  startRecording();
}

/* ------------------------------------------------------------- rendering */

function renderBody(text, turnId, citations) {
  const byNumber = new Map((citations || []).map((c) => [String(c.n), c]));
  return text
    .split(/\n\s*\n/)
    .filter((p) => p.trim())
    .map((paragraph) => {
      const safe = inlineEmphasis(
        escapeHtml(paragraph.trim()).replace(/\[(\d+)\]/g, (_, n) => {
          const c = byNumber.get(n);
          // The visible label is the number; the accessible name must contain
          // it and also say which passage it opens.
          const name = c
            ? `Show passage ${n}: ${c.reference}, ${c.author}`
            : `Show passage ${n}`;
          return `<button type="button" class="cite" data-turn="${turnId}" data-n="${n}" ` +
                 `aria-label="${escapeHtml(name)}">${n}</button>`;
        })
      );
      return `<p>${safe}</p>`;
    })
    .join("");
}

function clearOpening() {
  const opening = thread.querySelector(".opening");
  if (opening) opening.remove();
  // The starter rail and today's challenge are there to get a first message
  // typed. Once one has - this is the one place every path into a
  // conversation passes through - they have done their job and stop holding
  // a permanent row above the composer.
  startersBlock.hidden = true;
}

function addUserTurn(text) {
  clearOpening();
  const el = document.createElement("div");
  el.className = "turn user";
  el.innerHTML = `<p>${escapeHtml(text)}</p>`;
  thread.appendChild(el);
  scrollToEnd();
  persistConversation();
}

function sourceLines(turnId, citations) {
  return (citations || [])
    .map(
      (c) =>
        `<button type="button" class="source-line" data-turn="${turnId}" data-n="${c.n}">` +
        `[${c.n}] <b>${escapeHtml(c.reference)}</b> — ${escapeHtml(c.author)}, ` +
        `tr. ${escapeHtml(c.translator)} ${c.translation_year}</button>`
    )
    .join("");
}

function addAnswer(payload, kind) {
  const turnId = ++turnCounter;
  const citations = payload.citations || [];
  citationsByTurn.set(turnId, citations);

  const el = document.createElement("div");
  el.className = `turn ${kind}`;

  const parts = [];
  if (payload.speaker && kind !== "counsel") {
    parts.push(`<div class="speaker">${escapeHtml(payload.speaker)}</div>`);
  }
  parts.push(`<div class="body">${renderBody(payload.text, turnId, citations)}</div>`);

  if (!payload.grounded) {
    // Distinguish the two very different reasons an answer is withheld. Saying
    // "citation checking" when the model server is simply unreachable sends the
    // reader to debug the wrong thing.
    const reason =
      payload.withheld_reason === "backend"
        ? "The model could not be reached, so there is no answer to check."
        : "This draft could not be traced back to the passages it was given, so it was withheld.";
    parts.push(`<div class="notice">${escapeHtml(reason)}</div>`);
  }

  if (citations.length) {
    parts.push(`<div class="sources">${sourceLines(turnId, citations)}</div>`);
  }

  el.innerHTML = parts.join("");
  thread.appendChild(el);
  scrollToEnd();

  say(payload);
  if (payload.closed) closeConversation();
  persistConversation();
  return citations.length;
}

// A turn built up as it arrives. Each paragraph has already passed citation
// checking by the time it gets here, so appending is safe: nothing shown will
// need taking back.
function openStreamingTurn(payload) {
  const turnId = ++turnCounter;
  citationsByTurn.set(turnId, []);
  const el = document.createElement("div");
  el.className = "turn counsel streaming";
  el.innerHTML = '<div class="body"></div><div class="sources"></div>';
  thread.appendChild(el);
  return { turnId, el, body: el.querySelector(".body"), sources: el.querySelector(".sources") };
}

function extendStreamingTurn(turn, payload) {
  citationsByTurn.set(turn.turnId, payload.citations || []);
  turn.body.insertAdjacentHTML(
    "beforeend", renderBody(payload.text, turn.turnId, payload.citations)
  );
  turn.sources.innerHTML = sourceLines(turn.turnId, payload.citations || []);
  scrollToEnd();
  say(payload);
}

function closeStreamingTurn(turn, payload) {
  turn.el.classList.remove("streaming");
  if (payload.closed) closeConversation();
  persistConversation();
}

// Errors keep the question, so a failure never costs the user their typing.
function addError(message, question) {
  const el = document.createElement("div");
  el.className = "turn";
  el.innerHTML =
    `<div class="notice">${escapeHtml(message)}</div>` +
    (question
      ? `<div class="sources"><button type="button" class="retry ghost" data-question="${escapeHtml(question)}">Try again</button></div>`
      : "");
  thread.appendChild(el);
  scrollToEnd();
}

/* --------------------------------------------------------------- status */

function setStatus(message, { cancellable = false, elapsedFrom = null } = {}) {
  if (!message) {
    statusRegion.innerHTML = "";
    return;
  }
  statusRegion.innerHTML =
    `<span class="status-text">${escapeHtml(message)}</span>` +
    (elapsedFrom ? `<span class="status-elapsed" id="status-elapsed"></span>` : "") +
    (cancellable ? `<button type="button" class="cancel ghost" id="cancel">Stop</button>` : "");
}

function startElapsed(from) {
  stopElapsed();
  elapsedTimer = setInterval(() => {
    const el = document.getElementById("status-elapsed");
    if (!el) return;
    const seconds = Math.round((Date.now() - from) / 1000);
    // Only worth showing once a wait is long enough to be worth explaining.
    el.textContent = seconds >= 5 ? `${seconds}s` : "";
  }, 1000);
}

function stopElapsed() {
  if (elapsedTimer) clearInterval(elapsedTimer);
  elapsedTimer = null;
}

/* ---------------------------------------------------------------- ending */

// Stoic-bot can end a conversation: when the work is done, or when the texts
// have nothing further and restating that in softer words would be padding.
function closeConversation() {
  if (thread.querySelector(".closed-note")) return;
  closed = true;
  input.disabled = true;
  sendButton.disabled = true;
  input.placeholder = "This conversation has ended";

  const note = document.createElement("div");
  note.className = "closed-note";
  note.innerHTML =
    "<span>Stoic-bot ended the conversation here. The reason is in the last message.</span>" +
    '<button type="button" class="restart ghost" id="restart">Start a new one</button>';
  thread.appendChild(note);
  scrollToEnd();
  // Move focus to the only remaining action, so the state is discoverable
  // without sight and the disabled composer is never a dead end.
  document.getElementById("restart").focus();
  persistConversation();
}

function startOver() {
  hush();
  closed = false;
  challenge = null;
  history = [];
  citationsByTurn.clear();
  turnCounter = 0;
  thread.innerHTML =
    '<div class="opening"><p>Bring a situation, a decision, or a concept you ' +
    "want taken apart.</p></div>";
  input.disabled = false;
  sendButton.disabled = false;
  input.placeholder = "What are you working through?";
  startersBlock.hidden = false;
  setStatus("");
  clearPersistedConversation();
  input.focus();
}

/* ---------------------------------------------------------------- drawer */

// The same panel a citation opens, reused for the corpus breakdown: only one
// is ever open at a time, and building a second dialog just to hold a few
// paragraphs of meta text would be a component for a component's sake.
function openAbout() {
  if (!corpusInfo) return;
  const works = corpusInfo.works
    .map((w) => `${escapeHtml(w.title)} (${w.passages})`)
    .join(" · ");
  const versionLine = corpusInfo.version
    ? `<p>Stoic-bot ${escapeHtml(corpusInfo.version)}</p>`
    : "";
  drawerBody.innerHTML =
    `<h2 id="drawer-title">About this corpus</h2>` +
    `<div class="about-lines">` +
    `<p>Every claim traced to a passage you can open.</p>` +
    `<p>Grounded in ${corpusInfo.total} passages — ${works}. Public-domain translations.</p>` +
    `<p>Answering with <b>${escapeHtml(corpusInfo.backend || corpusInfo.model || "unknown model")}</b>. ` +
    `Every citation is checked against the source before you see it — that a passage says ` +
    `what it is quoted as saying, not that it fits your situation.</p>` +
    versionLine +
    `</div>`;
  drawer.showModal();
}

async function openCitation(turnId, n) {
  const citations = citationsByTurn.get(Number(turnId)) || [];
  const citation = citations.find((c) => String(c.n) === String(n));
  if (!citation) return;

  drawerBody.innerHTML =
    `<h2 id="drawer-title">${escapeHtml(citation.reference)}</h2>` +
    `<div class="attrib">${escapeHtml(citation.author)} · translated by ` +
    `${escapeHtml(citation.translator)}, ${citation.translation_year} · public domain</div>` +
    `<p class="drawer-note" id="drawer-note">Loading the surrounding section…</p>` +
    `<blockquote class="quoted">${escapeHtml(citation.text)}</blockquote>` +
    `<p class="drawer-source"><a href="${encodeURI(citation.source_url)}" target="_blank" rel="noopener">` +
    `Open the source text &#8599;</a></p>`;

  // showModal() gives focus containment, an inert background, Escape-to-close
  // and focus restoration without scripting any of them.
  drawer.showModal();

  // Two independent enhancements over the quote already shown above: the
  // fuller surrounding section, and a plain-English reading aid. Neither
  // blocks the other, and neither blocks the drawer opening with the
  // already-verified quote.
  loadContext(citation);
  loadGloss(citation);
}

async function loadContext(citation) {
  const note = () => document.getElementById("drawer-note");
  try {
    const response = await fetch(`/api/context/${encodeURIComponent(citation.id)}`);
    if (!response.ok) throw new Error(String(response.status));
    const context = await response.json();
    if (context.text && context.text.length > citation.text.length + 40) {
      const marker = escapeHtml(citation.text);
      const full = escapeHtml(context.text).replace(
        marker,
        `<span class="quoted">${marker}</span>`
      );
      const quote = drawerBody.querySelector("blockquote");
      if (quote) quote.outerHTML = `<blockquote>${full}</blockquote>`;
      if (note()) note().remove();
    } else if (note()) {
      note().remove();
    }
  } catch (_) {
    // Previously swallowed: the reader was shown an excerpt with no indication
    // that the rest had failed to load.
    if (note()) {
      note().textContent =
        "The surrounding section could not be loaded. The cited passage is shown in full below.";
    }
  }
}

async function loadGloss(citation) {
  // Best-effort and silent on failure: this is a reading aid on top of an
  // already-verified quote, not a claim with a guarantee behind it. No gloss
  // is not an error - the model may be slow, unreachable, or every attempt
  // may have drifted into interpretation, and none of that is the reader's
  // problem to see.
  try {
    const response = await fetch(`/api/gloss/${encodeURIComponent(citation.id)}`);
    if (!response.ok) return;
    const { gloss } = await response.json();
    if (!gloss) return;
    const source = drawerBody.querySelector(".drawer-source");
    if (source) {
      source.insertAdjacentHTML(
        "beforebegin",
        `<p class="gloss"><b>In plain English</b> — ${escapeHtml(gloss)}</p>`
      );
    }
  } catch (_) {
    // Silent, per the note above.
  }
}

/* ------------------------------------------------------------------- ask */

/* A challenge is the Stoics opening, rather than answering. It is entered from
   the rail — where "I have nothing to bring" already lives — and the composer
   then answers the challenge until it is let go. */
async function startChallenge() {
  hush();
  if (busy || closed) return;
  busy = true;
  const generation = ++statusGeneration;
  sendButton.disabled = true;
  challengeButton.disabled = true;
  clearOpening();
  const started = Date.now();
  inFlight = new AbortController();
  setStatus("Choosing today's challenge", { cancellable: true, elapsedFrom: started });
  startElapsed(started);

  try {
    const response = await fetch("/api/challenge", { signal: inFlight.signal });
    if (!response.ok || !response.body) throw new Error(`server returned ${response.status}`);
    await readEvents(response, (event) => {
      if (event.type !== "voice") return;
      addAnswer(event, "challenge");
      if (event.grounded) {
        challenge = { text: event.text, form_id: event.form_id, theme: event.theme, presses: 0 };
        history.push({ role: "assistant", content: event.text.trim() });
        history = history.slice(-8);
        input.placeholder = "Your answer";
        setStatus("Answer in your own words. It does not have to be flattering.");
      }
    });
  } catch (error) {
    setStatus("");
    if (error.name !== "AbortError") {
      addError(`Could not reach the server: ${error.message}`);
    }
  } finally {
    stopElapsed();
    inFlight = null;
    busy = false;
    challengeButton.disabled = false;
    if (!closed) { sendButton.disabled = false; input.focus(); }
    setTimeout(() => {
      if (!busy && generation === statusGeneration && !challenge) setStatus("");
    }, 6000);
  }
}

async function answerChallenge(reply) {
  hush();
  if (busy || closed) return;
  busy = true;
  const generation = ++statusGeneration;
  sendButton.disabled = true;
  addUserTurn(reply);
  const started = Date.now();
  inFlight = new AbortController();
  setStatus("Reading your answer", { cancellable: true, elapsedFrom: started });
  startElapsed(started);

  try {
    const response = await fetch("/api/challenge/reply", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        challenge: challenge.text,
        answer: reply,
        form_id: challenge.form_id,
        theme: challenge.theme,
        press_count: challenge.presses,
        // Send the exchange so far, so a reply can refer to what was just
        // said. Without it the model has no record of the conversation.
        history,
      }),
      signal: inFlight.signal,
    });
    if (!response.ok || !response.body) throw new Error(`server returned ${response.status}`);
    await readEvents(response, (event) => {
      if (event.type !== "voice") return;
      addAnswer(event, "challenge");
      history.push({ role: "user", content: reply });
      if (event.text) history.push({ role: "assistant", content: event.text.trim() });
      history = history.slice(-8);
      if (event.clarified) {
        // They asked what the challenge meant. It is still unanswered, and
        // asking costs nothing: the press budget is untouched and the
        // composer stays on the challenge.
        setStatus("Still your challenge to answer.");
      } else if (event.pressed) {
        challenge.presses += 1;
        setStatus("Try again with something more specific.");
      } else {
        // The challenge is done. The composer goes back to ordinary questions.
        challenge = null;
        input.placeholder = "What are you working through?";
        setStatus("");
      }
    });
  } catch (error) {
    setStatus("");
    if (error.name !== "AbortError") {
      addError(`Could not reach the server: ${error.message}`, reply);
    }
  } finally {
    stopElapsed();
    inFlight = null;
    busy = false;
    if (!closed) { sendButton.disabled = false; input.focus(); }
    setTimeout(() => {
      if (!busy && generation === statusGeneration && !challenge) setStatus("");
    }, 6000);
  }
}

/* Shared SSE reader: both endpoints emit the same event shape. */
async function readEvents(response, onEvent) {
  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  while (true) {
    const { done, value } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });
    let boundary;
    while ((boundary = buffer.indexOf("\n\n")) !== -1) {
      const chunk = buffer.slice(0, boundary).trim();
      buffer = buffer.slice(boundary + 2);
      if (!chunk.startsWith("data:")) continue;
      onEvent(JSON.parse(chunk.slice(5).trim()));
    }
  }
}

async function ask(question) {
  if (busy || closed) return;
  hush();
  busy = true;
  const generation = ++statusGeneration;
  sendButton.disabled = true;
  addUserTurn(question);

  const mode = currentMode();
  const started = Date.now();
  inFlight = new AbortController();
  setStatus(mode === "council" ? "Convening the room" : "Searching the texts",
            { cancellable: true, elapsedFrom: started });
  startElapsed(started);

  let answered = "";
  try {
    const response = await fetch("/api/ask", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ question, mode, history }),
      signal: inFlight.signal,
    });
    if (!response.ok || !response.body) throw new Error(`server returned ${response.status}`);

    let voices = 0;
    let growing = null;   // the turn currently being written into, if any
    await readEvents(response, (event) => {
      if (event.type === "status") {
        setStatus(event.message, { cancellable: true, elapsedFrom: started });
      } else if (event.type === "paragraph") {
        // Verified already, so it can be shown and spoken now rather than
        // held until the rest of the answer exists.
        clearOpening();
        if (!growing) growing = openStreamingTurn(event);
        extendStreamingTurn(growing, event);
        answered += `${event.text}\n\n`;
        setStatus("Answering…", { cancellable: true, elapsedFrom: started });
      } else if (event.type === "answered") {
        voices += 1;
        if (growing) closeStreamingTurn(growing, event);
        growing = null;
        const count = (event.citations || []).length;
        setStatus(
          `Answer ready${count ? `, ${count} citation${count === 1 ? "" : "s"}.` : "."}`
        );
      } else if (event.type === "voice") {
        voices += 1;
        const count = addAnswer(event, event.speaker_id === "counsel" ? "counsel" : "voice");
        answered += `${event.speaker}: ${event.text}\n\n`;
        // Say what landed, not the whole answer; the thread is no longer a
        // live region, so this is the announcement.
        setStatus(
          mode === "council"
            ? `${event.speaker} has answered. Waiting for the others…`
            : `Answer ready${count ? `, ${count} citation${count === 1 ? "" : "s"}` : ""}.`,
          { cancellable: mode === "council", elapsedFrom: started }
        );
      } else if (event.type === "synthesis") {
        addAnswer(event, "synthesis");
      } else if (event.type === "error") {
        addError(event.message, question);
      }
    });
    // Counsel already set "Answer ready…" as each voice landed; only the room
    // needs a closing line.
    if (mode === "council" && voices) setStatus("The room has finished.");
    else if (!voices) setStatus("");
  } catch (error) {
    if (error.name === "AbortError") {
      setStatus("Stopped.");
      addError("Stopped before an answer was ready.", question);
    } else {
      setStatus("");
      addError(`Could not reach the server: ${error.message}`, question);
    }
  } finally {
    stopElapsed();
    inFlight = null;
    busy = false;
    if (!closed) {
      sendButton.disabled = false;
      input.focus();
    }
    if (answered) {
      history.push({ role: "user", content: question });
      history.push({ role: "assistant", content: answered.trim() });
      history = history.slice(-8);
    }
    // Clear a transient status shortly after the turn settles.
    setTimeout(() => {
      if (!busy && generation === statusGeneration) setStatus("");
    }, 4000);
  }
}

/* ---------------------------------------------------------------- events */

// Asking for the challenge in words, rather than tapping the button, should
// work. Deliberately narrow — it must name the challenge, so "what would today
// look like if I took your challenge seriously?" stays an ordinary question.
const ASKS_FOR_CHALLENGE =
  /^(?:can i (?:have|get)|give me|show me|let'?s (?:do|have|try)|i(?:'| a)?m ready for|start|begin)?\s*(?:the\s+|my\s+)?(?:today'?s?\s+)?challenge\b|^challenge(?:\s+me)?[.!?]*$|^what'?s? (?:the\s+)?(?:today'?s?\s+)?challenge\b/i;

form.addEventListener("submit", (event) => {
  event.preventDefault();
  const question = input.value.trim();
  if (!question) return;
  input.value = "";
  input.style.height = "auto";
  if (challenge) answerChallenge(question);
  else if (ASKS_FOR_CHALLENGE.test(question)) startChallenge();
  else ask(question);
});

input.addEventListener("input", () => {
  input.style.height = "auto";
  input.style.height = `${Math.min(input.scrollHeight, 190)}px`;
});

input.addEventListener("keydown", (event) => {
  if (event.key === "Enter" && !event.shiftKey) {
    event.preventDefault();
    form.requestSubmit();
  }
});

document.addEventListener("click", (event) => {
  if (event.target.closest("#cancel")) {
    if (inFlight) inFlight.abort();
    hush();
    return;
  }
  if (event.target.closest(".restart") || event.target.closest("#new-chat")) {
    startOver();
    return;
  }
  const retry = event.target.closest(".retry");
  if (retry) {
    ask(retry.dataset.question);
    return;
  }
  if (event.target.closest("#challenge-start")) {
    startChallenge();
    return;
  }
  if (event.target.closest("#corpus-summary")) {
    openAbout();
    return;
  }
  const starter = event.target.closest(".starter");
  if (starter) {
    challenge = null;
    input.placeholder = "What are you working through?";
    // The rail stays live after Stoic-bot leaves; tapping one begins again
    // rather than doing nothing.
    if (closed) startOver();
    input.value = starter.textContent.trim();
    form.requestSubmit();
    return;
  }
  const cite = event.target.closest(".cite, .source-line");
  if (cite) openCitation(cite.dataset.turn, cite.dataset.n);
});

document.getElementById("mic").addEventListener("click", toggleRecording);

document.getElementById("speak").addEventListener("click", () => {
  speechOn = !speechOn;
  if (!speechOn) hush();
  try {
    localStorage.setItem(SPEECH_KEY, speechOn ? "on" : "off");
  } catch (error) {
    // Nothing to do: the choice simply will not survive a reload.
  }
  updateSpeechToggle();
});

document.getElementById("drawer-close").addEventListener("click", () => drawer.close());

/* --------------------------------------------------------------- startup */

renderStarters();
restoreConversation();

refreshVoices();
if (synth) synth.addEventListener("voiceschanged", refreshVoices);

fetch("/api/corpus")
  .then((r) => r.json())
  .then((info) => {
    const footer = document.getElementById("corpus-summary").parentElement;
    if (info.error) {
      footer.innerHTML = `<span class="bad">${escapeHtml(info.error)}</span>`;
      return;
    }
    canListen = Boolean(info.listening);
    setMicState("idle");
    // Kept for the About panel (openAbout()) - nothing built from this is
    // shown until the icon above is actually pressed.
    corpusInfo = info;
    const model = info.backend || info.model || "unknown model";
    const version = info.version ? ` · v${info.version}` : "";
    document.getElementById("corpus-summary").setAttribute(
      "aria-label", `About this corpus: ${info.total} passages, answering with ${model}${version}`
    );
  })
  .catch(() => {
    document.getElementById("corpus-summary").parentElement.innerHTML =
      '<span class="bad">Could not read the corpus status.</span>';
  });
