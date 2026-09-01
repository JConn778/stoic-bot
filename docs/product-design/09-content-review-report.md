# Interface Content Review Report

Specialist: `interface-content-review` · scope: `web/index.html`, `web/app.js`,
and the three user-visible message constants in `stoic/prompts.py`. Single locale (en).

## Evidence position
No terminology glossary, user research, support evidence, or search logs exist.
Product terminology was taken from the corpus catalogue (`stoic/catalog.py`) and
the README. All user-language judgements below are **reasoned recommendation**,
not verified user vocabulary.

## Findings

| ID | Severity | Confidence | Finding | Status |
|---|---|---|---|---|
| C-1 | **Critical** | Confirmed | A model-backend outage was reported to the user as *"This answer did not pass citation checking."* The UI branched on `grounded === false` alone, and a provider error sets the same flag. The interface misrepresented system status and pointed the reader at the wrong cause | **Fixed** |
| C-2 | High | Confirmed | The persistent footer claimed *"every citation verified against the corpus before you see it"* — read as a guarantee about the answer. Verification establishes that a passage exists, was supplied, and is quoted accurately; it does not establish that the passage was applied well. The README already says so; the UI made the stronger claim | **Fixed** |
| C-3 | High | Probable | *"Stoic-bot has left the conversation"* reads as a participant walking out, and carried no reason — the risk DDR-005 recorded | **Fixed** |
| C-4 | Low | Confirmed | Cancel produced both *"Stopped."* (status) and *"You stopped this before it finished."* (notice) — duplicative | **Fixed** |
| C-5 | Medium | Possible | Mode names *Counsel* and *The room* are evocative rather than literal; the hints carry the meaning | **Open — no change** |
| C-6 | Low | Confirmed | The composer's accessible name (*Your message*) differs from its placeholder framing (*What are you working through?*) | **Open — accepted** |

## Rewrites

**C-1** — `web/app.js` + `stoic/engine.py`. `Answer` now carries
`withheld_reason` (`"verification"` / `"backend"`), set at each origin and
serialised to the client. The UI states the matching reason:
- backend → "The model could not be reached, so there is no answer to check."
- verification → "This draft could not be traced back to the passages it was given, so it was withheld."

Three regression tests pin it (`test_a_backend_outage_is_not_reported_as_a_citation_failure`
and two siblings). This was a cross-discipline defect: the backend tests
asserted only `grounded is False`, and no UI test had exercised a provider error.

**C-2** — "Every citation is checked against the source before you see it — that
a passage says what it is quoted as saying, not that it fits your situation."
Preserves the product's real guarantee and drops the implied one.

**C-3** — "Stoic-bot ended the conversation here. The reason is in the last
message." Calmer, and points at the explanation that both closing paths already produce.

**C-4** — "Stopped before an answer was ready."

## Not changed, and why
- **C-5**: renaming the modes without user evidence would be churn. Routed to
  `design-research-and-pattern-selection` as RG-4 for future validation.
- **C-6**: a visually hidden label plus a prompting placeholder is a settled
  pattern for a single-field composer; the label is present and programmatic.
- `NO_MATERIAL_MESSAGE`, `NO_MATERIAL_CLOSING`, `VERIFICATION_FAILED_MESSAGE` —
  reviewed and kept. They are first-person, specific, name the corpus limits, and
  avoid blame. They are the strongest content in the product.

## Validation run
Repository inspection of every string; rendered inspection of the withheld,
ended, cancelled, error and drawer-failure states in Chromium; 115 backend tests
green including three new regression tests.

## Unverified
Screen-reader announcement of the new status strings (no AT — human-expert
review). Comprehension of any string (no user research). Localisation (single locale).

## Bounded conclusion
**Conditionally ready for the tested interface-content scope.** The critical
misstatement is fixed and pinned by tests. Conditions: C-5 remains unvalidated,
and no string has been tested with users or assistive technology.
