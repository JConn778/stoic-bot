# Product Surface and Workflow Inventory

Baseline `4a24e45`. One route, one page, two modes.

## Surfaces

| ID | Surface | Task | Entry | Components |
|---|---|---|---|---|
| S-1 | Main page (`GET /`) | T-1, T-4 | Direct | masthead, mode switch, thread, starter rail, composer, corpus footer |
| S-2 | Citation drawer (overlay) | T-2, T-3 | Citation chip or source line | drawer, scrim, close control |

## Backing endpoints
| ID | Endpoint | Used by | Failure surfaced to user? |
|---|---|---|---|
| E-1 | `GET /api/corpus` | corpus footer | Yes if `error` field set; **network failure is silently swallowed** (F-?) |
| E-2 | `POST /api/ask` (SSE) | thread | Yes, via `.notice` |
| E-3 | `GET /api/context/{id}` | drawer | **No — failure is caught and ignored** |

## Workflows

**W-1 Ask a question (counsel).** Type or tap a starter → submit → status
appears → single answer with numbered citations + source list. Composer
re-enables.

**W-2 Ask a question (the room).** Same entry, mode = council → three
philosopher answers stream in as each completes → moderator synthesis.

**W-3 Check a citation.** Tap chip `[n]` or a source line → drawer opens with
reference, attribution, excerpt, source link → background fetch may replace the
excerpt with the full canonical section → close via ×, scrim, or Escape.

**W-4 Conversation ends.** Answer carries `closed` → closing note, composer
disabled, further submits ignored → "Start a new one" or any starter resets.

**W-5 Nothing found.** Retrieval returns no passages → honest-limitation
message. A second miss in the same conversation closes it (W-4).

## State inventory

| State | Implemented | Notes |
|---|---|---|
| Empty / first run | Yes | `.opening` invitation + starter rail |
| Submitting / in flight | Yes | `.status` with CSS dot animation |
| Success, grounded, with citations | Yes | |
| Success, no citations (limitation msg) | Yes | |
| Withheld (failed verification) | Yes | `.notice` + `grounded:false` |
| Conversation closed | Yes | `.closed-note`, composer disabled |
| Server/network error on ask | Yes | `.notice` |
| Corpus unavailable at boot | Yes | footer shows `.bad` text |
| Drawer open | Yes | |
| **Drawer loading context** | **No** | Fetch is silent; no skeleton or spinner |
| **Drawer context fetch failed** | **No** | Caught and ignored; user sees excerpt only, unaware |
| **Retry after error** | **No** | No affordance; user must retype |
| **Offline** | **No** | No detection |
| **Long-wait reassurance** | **No** | Only animated dots; a local model turn can take minutes |
| Partial council (some voices withheld) | Yes (implicit) | Renders per-voice; not designed as a state |

## Observed candidate defects (unverified — routed to specialists)

| Ref | Observation | Route to |
|---|---|---|
| O-1 | `#send` visible label "Ask", `aria-label="Send"` — accessible name does not contain visible label | accessibility |
| O-2 | Citation chip's accessible name is just the number; `title` is not a reliable name | accessibility, content |
| O-3 | `role="radiogroup"`/`role="radio"` without roving tabindex or arrow-key handling | accessibility, component |
| O-4 | Drawer is `<aside>`, not `role="dialog" aria-modal`; no focus move, trap, or restore | accessibility, component |
| O-5 | `aria-live="polite"` on the entire thread — whole answers + source lists announced | accessibility |
| O-6 | `--ink-faint` measured 3.37:1 (light) / 4.46:1 (dark) — used for 7+ normal-text selectors | accessibility (measured) |
| O-7 | No `prefers-reduced-motion` guard; `.status::after` animates indefinitely | accessibility |
| O-8 | `/api/context` failure invisible to user | component, content |
| O-9 | No loading state for drawer context | component |
| O-10 | `<h1>` contains a zero-width space (`Stoic&#8203;-bot`) | accessibility, content |
| O-11 | Disabled composer after close has no programmatic explanation beyond placeholder text | accessibility, content |
| O-12 | Only `#input` has an explicit focus style (`style.css:321`). Every button — mode switch, starters, shuffle, send, citation chips, source lines, drawer close, restart — relies on the user-agent default ring, several over custom backgrounds | accessibility |
