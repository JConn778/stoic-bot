# Assumption and Gap Register

| ID | Type | Statement | Basis | Impact if wrong | Reversible |
|---|---|---|---|---|---|
| ASM-001 | Assumption | Primary user is a non-specialist bringing a real personal situation; primary task is grounded counsel with checkable sources | Inferred from README, prompts, and starter copy. **No user evidence exists** | Pattern and content decisions may target the wrong task | Yes — re-route research |
| ASM-002 | Verified fact | `main` is not a valid baseline: its suite fails 9 tests with 7 errors | Ran `pytest` on `origin/main` in a worktree | None; documented | n/a |
| ASM-003 | Constraint | Rendered evidence uses the 9-passage fixture corpus and a stub model, not real data | No built corpus in this environment; egress to Wikisource blocked | Real content lengths, passage counts, and model phrasing may expose layout or content defects not seen here | Yes — retest after `make setup` |
| ASM-004 | Constraint | Authoritative external sources (W3C, MDN) are unreachable | `curl` returns `000` via egress proxy | Design-research citations rest on established knowledge, not freshly fetched sources. Claims are labelled accordingly | Yes — re-run with network |
| ASM-005 | Assumption | Supported browser set is current Chromium/Firefox/Safari on desktop and mobile | No stated support matrix | Findings may miss an engine-specific defect | Yes — state a matrix |
| ASM-006 | Assumption | Single locale (en), no RTL requirement | `lang="en"`, no i18n present | Layout may break under translation/RTL | Yes |
| ASM-007 | Assumption | The interface is used by one person on their own machine; no shared or multi-user state | Local server bound to `127.0.0.1` | Privacy/authz analysis would change materially | Yes |

## Gaps requiring human authority
| ID | Gap | Required expertise | Blocks |
|---|---|---|---|
| GAP-001 | No participant research validating the primary task | User researcher | Strengthening ASM-001 beyond hypothesis |
| GAP-002 | No screen-reader verification | Accessibility specialist with AT | Any conformance claim |
| GAP-003 | No stated accessibility target or support matrix | Product owner | Gate definition; WCAG 2.2 AA assumed as baseline per skill default |
| GAP-004 | Behaviour with a real corpus and real model unverified | Product owner running `make setup` | Bounded readiness beyond fixture scope |
