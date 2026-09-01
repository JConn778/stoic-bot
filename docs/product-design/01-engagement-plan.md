# Product Design Engagement Plan

**Engagement ID:** PPD-001
**Date:** 2026-09-01
**Orchestrator:** Claude Code, `professional-product-design`

## Objective
Bring the Stoic-bot web interface to a professional product standard through
evidence-based design decisions, component contracts, reviewed content, an
accessibility audit, rendered-browser validation, and a bounded conclusion.

## Product / repository / build
- Product: Stoic-bot — a counsel tool that answers with citations mechanically
  verified against a corpus of public-domain Stoic texts.
- Repository: `JConn778/Stoic-bot`
- **Baseline build: `4a24e45`** (head of `claude/stoicism-app-citations-l2bhc5`, PR #2).
- `main` (`588ccc7`) is **excluded as a baseline**: its own test suite fails
  (9 failed, 7 errors). See ASM-002.

## Users, tasks, business goal, success criteria
- Primary user: a person bringing a real personal situation, decision, or
  concept they want examined. Non-specialist in philosophy.
- Primary task: put a situation to the tool and get counsel they can trust,
  with the ability to check any claim against its source.
- Secondary task: read a cited passage in context and follow it to the source text.
- Business goal: none stated. Personal project. No revenue or growth target.
- Success criteria (proposed, unvalidated): the user completes a counsel turn,
  can locate the passage behind any claim, and is never shown an unverifiable
  citation.
- **Status: HYPOTHESIS.** No user research, analytics, or support evidence
  exists for this product. See ASM-001.

## Scope
**In scope**
- `web/index.html`, `web/app.js`, `web/style.css`
- The four HTTP routes backing them: `GET /`, `GET /api/corpus`,
  `GET /api/context/{passage_id}`, `POST /api/ask`
- All rendered states of the two conversation modes

**Adjacent (not audited, may generate handoffs)**
- `stoic/prompts.py` — governs generated content the UI displays
- `stoic/engine.py`, `stoic/citations.py` — produce the payloads the UI renders

**Out of scope (user-selected)**
- Terminal client (`stoic/cli.py`), ingestion CLI output, README, corpus build

**Non-goals**
- Rewriting stable backend architecture
- Visual restyling for its own sake
- Adding features not required by a verified finding

## Risk, reach, reversibility, delivery target
- Reach: single-user local application; no multi-tenant or public deployment.
- Risk: low operational risk, no PII beyond what the user types, no payments,
  no auth. Principal risk is **product-truth risk** — an interface that
  misrepresents how well-grounded an answer is.
- Reversibility: high. All changes are front-end or prompt text under version control.
- Delivery target: PR #2 branch. No production deployment in scope.

## Existing evidence and constraints
- 112 automated tests, green on Python 3.10–3.13 (CI runs 1–3).
- No design research, no analytics, no user testing, no prior accessibility audit.
- No built corpus in this environment; fixture data only. See ASM-003.
  *(Since resolved: the corpus builds and verifies here — see `16`.)*
- No external authoritative source access. See ASM-004.

## Specialist skills required and sequence
1. `design-research-and-pattern-selection` — Phase 3
2. `ui-component-engineering` — Phase 5
3. `interface-content-review` — Phase 7
4. `accessibility-audit` — Phase 8
5. `browser-visual-qa` — Phase 9
6. `production-readiness-review` — Phase 11

## Tools / environments / fixtures
Repository inspection; Chromium via Playwright (`/opt/pw-browsers/chromium-1194`);
FastAPI test client; fixture corpus (`tests/fixtures.py`, 9 synthetic passages);
stub model provider. No live model, no built corpus, no analytics, no test accounts.

## Artifacts and evidence location
`docs/product-design/`. Screenshots and traces under the session scratchpad,
referenced by path in the browser-QA report.

## Invalidation triggers
Any change to `web/`, the four routes, `stoic/prompts.py`, the design tokens,
the supported browser set, or the baseline build invalidates the affected
specialist evidence and requires the retest named in that specialist's report.

## Human reviews and decision authorities
No qualified human reviewer is identified or assumed. Items requiring human
authority are recorded in `12-human-review-register.md` as required expertise
and decision, not as an assigned person.
