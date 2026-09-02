"use strict";

const thread = document.getElementById("thread");
const form = document.getElementById("composer");
const input = document.getElementById("input");
const sendButton = document.getElementById("send");
const drawer = document.getElementById("drawer");
const drawerBody = document.getElementById("drawer-body");
const statusRegion = document.getElementById("status-region");
const challengeButton = document.getElementById("challenge-start");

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

// Openings that map onto themes the corpus actually covers well. They stay
// available for the whole conversation, not just the empty state.
const STARTER_POOL = [
  "My co-founder took credit for my work in front of the board.",
  "I keep postponing a conversation I know I need to have.",
  'What did the Stoics actually mean by "indifferents"?',
  "I'm anxious about a decision I can't take back.",
  "Someone I trusted let me down and I can't let it go.",
  "I'm making good money and it feels pointless.",
  "How do I stop replaying an argument at 2am?",
  "I'm grieving and everyone expects me to be over it.",
  "My work keeps getting judged by people who don't understand it.",
  "How much should I care what my family thinks of my choices?",
  "I want something badly and I'm not sure I should.",
  "Everything feels urgent and I get nothing important done.",
];

const STARTERS_SHOWN = 4;
let starterOffset = 0;

function renderStarters() {
  const rail = document.getElementById("starter-rail");
  const picks = [];
  for (let i = 0; i < STARTERS_SHOWN; i++) {
    picks.push(STARTER_POOL[(starterOffset + i) % STARTER_POOL.length]);
  }
  rail.innerHTML = picks
    .map((text) => `<button type="button" class="starter">${escapeHtml(text)}</button>`)
    .join("");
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
}

function addUserTurn(text) {
  clearOpening();
  const el = document.createElement("div");
  el.className = "turn user";
  el.innerHTML = `<p>${escapeHtml(text)}</p>`;
  thread.appendChild(el);
  scrollToEnd();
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
    const lines = citations
      .map(
        (c) =>
          `<button type="button" class="source-line" data-turn="${turnId}" data-n="${c.n}">` +
          `[${c.n}] <b>${escapeHtml(c.reference)}</b> — ${escapeHtml(c.author)}, ` +
          `tr. ${escapeHtml(c.translator)} ${c.translation_year}</button>`
      )
      .join("");
    parts.push(`<div class="sources">${lines}</div>`);
  }

  el.innerHTML = parts.join("");
  thread.appendChild(el);
  scrollToEnd();

  if (payload.closed) closeConversation();
  return citations.length;
}

// Errors keep the question, so a failure never costs the user their typing.
function addError(message, question) {
  const el = document.createElement("div");
  el.className = "turn";
  el.innerHTML =
    `<div class="notice">${escapeHtml(message)}</div>` +
    (question
      ? `<div class="sources"><button type="button" class="retry" data-question="${escapeHtml(question)}">Try again</button></div>`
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
    (cancellable ? `<button type="button" class="cancel" id="cancel">Stop</button>` : "");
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
    '<button type="button" class="restart" id="restart">Start a new one</button>';
  thread.appendChild(note);
  scrollToEnd();
  // Move focus to the only remaining action, so the state is discoverable
  // without sight and the disabled composer is never a dead end.
  document.getElementById("restart").focus();
}

function startOver() {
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
  setStatus("");
  input.focus();
}

/* ---------------------------------------------------------------- drawer */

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
    `<p><a href="${encodeURI(citation.source_url)}" target="_blank" rel="noopener">` +
    `Open the source text &#8599;</a></p>`;

  // showModal() gives focus containment, an inert background, Escape-to-close
  // and focus restoration without scripting any of them.
  drawer.showModal();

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

/* ------------------------------------------------------------------- ask */

/* A challenge is the Stoics opening, rather than answering. It is entered from
   the rail — where "I have nothing to bring" already lives — and the composer
   then answers the challenge until it is let go. */
async function startChallenge() {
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
    await readEvents(response, (event) => {
      if (event.type === "status") {
        setStatus(event.message, { cancellable: true, elapsedFrom: started });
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
    return;
  }
  if (event.target.closest(".restart")) {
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

document.getElementById("shuffle").addEventListener("click", () => {
  starterOffset = (starterOffset + STARTERS_SHOWN) % STARTER_POOL.length;
  renderStarters();
});

document.getElementById("drawer-close").addEventListener("click", () => drawer.close());

/* --------------------------------------------------------------- startup */

renderStarters();

fetch("/api/corpus")
  .then((r) => r.json())
  .then((info) => {
    const footer = document.getElementById("corpus");
    if (info.error) {
      footer.innerHTML = `<span class="bad">${escapeHtml(info.error)}</span>`;
      return;
    }
    const works = info.works
      .map((w) => `${escapeHtml(w.title)} (${w.passages})`)
      .join(" · ");
    footer.innerHTML =
      `Grounded in ${info.total} passages — ${works}. Public-domain translations.` +
      `<br>Answering with <b>${escapeHtml(info.backend || info.model || "unknown model")}</b>. ` +
      `Every citation is checked against the source before you see it — that a passage ` +
      `says what it is quoted as saying, not that it fits your situation.`;
  })
  .catch(() => {
    document.getElementById("corpus").innerHTML =
      '<span class="bad">Could not read the corpus status.</span>';
  });
