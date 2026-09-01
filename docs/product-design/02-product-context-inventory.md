# Product Context Inventory

**Purpose.** Help a person take a real situation apart using Stoic philosophy,
where every claim about Stoic thought is traced to a specific passage and
mechanically verified before display. The product's differentiator is not that
it cites, but that its citations are *checked*.

**Users.** One primary persona (hypothesis, ASM-001): a non-specialist adult
bringing a personal situation, decision, or concept. No secondary personas,
no roles, no permissions, no collaboration.

**Primary tasks.**
1. Put a situation to the tool and receive grounded counsel. (T-1)
2. Check a claim by opening the passage behind it. (T-2)
3. Follow a citation out to the public-domain source text. (T-3)
4. Choose between one voice and a room of three. (T-4)

**Objects / data.** Passages (id, work, author, locus, text, source URL);
answers (text, citations, grounded flag, closed flag); conversation history
(capped at 8 turns, client-held, not persisted).

**Platform.** Local web app, FastAPI + static HTML/CSS/JS, no build step, no
framework, no component library. Server bound to `127.0.0.1`.

**Data scale.** ~750 passages at full corpus; 9 in fixtures. Answers are a few
short paragraphs with 1–4 citations. Drawer shows one passage, optionally
expanded to its full canonical section.

**Constraints.** No auth, no PII storage, no persistence, no telemetry, no
network at query time other than the model backend. Answers are deliberately
**not streamed** — unverified text must never be displayed — so perceived
latency is a designed-in cost, especially on a local model.

**Delivery target.** PR #2 branch; local use. No public deployment.

**Accessibility target.** None stated (GAP-003). WCAG 2.2 Level AA assumed as
the baseline per the accessibility skill's default.

**Locales / themes / input.** Single locale (en). Light and dark via
`prefers-color-scheme`. Pointer, keyboard, and touch input all plausible;
"tappable" phrasing in user requests indicates real mobile use.
