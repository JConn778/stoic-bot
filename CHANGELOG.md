# Changelog

Every notable change, newest first. The version lives in `stoic/__init__.py`
and is shown in the app itself — the web footer and `stoic corpus` — so "which
version am I running" has an answer that does not depend on which folder
happens to be open.

## [1.4.0] — 2026-09-10

- **A password, for the first time this can be reached by more than one
  person's own keyboard.** The app has never had any login: it assumed
  exactly one trusted person, on one machine, reachable only by them. That
  stopped being automatically true the moment `STOIC_HOST` is set to
  something other than `127.0.0.1` - a phone on the same WiFi, or a host
  this gets deployed to. `STOIC_PASSWORD`, unset by default, changes
  nothing; set it and every request (the page, its static assets, the API)
  is gated behind HTTP Basic auth - the browser's own credential prompt,
  not a page built for this. Only the password is checked, never the
  username.

## [1.3.1] — 2026-09-10

- **Fixed: the avatar didn't fill its circle.** The photo cropped in 1.3.0
  carried a white ring around it from the source mockup, which showed as a
  visible gap once the circular mask was applied. Re-cropped to the actual
  photo content instead of the padded square around it.

## [1.3.0] — 2026-09-10

- **A designed header, and a conversation that survives a reload.** Built
  against a layout supplied directly: a wordmark in place of the plain
  heading, a new-conversation control, and a personal avatar, replacing the
  text masthead.
  - The wordmark is now an image (`web/logo.png`), inverted automatically in
    dark mode rather than shipped as two assets.
  - A `+` in the top-left corner starts a new conversation from anywhere,
    not only once one has ended - it does what the existing restart button
    already did, just always available rather than gated behind a closed
    conversation.
  - The current conversation is now kept in the browser's own storage and
    restored on reload - not a history of past conversations, just the one
    you were in the middle of. There is still no account behind any of
    this: one person, one device, nothing sent anywhere. `+` clears it and
    starts clean.
  - The tagline that used to sit permanently under the old heading
    ("Every claim traced to a passage you can open.") moved into the About
    panel rather than being dropped - it is still the first thing said
    there.

## [1.2.1] — 2026-09-10

- **The corpus footer is now an icon, not a line.** Feedback on 1.2.0's
  single-line footer ("2,382 passages · Claude · v1.2.1"): a shorter line of
  permanent text is still permanent text. It is now a plain "ⓘ" glyph with
  no visible label at rest; the full breakdown opens in the same drawer as
  before, and the one thing still shown without being asked for is a genuine
  problem - the corpus failing to load.

## [1.2.0] — 2026-09-10

