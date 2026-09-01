# Human Review and Approval Register

No individual is named, assigned or assumed. Each row states the **expertise and
decision required**, not a person.

> **Status update, 2026-09-01.** This is a dated engagement record; its findings
> are preserved as written. Rows below that have since been resolved are marked
> **RESOLVED** inline. The corpus build no longer depends on Wikisource — it
> parses editions cloned from GitHub, runs in about a second anywhere, and has
> been built and verified here (1135 passages, 10/10 checks). See
> [`16-corpus-sign-off.md`](16-corpus-sign-off.md).

| ID | Decision / verification required | Expertise | Blocks | Why it cannot be done here |
|---|---|---|---|---|
| HR-1 | Verify announcements, names and roles with NVDA, JAWS and VoiceOver | Accessibility specialist with AT | Any WCAG conformance statement; closes 4.1.3 | No assistive technology in this environment |
| HR-2 | Validate the citation loop and the ending behaviour with real participants | User researcher | Raising DDR-001/002/005 above Medium confidence; resolves C-5 | Participant research requires recruitment, consent and researcher judgement |
| HR-3 | State the accessibility target and the supported browser/device matrix | Product owner | Converts assumed gates into stated requirements | Not a technical determination |
| HR-4 | ~~Run `make setup` on an unrestricted network and confirm `make verify`~~ **RESOLVED** — build and verification now run here (10/10). Narrowed to: compare one passage per work against an *independent* printed edition | Product owner | Closes the remainder of GAP-004 | The build is no longer blocked; only the independent-edition comparison needs a person |
| HR-5 | Decide whether the product should ever be publicly deployed | Product owner | Any deployment readiness review | Out of this engagement's scope |
| HR-6 | Security review if the app is ever exposed beyond localhost | Security engineer | A security claim | No security specialist review was performed |
