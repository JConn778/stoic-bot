# Capability and Tool Matrix

Engagement PPD-001, baseline `4a24e45`. "Available" means used in this
engagement and evidenced; anything else narrows the conclusion.

| Capability | Status | Evidence / limitation |
|---|---|---|
| Repository & project documentation | Available | Full source inspected |
| Product requirements | **Absent** | None exist. Objectives are hypothesis (ASM-001) |
| User research / analytics / support evidence | **Absent** | None exist. No participant research is possible here (human authority) |
| Prior design decision records | **Absent** | No ADRs; decisions reconstructed from code and commits |
| External authoritative research | **Blocked** | w3.org, MDN unreachable (`000` at egress proxy). `WebSearch` returns snippets only; full spec text cannot be fetched or quoted (ASM-004) |
| Browser automation | Available | Chromium 1194 via Playwright, headless |
| Rendered preview of the real app | **Partial** | Runs only against the fixture corpus and a stub model provider (ASM-003) |
| Automated accessibility tooling (axe etc.) | **Absent** | No scanner installed; no package registry guarantee. Audit is manual + code inspection + measurement |
| Contrast measurement | Available | Computed from tokens by script; results in `05` |
| Screen-reader testing | **Absent** | No AT available in this environment. NVDA/JAWS/VoiceOver verification is human-expert review |
| Physical device testing | **Absent** | Emulated viewports only |
| Performance measurement | **Absent** | No profiling; no performance claims will be made |
| Security / privacy review tooling | **Absent** | Out of audited scope; no security claim will be made |
| Test accounts / roles / permissions | **Not applicable** | Product has no auth, no roles, single local user |
| Localization | **Not applicable** | Single locale (`lang="en"`), no i18n framework present |
| CI / release policy | Available | GitHub Actions, 4-version matrix, green on baseline |
| Monitoring / telemetry | **Absent** | None instrumented |
| Qualified human reviewers | **Absent** | None identified. Not assumed (see `12`) |

## Consequences for the conclusion
- No claim of WCAG **conformance** can be issued — conformance requires AT
  verification and human judgement that is unavailable here. Findings are
  bounded to what code inspection, measurement, and rendered checks establish.
- No claim of cross-browser compatibility beyond Chromium.
- No performance, security, or scalability claim.
- No production-ready claim beyond what `production-readiness-review` returns
  for this scope.
- Rendered evidence is bounded to fixture data; behaviour with a real corpus
  and a real model is **untested here**.
