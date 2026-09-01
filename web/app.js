const thread = document.getElementById("thread");
const form = document.getElementById("composer");
const input = document.getElementById("input");
const sendButton = document.getElementById("send");
const drawer = document.getElementById("drawer");
const drawerBody = document.getElementById("drawer-body");
const scrim = document.getElementById("scrim");

let mode = "counsel";
let history = [];
let busy = false;
let closed = false;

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

function renderBody(text, turnId) {
  return text
    .split(/\n\s*\n/)
    .filter((p) => p.trim())
    .map((paragraph) => {
      const safe = inlineEmphasis(
        escapeHtml(paragraph.trim()).replace(
          /\[(\d+)\]/g,
          (_, n) =>
            `<button class="cite" data-turn="${turnId}" data-n="${n}" ` +
            `title="Show the passage">${n}</button>`
        )
      );
      return `<p>${safe}</p>`;
    })
    .join("");
}

function scrollToEnd() {
  window.scrollTo({ top: document.body.scrollHeight, behavior: "smooth" });
}

function clearOpening() {
  // Only the empty-state invitation goes; the starter rail below the composer
  // is deliberately permanent.
  const opening = thread.querySelector(".opening");
  if (opening) opening.remove();
}

/* ------------------------------------------------------------- starters */

// Openings that map onto themes the corpus actually covers well. They stay
// available for the whole conversation, not just the empty state — picking the
// next thread to pull is often the hardest part of thinking something through.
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
    .map((text) => `<button class="starter">${escapeHtml(text)}</button>`)
    .join("");
}

/* ------------------------------------------------------------- rendering */

function addUserTurn(text) {
  clearOpening();
  const el = document.createElement("div");
  el.className = "turn user";
  el.innerHTML = `<p>${escapeHtml(text)}</p>`;
  thread.appendChild(el);
  scrollToEnd();
}

function addStatus(message) {
  const el = document.createElement("div");
  el.className = "status";
  el.textContent = message;
  thread.appendChild(el);
  scrollToEnd();
  return el;
}

