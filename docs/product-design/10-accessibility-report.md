# Accessibility Audit Report

Specialist: `accessibility-audit` · target **WCAG 2.2 Level AA** (no stated target;
skill default) · build: fixture app at `127.0.0.1:8111`, working tree on
`claude/stoicism-app-citations-l2bhc5` after component and content remediation.

## Method and capability

| Method | Used | Note |
|---|---|---|
| Automated analysis | **Yes** | axe-core 4.x via Playwright, tags `wcag2a/aa`, `wcag21a/aa`, `wcag22aa`, `best-practice`, across **9 rendered states in both themes** |
| Rendered manual testing | Yes | Chromium 1194 |
| Contrast measurement | Yes | Computed from rendered elements, not tokens alone |
| Keyboard testing | Yes | Tab traversal, arrow keys, Escape |
| Reflow / zoom / text spacing | Yes | 320px, 200% text, 1.4.12 override |
| **Screen reader / AT** | **No** | None available. Every AT-dependent outcome below is marked *unverified*, not passed |
| Other browsers, devices | No | Chromium only |

## Findings (all remediated in this engagement)

| ID | SC | Severity | Finding | Evidence | Status |
|---|---|---|---|---|---|
| A-1 | 1.4.3 | High | `--ink-faint` at 3.37:1 (light) / 4.46:1 (dark) on 7+ normal-text selectors | Script measurement | **Fixed** → 4.53 / 4.97 |
| A-2 | 1.4.3 | High | Primary **Ask** button was white on the dark theme's light accent — **2.25:1** | Rendered measurement | **Fixed** via `--on-accent` → 8.04:1 |
| A-3 | 1.4.3 | Medium | Mode hints failed on the *checked* chip (4.06 / 4.12:1) — the token audit had only tested `--bg`/`--panel`, never `--accent-soft` | axe + rendered measurement | **Fixed** → 5.83 / 6.55:1 |
| A-4 | 1.3.1 | Medium | Starter rail, status region and composer sat outside any landmark | axe `region` | **Fixed** — moved inside `<main>` |
| A-5 | 1.4.11 | Medium | Control boundaries measured **1.23:1**, and control fills differ from the page by only 1.08:1 — nothing identified them as controls at 3:1 | Rendered measurement | **Fixed** via `--control-border` → ≥3.02:1 |
| A-6 | 4.1.2 / 2.1.1 | High | Mode switch declared `role="radiogroup"`/`radio` with no arrow keys, roving tabindex, or focus-on-checked — semantics promised behaviour that did not exist | Code + rendered | **Fixed** — native radios |
| A-7 | 2.4.3 / 4.1.2 | High | Passage panel was a non-modal `<aside>` behind a scrim: focus never entered, was not contained, and was not restored | Code + rendered | **Fixed** — native `<dialog>.showModal()` |
| A-8 | 2.5.3 | Medium | **Ask** button's accessible name was "Send" — did not contain the visible label | Code | **Fixed** |
| A-9 | 4.1.2 | Medium | Citation chips' accessible name was the bare number | Code | **Fixed** → "Show passage 1: Meditations 2.1, Marcus Aurelius" |
| A-10 | 4.1.3 | Medium | `aria-live` on the whole thread announced every answer and every source line | Code | **Fixed** — scoped `role="status"` region |
| A-11 | 2.3.3 | Low | No `prefers-reduced-motion` guard; the only animation ran unconditionally | Code | **Fixed** |
| A-12 | — (usability) | Medium | Starter chips truncated with an ellipsis, so a sighted user could not read the question they were about to ask | 1.4.12 testing | **Fixed** — chips no longer truncate |

## Criterion matrix (applicable criteria)

