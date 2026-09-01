# Design Research and Pattern Selection Report

Engagement PPD-001 · baseline `4a24e45` · specialist: `design-research-and-pattern-selection`

## Evidence position (read this before the decisions)

| Class | Availability |
|---|---|
| Verified project requirements | **None exist** |
| Verified user research / analytics / support data | **None exist** — no participant research is possible here (human authority, GAP-001) |
| Authoritative normative guidance | **Snippet-level only.** Direct fetch of w3.org and MDN is blocked (`curl` → `000`). Evidence below came through search summaries; full source text was **not** retrieved (ASM-004) |
| Project evidence (code, tests, commits) | Full access, inspected |
| Established interaction principles | Applied as documented professional judgement, labelled as such |

**No decision below is validated by users.** Confidence is capped at Medium
wherever the primary task rests on ASM-001.

## Evidence ledger

| ID | Source | Type | What it supports | Limitation |
|---|---|---|---|---|
| EV-1 | W3C ARIA APG, Dialog (Modal) pattern; MDN `aria-modal` — via search summary | Official guidance | A modal must place focus inside, trap tab sequence, return focus to the trigger on dismiss, mark other content inert; `aria-modal` alone does **not** make an element modal; a visible close control should be in the tab sequence | Snippet only; version/date not confirmed |
| EV-2 | W3C ARIA APG, Radio Group pattern; MDN `radiogroup`/`radio` roles — via search summary | Official guidance | A radiogroup must handle arrow keys, move checked state with focus, wrap at the ends, and use roving tabindex or `aria-activedescendant`; focus enters on the checked radio | Snippet only |
| EV-3 | `web/index.html`, `web/app.js`, `web/style.css` at `4a24e45` | Project evidence (inspected) | Current implemented behaviour of all five decisions | — |
| EV-4 | Measured contrast of design tokens (script, `05`) | Measurement | `--ink-faint` = 3.37:1 light / 4.46:1 dark against its grounds | Token-level; per-element rendering confirmed in Phase 9 |
| EV-5 | `stoic/engine.py`, `stoic/config.py` | Project evidence | Council = 1 call per speaking voice + synthesis; local default `max_parallel_voices=1`, `request_timeout=300s` | — |
| EV-6 | User statements in this engagement | Stated requirement (owner) | Citations must not sit inline in the body; the product must not pad conversation to keep the user engaged; must work on touch | Single stakeholder, not user research |

## Decisions

### DDR-001 — Citation reference pattern
**Decision:** Keep the numbered chip + per-answer source list + detail panel.
**Proportionality:** 2. **Confidence:** Medium. **Reversibility:** High.

*Alternatives considered:* (a) full citation inline in the body — **rejected**,
directly contradicts EV-6; (b) source list only, no inline markers — rejected,
severs the claim→evidence link that is the product's whole point; (c) hover
popover — rejected, fails touch and keyboard, and passages are too long for a
transient surface.

*Basis:* EV-6 plus the product's core loop (make a claim → let it be checked).
The pattern is sound; its **accessible naming is not** — a chip's accessible
name is currently just its number (O-2). Routed to component engineering.

*Revision trigger:* evidence that users do not associate a chip with the source line.

### DDR-002 — Passage detail panel modality
**Decision:** Keep the drawer, and **implement it as a true modal dialog** per EV-1.
**Proportionality:** 3 (accessibility-sensitive). **Confidence:** Medium.

The current panel is *modal in appearance* — scrim, blocked context, Escape to
close — but *non-modal in implementation*: no `dialog` role, no `aria-modal`,
focus is never moved into it, not trapped, never returned, and background
content is not inert (EV-3). Against EV-1 that is a defect of implementation,
not of pattern choice.

*Alternative seriously considered — inline disclosure beneath the answer.*
Under the overlays-and-disclosure guidance a cited passage is optional
secondary information, which points at a disclosure; it would also be simpler
and need no focus management. **Rejected for now** because expanding 3–4
passages inline breaks the argument the answer is making and causes layout
shift at the moment the reader is checking a claim. This is a genuine
contender, not a straw option.

