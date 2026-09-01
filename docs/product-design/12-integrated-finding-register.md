# Integrated Finding Register

Engagement PPD-001. Specialist severities are preserved as issued; the
integrated priority adds dependency and reach. No severity has been downgraded.

| ID | Source | Sev | Confidence | Breadth | Finding | Status | Retested by |
|---|---|---|---|---|---|---|---|
| C-1 | content | **Critical** | Confirmed | Workflow-wide | A model-backend outage was displayed as *"did not pass citation checking"* — the interface misstated system status and sent the reader to debug the wrong thing | Resolved | 3 new backend tests + rendered check |
| A-2 | a11y | High | Confirmed | Single (primary action) | **Ask** button 2.25:1 in dark theme (white on light-tan accent) | Resolved | Rendered measurement, axe |
| A-1 | a11y | High | Confirmed | Design-system wide | `--ink-faint` below 4.5:1 in both themes across 7+ selectors | Resolved | Script + axe, 9 states |
| A-6 | a11y | High | Confirmed | Shared component | Mode switch declared radiogroup semantics it did not implement | Resolved | Keyboard test |
| A-7 | a11y | High | Confirmed | Shared component | Passage panel non-modal: no focus move, containment or restoration | Resolved | Focus tests |
| Q-1 | browser QA | High | Confirmed | Product wide | Long unbroken token forced 734px document in a 320px viewport | Resolved | 34-scenario matrix |
| C-2 | content | High | Confirmed | Persistent footer | *"every citation verified"* read as a guarantee about the answer | Resolved | Rendered review |
| C-3 | content | High | Probable | Single state | *"has left the conversation"* read as walking out, with no reason given | Resolved | Rendered review |
| A-5 | a11y | Medium | Confirmed | Design-system wide | Control boundaries 1.23:1 — nothing identified controls at 3:1 (1.4.11) | Resolved | Rendered measurement |
| A-3 | a11y | Medium | Confirmed | Shared component | Mode hints failed contrast on the *checked* chip | Resolved | axe + measurement |
| A-4 | a11y | Medium | Confirmed | Page | Starters, status and composer outside any landmark | Resolved | axe `region` |
| A-8 | a11y | Medium | Confirmed | Single | Accessible name "Send" vs visible "Ask" (2.5.3) | Resolved | Rendered check |
| A-9 | a11y | Medium | Confirmed | Repeated | Citation chip name was a bare number | Resolved | Rendered check |
| A-10 | a11y | Medium | Confirmed | Page | Whole thread was a live region | Resolved | Code + scoped region |
| A-12 | a11y/usability | Medium | Confirmed | Repeated | Starter chips truncated; the question could not be read | Resolved | Rendered check |
| Q-2 | browser QA | Medium | Confirmed | Repeated | Long token clipped its paragraph at wide widths | Resolved | Matrix retest |
| A-11 | a11y | Low | Confirmed | Page | No `prefers-reduced-motion` guard | Resolved | Computed style |
| C-4 | content | Low | Confirmed | Single | Cancel produced duplicate messaging | Resolved | Rendered check |
| **O-9/O-8** | component | Medium | Confirmed | Single | Drawer had no loading state and swallowed context-fetch failures | Resolved | Route-intercept test |
| **N-1** | component | Medium | Confirmed | Workflow | No way to cancel an in-flight turn; no retry after failure without retyping | Resolved | Cancel/retry tests |
| C-5 | content | Medium | Possible | Repeated | Mode names *Counsel* / *The room* are evocative rather than literal | **Open — accepted** | Needs user validation (RG-4) |
| C-6 | content | Low | Confirmed | Single | Composer accessible name differs from placeholder framing | **Open — accepted** | Settled pattern |
| Q-3 | browser QA | — | — | — | Dialog covers the composer at 320px | **Not a defect** | Correct modal behaviour |

**20 findings resolved. 2 accepted (both Medium/Low, both requiring user
evidence this engagement cannot produce). 1 dismissed as not-a-defect.**

## Root causes consolidated
- **Declared-but-unimplemented semantics** (A-6, A-7): ARIA roles and modal
  appearance without the behaviour. Fixed by using native platform elements.
- **Token analysis that never tested every ground** (A-1, A-2, A-3, A-5): the
  first contrast pass checked `--ink-faint` against two backgrounds only, and
  missed hardcoded `#fff`, `--accent-soft`, and non-text contrast entirely.
- **State conflation** (C-1): one boolean (`grounded`) carried two very
  different meanings.
- **Failures that were silent** (O-8, N-1, Q-1): swallowed fetch errors, no
  cancel, no retry, unbounded token width.

## Remediation order used
Pattern decisions → components/semantics → state model (engine) → content →
contrast/tokens → responsive. Each change was retested at its own layer and the
adjacent suites re-run; no fix was accepted without a passing retest.
