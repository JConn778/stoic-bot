# Integrated Delivery Report

Engagement **PPD-001** · `professional-product-design` · scope: the Stoic-bot
**web interface** · baseline `4a24e45`.

> **Status update, 2026-09-01.** A dated record; its findings and bounded
> conclusions stand as written. Two limits below have since moved: the corpus
> is no longer fixture-only (a real 1135-passage corpus builds, verifies and
> has had its numbering cross-checked against both source editions), and the
> work has been merged green. The daily challenge (PR #4) postdates this
> engagement and was not in its scope. The AT, cross-browser and user-research
> limits are unchanged.

## What was asked and what was done
A full orchestration across six specialists on the web UI, remediating what was
found. All six ran. Every specialist returned a bounded conclusion; none were
strengthened here.

## Product context
A counsel tool whose entire value is that citations are **mechanically checked**
before display. Single local user, no auth, no PII, no deployment. **No user
research, analytics or written requirements exist** — the primary task is
recorded as a hypothesis (ASM-001), not a finding.

## Capability limits that bound every conclusion
| Limit | Consequence |
|---|---|
| No assistive technology | No conformance claim; 4.1.3 manual-review |
| Chromium only | No cross-browser claim |
| Fixture corpus only *(since resolved)* | Real content lengths unverified at the time; a real corpus now builds and verifies |
| W3C/MDN unreachable | Normative evidence is snippet-level (via search), not fetched |
| No users, no analytics | Every task claim stays a hypothesis |
| axe-core **was** available | Automated coverage across 9 states in both themes |

## Decisions (`06`)
Five recorded with rejected alternatives: citation chip + panel; the panel as a
**true modal dialog**; **native radios** for the mode switch; truthful staged
status instead of a fake progress bar; and keeping the ended-conversation state
with its reason made explicit.

## Findings: 23 raised, 20 fixed, 2 accepted, 1 dismissed

The three that mattered most, each found by a *different* specialist and none
findable by inspection alone:

1. **A model-backend outage was displayed as "did not pass citation checking."**
   One boolean carried two meanings, so when your model server was down the UI
   sent you to debug the wrong thing entirely. Now `withheld_reason` separates
   them, pinned by three tests.
2. **The primary Ask button was 2.25:1 in dark theme** — white text on a light
   tan accent. My own earlier token pass missed it because it only checked two
   background pairs and never the hardcoded `#fff`.
3. **A long unbroken token forced a 734px document into a 320px viewport.**

Also fixed: a fake radiogroup that promised keyboard behaviour it never
implemented; a modal-looking panel that never moved, trapped or restored focus;
control boundaries at 1.23:1; a swallowed fetch failure; no way to cancel or
retry; and a footer that claimed more than the product actually guarantees.

**Two accepted:** mode naming (C-5) and the composer's label/placeholder framing
(C-6) — both need user evidence this engagement cannot produce.

## Evidence
- **115** backend tests, green on Python 3.10 / 3.11 / 3.12 / 3.13
- **axe-core: 14 violations → 0**, across 9 rendered states in both themes
- **21/21** component checks; **34/34** browser-QA scenario checks
- Contrast measured on rendered elements, not tokens, in both themes
- Screenshots for all 34 QA scenarios retained

## Quality gates
| Gate | Result |
|---|---|
| Product purpose and primary task | Conditional — hypothesis, no user evidence |
| Design decisions with alternatives | Pass |
| Component contracts and states | Pass |
| Interface content | Conditional — 1 Critical fixed; 2 accepted |
| Accessibility | Conditional — 12 fixed; no AT; 4.1.3 manual-review |
| Rendered browser behaviour | Conditional — Chromium only |
| Engineering validation | Pass |
| Security / privacy | Pass within scope; no specialist review |
| Performance | Not run — no claim made |
| Production readiness | Conditional (`13`) |

## Invalidation triggers
Any change to `web/`, the four routes, `stoic/prompts.py`, the design tokens,
the supported browser set, or the model provider invalidates the affected
specialist evidence.

## Bounded conclusion
**Conditionally ready with documented product-design limitations**, for the
tested scope: the Stoic-bot web interface, on Chromium 1194, against the fixture
corpus, at the revision recorded in `13`.

This is **not** a claim that the product is accessible, WCAG conformant,
cross-browser compatible, secure, performant, user-validated, or
production-ready. Each of those requires evidence listed as absent in `03` and
as human review in `14`.

## Deliverables
`01` engagement plan · `02` product context · `03` capability matrix ·
`04` assumptions and gaps · `05` surface and workflow inventory ·
`06` design research and decisions · `07` workflow and state blueprint ·
`08` component engineering · `09` content review · `10` accessibility ·
`11` browser QA · `12` integrated findings · `13` production readiness ·
`14` human review register · `15` this report.
