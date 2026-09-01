# Component Engineering Report

Specialist: `ui-component-engineering` · baseline `4a24e45` · vanilla HTML/CSS/JS, no library.

## Patterns selected (and what was rejected)

| Component | Selected | Rejected |
|---|---|---|
| Mode switch | Native `fieldset` + `input[type=radio]`, styled as a segmented control | Scripted APG radio pattern (more code for two options); `aria-pressed` toggles (models mutually exclusive modes as independent toggles) |
| Citation chip | Button, visible label = number, accessible name identifies the passage | `title`-only naming (unreliable, invisible on touch) |
| Passage panel | Native `<dialog>` + `showModal()` | Hand-rolled focus trap (re-implements platform behaviour); inline disclosure (recorded as DDR-002 fallback) |
| Status region | `role="status"` with staged text, elapsed time past 5s, stop control | Determinate progress bar — duration is genuinely unknown; a fake one is an invented metric |
| Ended conversation | Note + disabled composer + focus moved to restart | Leaving the composer enabled and silently not answering |

## Contracts (summary)

**Mode switch** — semantics from the platform: grouping via `fieldset`/`legend`,
arrow-key navigation, checked state, and focus-on-checked all come free. Only
paint is overridden; the input stays in the accessibility tree and focusable.

**Citation chip** — accessible name `Show passage {n}: {reference}, {author}`.
Contains the visible label `{n}`, satisfying label-in-name. Source lines keep
their descriptive visible text as their name.

**Passage dialog** — `showModal()` provides focus placement, tab containment,
inert background, Escape dismissal and focus restoration. Named by
`aria-labelledby` → the passage reference. States: loading the surrounding
section, loaded, **failed** (previously swallowed), dismissed.

**Status region** — the thread is no longer a live region; announcements are
scoped here. Says which step is running, names each council voice as it lands,
shows elapsed seconds past a 5s threshold, and offers a stop control backed by
`AbortController`.

**Error/cancel** — a failed or stopped turn re-offers the original question via
a retry control, so a failure never costs the user their typing.

## Token change
`--ink-faint` was used for seven normal-text selectors and measured **3.37:1**
(light) and **4.46:1** (dark) — below 4.5:1 in both themes. Recomputed at
constant hue/saturation: light `#756f65` (4.53 / 4.90), dark `#8d857a`
(4.97 / 4.58). Added `--focus` and a global `:focus-visible` indicator, plus a
`prefers-reduced-motion` guard (the only animation previously ran unconditionally).

## Validation executed

Chromium 1194 via Playwright against the fixture build at `127.0.0.1:8111`.
**21 of 21 rendered checks passed**, no console or page errors.

| Group | Checks | Result |
|---|---|---|
| Mode switch | radios present, ArrowRight/ArrowLeft move selection, group labelled, council actually switches | 5/5 |
| Naming | send name contains visible "Ask"; chip name identifies passage | 2/2 |
| Dialog | opens modal, focus moves in, has accessible name, Escape closes, focus returns to trigger | 5/5 |
| Focus | focused control has an outline | 1/1 |
| Async | stop control appears, cancel reported, question re-offered, composer recovers | 4/4 |
| Failure | drawer context failure surfaced; server error offers retry with original question | 2/2 |
| Ended | composer disabled, focus moved to restart | 2/2 |

Backend suite unaffected: 112 passed.

## Unverified
- Screen-reader announcement quality (no AT available) — human-expert review.
- Firefox and WebKit `<dialog>` and `:focus-visible` behaviour — Chromium only.
- Behaviour with real corpus lengths (ASM-003).

## Bounded verdict
**Conditionally ready for the tested component scope**, conditional on the
accessibility audit and browser QA that follow, and on the unverified items above.
