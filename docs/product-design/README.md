# `docs/product-design/`

Output of the `professional-product-design` engagement (**PPD-001**) run against
the Stoic-bot web interface, plus the corpus sign-off that came out of it.

## Read these first

| If you want | Read |
|---|---|
| What was found and fixed, in one file | [`15-integrated-delivery-report.md`](15-integrated-delivery-report.md) |
| **To sign off the corpus** (a live procedure) | [`16-corpus-sign-off.md`](16-corpus-sign-off.md) |
| What still needs a human | [`14-human-review-register.md`](14-human-review-register.md) |
| Why the interface is built the way it is | [`06-design-research-and-decisions.md`](06-design-research-and-decisions.md) |

## How to read the rest

**`01`–`15` are dated engagement records, not living documentation.** They state
what was true when each specialist ran, and they are deliberately *not* rewritten
as the code moves — a report that quietly updates itself is worth nothing as
evidence. Where a finding or constraint has since been resolved, the document
carries a dated status note at the top and the affected rows are marked inline.
Numbers inside them (test counts, branch heads) are as-of, and will drift.

**`16` is the exception.** It is a procedure someone follows, so it is kept
current and corrected outright when the build changes.

Every specialist returned a **bounded conclusion** — "conditionally ready for
the tested scope" — never a general claim of quality. Three limits bound all of
them and still hold: no assistive technology was available, so no WCAG
conformance statement is possible; Chromium was the only engine tested; and no
user research exists, so every claim about the primary task is a hypothesis
(ASM-001), not a finding.

## The set

| | |
|---|---|
| `01` | Engagement plan — scope, sequence, constraints |
| `02` | Product context inventory |
| `03` | Capability and tool matrix — what could and could not be verified |
| `04` | Assumption and gap register |
| `05` | Surface and workflow inventory |
| `06` | Design research and decision records |
| `07` | Workflow and state blueprint |
| `08` | Component engineering report |
| `09` | Content review |
| `10` | Accessibility report |
| `11` | Browser QA report |
| `12` | Integrated finding register — all 23 findings |
| `13` | Production readiness review |
| `14` | Human review and approval register |
| `15` | Integrated delivery report |
| `16` | **Corpus sign-off procedure** (live) |

The daily challenge (PR #4) postdates this engagement and is not covered by it.
