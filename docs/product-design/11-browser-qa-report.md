# Browser Visual QA Report

Specialist: `browser-visual-qa` · build: fixture app at `127.0.0.1:8111`,
working tree after component, content and accessibility remediation.

## Environment (exact)
Chromium **1194** (Playwright, headless), Linux, device scale 1, locale en,
fixture corpus (9 synthetic passages), stub model provider, no feature flags,
no authentication.

**Not covered:** Firefox, WebKit/Safari, any physical device, any real corpus or
model. Viewports are **emulated**, not devices.

## Matrix executed
5 viewports (320 / 375 / 768 / 1024 / 1440) × 2 themes × 3 states
(empty, answered with citations, passage dialog) = **30 scenarios**, plus
content-stress at 320 and 1440, plus 200% text zoom at 375 and 1024.
**34 scenario checks.**

Each scenario was probed for horizontal overflow, overlap with the sticky
composer, clipped text, page exceptions, console errors, and failed requests.
Full-page screenshots for all 34 are under the session artifact directory
(`qa/{theme}-{viewport}-{state}.png`, `stress-*.png`, `zoom200-*.png`).

## Findings

| ID | Severity | Finding | Evidence | Status |
|---|---|---|---|---|
| Q-1 | **High** | A single long unbroken token in an answer pushed the document to **734px wide in a 320px viewport**, producing page-level horizontal scrolling. A real answer could contain a long URL or transliteration | content-stress at 320px | **Fixed** — `overflow-wrap` on body, answer paragraphs, user turns and the dialog quote |
| Q-2 | Medium | The same token clipped its containing paragraph at 1440 as well | content-stress at 1440 | **Fixed** by the same root-cause change |
| Q-3 | — | The probe flagged "overlap with the sticky composer" for the dialog at 320px | Screenshot review | **Not a defect.** Correct modal behaviour: the dialog covers the page, the backdrop dims it, and the background is inert |

## Retest
Full matrix re-run after the fix: **34/34 scenario checks clean** — no
horizontal overflow, no clipping, no page exceptions, no console errors, no
failed requests, in either theme at any tested viewport, under content stress
and at 200% zoom.

Adjacent suites re-run to confirm no regression: component checks 12/12,
state checks 9/9, axe 0 violations across 9 states, backend 115 tests.

## Observations (no defect)
- The passage dialog degrades sensibly to a near-full-screen sheet at 320px and
  remains readable with its close control in reach.
- The starter rail scrolls horizontally within itself without ever widening the page.
- Answers are not streamed, by design; the status region carries the wait.

## Unverified
Firefox and WebKit rendering, notably `<dialog>` and `:focus-visible`
behaviour; physical devices and real touch; real corpus content lengths;
visual-regression baselines (none established — this is a first pass, so all
screenshots are new evidence, not comparisons).

## Bounded conclusion
**Conditionally ready for the tested browser-visual QA scope.** All 34 checks
pass on Chromium 1194 across the tested viewport and theme matrix. This is not
a cross-browser claim and not a device claim.