function addAnswer(payload, kind) {
  const turnId = ++turnCounter;
  citationsByTurn.set(turnId, payload.citations || []);

  const el = document.createElement("div");
  el.className = `turn ${kind}`;

  const parts = [];
  if (payload.speaker && kind !== "counsel") {
    parts.push(`<div class="speaker">${escapeHtml(payload.speaker)}</div>`);
  }
  parts.push(`<div class="body">${renderBody(payload.text, turnId)}</div>`);

  if (!payload.grounded) {
    parts.push(
      `<div class="notice">This answer did not pass citation checking, so it was withheld.</div>`
    );
  }

  const citations = payload.citations || [];
  if (citations.length) {
    const lines = citations
      .map(
        (c) =>
          `<button class="source-line" data-turn="${turnId}" data-n="${c.n}">` +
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
}

/* Stoic-bot can end a conversation: when the work is done, or when the texts
   have nothing further and restating that in softer words would just be
   padding. Ending it is a real stop, not a prompt to keep typing — but it is
   always one tap to begin again. */
function closeConversation() {
  if (thread.querySelector(".closed-note")) return;
  closed = true;
  input.disabled = true;
  sendButton.disabled = true;
  input.placeholder = "This conversation has ended";

  const note = document.createElement("div");
  note.className = "closed-note";
  note.innerHTML =
    "<span>Stoic-bot has left the conversation.</span>" +
    '<button class="restart" id="restart">Start a new one</button>';
  thread.appendChild(note);
  scrollToEnd();
}

function startOver() {
  closed = false;
  history = [];
  citationsByTurn.clear();
  turnCounter = 0;
  thread.innerHTML =
    '<div class="opening"><p>Bring a situation, a decision, or a concept you ' +
    "want taken apart.</p></div>";
  input.disabled = false;
  sendButton.disabled = false;
  input.placeholder = "What are you working through?";
  input.focus();
}

function addError(message) {
  const el = document.createElement("div");
  el.className = "turn";
  el.innerHTML = `<div class="notice">${escapeHtml(message)}</div>`;
  thread.appendChild(el);
  scrollToEnd();
}

/* ---------------------------------------------------------------- drawer */

async function openCitation(turnId, n) {
  const citations = citationsByTurn.get(Number(turnId)) || [];
  const citation = citations.find((c) => String(c.n) === String(n));
  if (!citation) return;

  drawerBody.innerHTML =
    `<h2>${escapeHtml(citation.reference)}</h2>` +
    `<div class="attrib">${escapeHtml(citation.author)} · translated by ` +
    `${escapeHtml(citation.translator)}, ${citation.translation_year} · public domain</div>` +
    `<blockquote class="quoted">${escapeHtml(citation.text)}</blockquote>` +
    `<p><a href="${citation.source_url}" target="_blank" rel="noopener">` +
    `Open the source text &#8599;</a></p>`;
  drawer.hidden = false;
  scrim.hidden = false;

  // Pull the rest of the surrounding section so the quote can be read in place.
  try {
    const response = await fetch(`/api/context/${encodeURIComponent(citation.id)}`);
    if (!response.ok) return;
    const context = await response.json();
    if (context.text && context.text.length > citation.text.length + 40) {
      const marker = escapeHtml(citation.text);
      const full = escapeHtml(context.text).replace(
        marker,
        `<span class="quoted">${marker}</span>`
      );
      drawerBody.querySelector("blockquote").outerHTML = `<blockquote>${full}</blockquote>`;
    }
  } catch (_) {
    /* the excerpt is already shown; context is a bonus */
  }
}

function closeDrawer() {
  drawer.hidden = true;
  scrim.hidden = true;
}

/* ------------------------------------------------------------------- ask */

async function ask(question) {
  if (busy || closed) return;
  busy = true;
  sendButton.disabled = true;
  addUserTurn(question);

  const status = addStatus(mode === "council" ? "Convening the room" : "Searching the texts");

  try {
    const response = await fetch("/api/ask", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ question, mode, history }),
    });
    if (!response.ok || !response.body) throw new Error(`server returned ${response.status}`);

    const reader = response.body.getReader();
    const decoder = new TextDecoder();
    let buffer = "";
    let answered = "";

    while (true) {
      const { done, value } = await reader.read();
      if (done) break;
      buffer += decoder.decode(value, { stream: true });

      let boundary;
      while ((boundary = buffer.indexOf("\n\n")) !== -1) {
        const chunk = buffer.slice(0, boundary).trim();
        buffer = buffer.slice(boundary + 2);
        if (!chunk.startsWith("data:")) continue;

        const event = JSON.parse(chunk.slice(5).trim());
        if (event.type === "status") {
          status.textContent = event.message;
        } else if (event.type === "voice") {
          status.remove();
          addAnswer(event, event.speaker_id === "counsel" ? "counsel" : "voice");
          answered += `${event.speaker}: ${event.text}\n\n`;
        } else if (event.type === "synthesis") {
          addAnswer(event, "synthesis");
        } else if (event.type === "error") {
          status.remove();
          addError(event.message);
        }
      }
    }
    status.remove();

    if (answered) {
      history.push({ role: "user", content: question });
      history.push({ role: "assistant", content: answered.trim() });
      history = history.slice(-8);
    }
  } catch (error) {
    status.remove();
    addError(`Could not reach the server: ${error.message}`);
  } finally {
    busy = false;
    if (!closed) {
      sendButton.disabled = false;
      input.focus();
    }
  }
}

/* ---------------------------------------------------------------- events */

form.addEventListener("submit", (event) => {
  event.preventDefault();
  const question = input.value.trim();
  if (!question) return;
  input.value = "";
  input.style.height = "auto";
  ask(question);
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

document.querySelectorAll(".mode").forEach((button) => {
  button.addEventListener("click", () => {
    document.querySelectorAll(".mode").forEach((b) => {
      b.classList.remove("is-active");
      b.setAttribute("aria-checked", "false");
    });
    button.classList.add("is-active");
    button.setAttribute("aria-checked", "true");
    mode = button.dataset.mode;
  });
});

document.addEventListener("click", (event) => {
  const starter = event.target.closest(".starter");
  if (starter) {
    // The rail stays live after Stoic-bot leaves; tapping one begins again
    // rather than doing nothing.
    if (closed) startOver();
    input.value = starter.textContent.trim();
    form.requestSubmit();
    return;
  }
  if (event.target.closest(".restart")) {
    startOver();
    return;
  }
  const cite = event.target.closest(".cite, .source-line");
  if (cite) openCitation(cite.dataset.turn, cite.dataset.n);
});

document.getElementById("drawer-close").addEventListener("click", closeDrawer);
scrim.addEventListener("click", closeDrawer);
document.addEventListener("keydown", (e) => {
  if (e.key === "Escape") closeDrawer();
});

/* --------------------------------------------------------------- startup */

renderStarters();
document.getElementById("shuffle").addEventListener("click", () => {
  starterOffset = (starterOffset + STARTERS_SHOWN) % STARTER_POOL.length;
  renderStarters();
});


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
      `<br>Answering with <b>${escapeHtml(info.backend || info.model || "unknown model")}</b>, ` +
      `every citation verified against the corpus before you see it.`;
  })
  .catch(() => {});