- **A quieter interface.** Reported directly: the app read as generated
  rather than designed, and too much stayed on screen whether or not it was
  needed for what you were doing right now. Researched what actually
  distinguishes a considered interface from a generic one (2026 write-ups on
  "AI design slop" and on progressive disclosure converge on the same two
  things: uniform bordered-pill treatment on every control regardless of its
  importance, and permanent chrome that never recedes once its moment has
  passed), then applied both findings here rather than to a mockup.
  - The corpus footer — a permanent paragraph of per-work counts, the model
    name, and the citation-checking explanation, shown on every screen
    whether you asked or not — is now one line at rest ("2,382 passages ·
    Claude · v1.2.0"), with the full breakdown a tap away in the same drawer
    a citation already opens. Nothing is gone; it just stopped competing
    with the conversation for space.
  - The starter-prompt rail and today's-challenge card, previously sticky
    above the composer for the whole session, now recede the moment a first
    message is sent — they exist to get a conversation started, not to keep
    occupying the screen once it has.
  - The mode selector dropped its permanently-shown subtitle ("One voice,
    the whole corpus" / "Each philosopher, their own works only") in favor
    of a compact single-line control; the fuller wording survives as a
    hover tooltip and for screen readers, so nothing is actually lost.
  - Every secondary control — the starter chips, mic, read-aloud toggle,
    restart, cancel, retry — moved off the bordered-pill treatment applied
    to all of them uniformly and onto a single quieter "ghost" style, so
    the one filled accent button (Ask) is once again the only thing that
    visually asks for a click by default. `today's challenge` is quiet at
    rest rather than pre-highlighted, since it is one option to consider,
    not one already chosen.
  - A small, explicit type scale replaces a dozen ad hoc font sizes.

## [1.1.2] — 2026-09-10

- **Fixed: replies could talk about the person instead of to them.** Reported
  from real use: a reply to the day's challenge referred to the person in the
  third person, as though summarising the exchange for someone else in the
  room, rather than speaking to them directly. `MODERN_VOICE` — the shared
  voice guidance behind every generating prompt — never actually said to
  address the person as "you"; it now does, explicitly. Separately, the
  challenge-reply and challenge-clarify prompts handed the model a data block
  labeled "Their answer:" / "What they asked about it:" immediately before it
  had to speak, which primed the same third-person framing right at the point
  of generation. Both are now phrased without a third-person pronoun for the
  person being addressed.

## [1.1.1] — 2026-09-10

- **Fixed: a challenge reply could fail citation checking even when grounded.**
  Reported from real use: answering the day's challenge with a long, specific
  answer sometimes came back with a generic "I drafted an answer twice and it
  failed my own citation check both times... Try narrowing the question."
  Two things were wrong. First, the reply's retrieval folded the person's own
  words into the search query to find anything relevant to say back — but
  that can rank a different passage to the top than the challenge itself was
  grounded in, so a citation to the passage just shown a turn ago was
  rejected as not given this turn. Retrieval for a reply now keeps both the
  challenge's own grounding and whatever the reply itself surfaces, instead
  of letting one silently replace the other. Second, that generic message
  was wrong for this context regardless: it tells the person to narrow their
  *question*, but they answered a challenge, not asked one, and the wording
  read as though their own answer had failed. Posing a challenge and replying
  to an answer now each get their own message, and the reply-failure message
  is explicit that it is the reply that failed, not the answer, which stands
  as given.
- **Today's challenge is now its own row**, not one more chip in the
  starter-prompt rail. A challenge is posed by the room and presses for a
  real answer — a different kind of thing from a suggested question to ask —
  so it now reads that way: full width, its own border, a two-line label.

## [1.1.0] — 2026-09-10

- **"In plain English."** Opening a citation now offers a plain-language
  restatement of that passage alongside the original 1634/1877/1889
  translation, for getting past "thou" and inverted clauses to the idea
  underneath. It is a reading aid, not a second citation: it restates what the
  passage says and stops there — never what it means for you, which stays
  yours to work out. A restatement that drifts into advice or a modern
  example is withheld rather than shown, the same posture the rest of this
  app takes toward anything it cannot stand behind.

## [1.0.0] — 2026-09-09

First version ever assigned. The number had sat at `0.1.0`, unread and
unchanged, through every prior release; this marks the point where the app is
a complete tool in daily use rather than a work in progress, and where the
version starts actually meaning something.

What is in it as of this release:

- **Grounded counsel and council modes.** Every claim about Stoic thought is
  traced to a passage, verified against the corpus and quoted verbatim before
  it reaches you — the core guarantee, unchanged since the beginning.
- **The daily challenge.** The Stoics posing a question rather than waiting to
  be asked, drawn from a rotation that spreads its themes evenly and steps
  over anything already worked through recently.
- **The practice journal.** What was asked and answered, kept outside the
  project folder so an update cannot delete it — and now read back, not only
  recorded: a conversation about something raised before recalls what was said
  then, matched by theme rather than by wording.
- **Voice, in both directions.** Answers can be read aloud and read only what
  was verified; you can answer by speaking, transcribed entirely on your own
  machine. Neither costs anything or sends anything anywhere.
- **Answers arrive as they are written**, a paragraph at a time, the moment
  each one clears citation checking — rather than waiting for the whole
  answer, which on a local model was ten or fifteen seconds of silence.
- **Seneca's Dialogues.** Twelve works in Aubrey Stewart's translation, so the
  room now has three voices instead of two.