| SC | Level | Status | Basis |
|---|---|---|---|
| 1.1.1 Non-text content | A | Pass | Icon controls carry `aria-label`; no informative images |
| 1.2.x Time-based media | A/AA | Not applicable | No audio or video |
| 1.3.1 Info and relationships | A | Pass | Landmarks, `fieldset`/`legend`, headings, native controls; axe clean. *AT confirmation unverified* |
| 1.3.2 Meaningful sequence | A | Pass | DOM order matches visual order (verified after the ordering regression was caught and fixed) |
| 1.3.3 Sensory characteristics | A | Pass | No instructions rely on shape or position |
| 1.3.4 Orientation | AA | Pass | No orientation lock |
| 1.3.5 Identify input purpose | AA | Not applicable | No fields collecting user personal data |
| 1.4.1 Use of colour | A | Pass | Checked mode differs by fill and border lightness plus programmatic state |
| 1.4.3 Contrast (minimum) | AA | **Pass** | Measured on rendered elements in both themes; 0 axe violations across 9 states |
| 1.4.4 Resize text | AA | Pass | 200% — no horizontal scroll, no loss |
| 1.4.5 Images of text | AA | Not applicable | None |
| 1.4.10 Reflow | AA | Pass | 320px — no horizontal scrolling |
| 1.4.11 Non-text contrast | AA | **Pass** | Control boundaries ≥3.02:1; focus indicator 5.59 / 8.04:1 |
| 1.4.12 Text spacing | AA | Pass | Override applied; no loss of content |
| 1.4.13 Content on hover/focus | AA | Not applicable | No hover-revealed content |
| 2.1.1 Keyboard | A | Pass | All controls reachable and operable; dialog operable |
| 2.1.2 No keyboard trap | A | Pass | Dialog contains focus while open and releases on close |
| 2.1.4 Character key shortcuts | A | Not applicable | None |
| 2.2.1 / 2.2.2 Timing, moving content | A | Pass | No time limits; the one animation respects reduced motion and can be stopped by cancelling |
| 2.3.1 Three flashes | A | Pass | No flashing |
| 2.4.1 Bypass blocks | A | Not applicable | Single-page, landmarks present, no repeated nav block |
| 2.4.2 Page titled | A | Pass | `<title>Stoic-bot</title>` |
| 2.4.3 Focus order | A | Pass | Verified traversal; dialog moves and restores focus |
| 2.4.4 Link purpose | A | Pass | "Open the source text" within its passage context |
| 2.4.6 Headings and labels | AA | Pass | Descriptive `h1`, dialog `h2`, labelled group and field |
| 2.4.7 Focus visible | AA | Pass | Global `:focus-visible` indicator |
| 2.4.11 Focus not obscured (min) | AA | Pass | Sticky composer does not overlay focused controls at tested widths |
| 2.5.1 Pointer gestures | A | Not applicable | No path or multipoint gestures |
| 2.5.2 Pointer cancellation | A | Pass | Activation on `click` |
| 2.5.3 Label in name | A | Pass | Verified for **Ask**; chip names contain their visible number |
| 2.5.4 Motion actuation | A | Not applicable | None |
| 2.5.7 Dragging movements | AA | Not applicable | No dragging |
| 2.5.8 Target size (minimum) | AA | Pass **by exception** | Chips 18×17 — *inline in a sentence* exception. Source lines 544×21 — *spacing* exception, measured centre pitch **26px ≥ 24px** |
| 3.1.1 Language of page | A | Pass | `lang="en"` |
| 3.2.1 / 3.2.2 On focus, on input | A | Pass | No context change on focus; mode change does not submit |
| 3.2.6 Consistent help | A | Not applicable | No help mechanism |
| 3.3.1 Error identification | A | Pass | Errors in text, with cause distinguished |
| 3.3.2 Labels or instructions | A | Pass | Composer has a programmatic label |
| 3.3.3 Error suggestion | AA | Pass | Retry offered with the original question preserved |
| 3.3.4 Error prevention | AA | Not applicable | No legal, financial or data-deleting transaction |
| 3.3.7 Redundant entry | A | Pass | A failed turn re-offers the question; the user never retypes |
| 3.3.8 Accessible authentication | AA | Not applicable | No authentication |
| 4.1.2 Name, role, value | A | Pass | Native semantics throughout; axe clean. *AT confirmation unverified* |
| 4.1.3 Status messages | AA | **Manual review required** | `role="status"` is correctly applied and scoped, but whether announcements are timely, complete and non-duplicative **cannot be verified without a screen reader** |

## Unverified — requires human expert with assistive technology
- 4.1.3 status announcements (the state most likely to be wrong in practice).
- 1.3.1 / 4.1.2 as experienced through NVDA, JAWS and VoiceOver.
- Voice-control and switch-access operation.
- Real-device touch behaviour.

## Bounded conclusion
**Conditionally ready for the tested accessibility scope.**

Twelve findings were identified and all twelve remediated and retested;
axe-core reports **0 violations across 9 rendered states in both themes**, from
14 before. This is **not** a conformance claim: no assistive technology was
available, one AA criterion (4.1.3) remains manual-review, and testing covered
one browser engine on emulated viewports with fixture data. A conformance
statement requires the human expert review listed above.