*Revision trigger:* if usability evidence shows people lose their place in the
answer, or if focus management proves unreliable on mobile Safari, switch to
the disclosure. Recorded as the fallback.

### DDR-003 — Mode switch (Counsel / The room)
**Decision:** Replace the scripted ARIA radiogroup with **native
`<input type="radio">` controls in a `fieldset`**, styled as the existing segmented control.
**Proportionality:** 3. **Confidence:** Medium-High (rests on EV-2, not on user data).

The markup declares `role="radiogroup"` and `role="radio"` but implements none
of the required keyboard behaviour: no arrow keys, no roving tabindex, both
controls in the tab order, focus not placed on the checked control (EV-3 vs
EV-2). Declaring the role without the behaviour is **worse than plain buttons**,
because assistive-technology users are promised an interaction that does nothing.

*Alternatives:* (a) implement the full APG radio pattern in JS — correct but
more code to maintain for two options; (b) two `aria-pressed` toggle buttons —
correct and simple, but models the modes as independent toggles when they are
mutually exclusive. Native radios give accurate semantics and correct keyboard
behaviour with no JavaScript, which is the simplest option meeting the requirement.

### DDR-004 — Representing a long, deliberately non-streamed wait
**Decision:** Replace the bare animated dots with **staged, truthful status**:
name the current step, surface council voices as they land, show elapsed time
after a threshold, and offer cancel. **No fabricated progress bar.**
**Proportionality:** 2. **Confidence:** Medium.

*Basis:* EV-5 — a council turn is four sequential model calls and, on a local
model, `request_timeout` is 300s. The current UI gives one undifferentiated
animation for what can be minutes, with no way out. Answers are withheld until
verified **by design**, so the wait is a product property that should be
explained rather than disguised.

*Rejected:* a determinate progress bar — duration is genuinely unknown, and a
fake one is an invented metric.

### DDR-005 — Representing a conversation the product has ended
**Decision:** Keep the ended state (note + disabled composer + restart), and
require the note to say **why** it ended.
**Proportionality:** 2. **Confidence:** Medium. **Owner-stated requirement (EV-6).**

*Risk recorded:* ending a conversation is contrary to near-universal chat
convention, so it can read as an error or as being cut off. The mitigation is
content, not mechanism — routed to `interface-content-review`. A disabled
composer must also be explained programmatically, not only by placeholder text (O-11).

*Rejected:* leaving the composer enabled and silently not answering — this would
be a dark pattern of a different kind.

## Research gaps

| ID | Gap | Resolves by | Blocks |
|---|---|---|---|
| RG-1 | No user validation of the citation loop (DDR-001/002) | Moderated task-based testing with 5+ participants | Raising confidence above Medium |
| RG-2 | Normative sources are snippet-level only | Re-run with network access to w3.org/MDN | Any claim of conformance to a specific technique |
| RG-3 | No evidence on how people react to a tool that ends conversations (DDR-005) | Usability testing | Confidence in the ending mechanism |

## Validation plan
DDR-001/002 → component contracts + accessibility audit + rendered checks in
Chromium at 3 viewports. DDR-003 → keyboard traversal test, checked-state
announcement. DDR-004 → simulated slow response, cancel behaviour. DDR-005 →
content review, then rendered check of the closed state.

## Implementation handoff → `ui-component-engineering`
Components requiring contracts: mode switch (DDR-003), citation chip and source
line (DDR-001), passage dialog (DDR-002), status/progress region (DDR-004),
ended-conversation region (DDR-005). Each must specify accessible name, keyboard
model, focus behaviour, and the full state set including loading and failure.

## Bounded conclusion
**Sufficiently supported for this scope**, with all five decisions resting on
project evidence, snippet-level normative guidance, and owner statements — and
**none** on user research. DDR-002 and DDR-003 correct clear mismatches between
declared and implemented behaviour and are the highest-value changes.
