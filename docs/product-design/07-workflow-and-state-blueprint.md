# Workflow and State Blueprint

Derived from DDR-001…005. Every state below must exist in the implementation or
be explicitly recorded as not-applicable.

## W-1 / W-2 Ask a question

| State | Trigger | Must show | Must allow | Currently |
|---|---|---|---|---|
| Idle, empty | First load | Invitation + starters | Type, tap starter, switch mode | Present |
| Idle, with history | After a turn | Prior turns, starters | Same | Present |
| Submitting | Submit | Which step is running; elapsed time past a threshold | **Cancel** | Dots only; **no cancel** |
| Voice landed (council) | Each SSE `voice` | That voice, immediately | Read while others run | Present, not announced as progress |
| Answered, grounded | Final voice | Answer, numbered chips, source list | Open any citation | Present |
| Answered, no material | Empty retrieval | Honest limitation | Rephrase | Present |
| Answered, withheld | Verification failed twice | Plain statement it was withheld | Rephrase | Present |
| Failed (network/server) | Fetch throws | What failed | **Retry without retyping** | Message only; **no retry, input already cleared** |
| Ended | `closed: true` | Why it ended | Start a new conversation | Present; reason is content-dependent |

## W-3 Check a citation

| State | Must show | Currently |
|---|---|---|
| Trigger | Chip or source line with a name identifying the passage | **Name is the bare number** |
| Opening | Focus moves into the panel | **Focus never moves** |
| Loading full section | That more is loading | **Silent** |
| Loaded | Reference, attribution, passage, source link | Present |
| Context fetch failed | That only the excerpt is shown | **Silently swallowed** |
| Open | Tab trapped inside; background inert | **Neither** |
| Dismissed (×, scrim, Escape) | Focus returns to the trigger | **Focus lost to body** |

## Cross-cutting requirements
- Every interactive control has a visible focus indicator (currently only `#input`).
- Every control's accessible name contains its visible label (currently `#send` violates this).
- Motion respects `prefers-reduced-motion` (currently unguarded).
- Live-region announcements are scoped to what changed, not the whole thread.
- Text meets 4.5:1 at normal size in both themes (currently `--ink-faint` does not).

## Not applicable (recorded, with reason)
Permissions/roles — product has no auth. Offline — local-only server; failure is
covered by the failed state. Localisation — single locale (ASM-006). Data scale —
answers are bounded to a few paragraphs and ≤ ~14 passages per turn.
