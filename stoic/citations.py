"""Mechanical enforcement of the grounding rule.

The model is told to cite, but telling is not enough: this module checks. Every
answer is parsed for citation markers and quotations, and each is verified
against the passages that were actually retrieved for that turn. A marker
naming a passage that was not retrieved, or a quotation whose words do not
appear in the passage it is attributed to, is a hard violation - the answer is
sent back for repair, and if it fails again the user is told the texts do not
support an answer rather than shown an unverifiable one.

This is what makes the citations trustworthy: they are checked against the
corpus, not taken on the model's word.
"""

from __future__ import annotations

import re
from typing import Sequence
from dataclasses import dataclass, field

from stoic.corpus.models import Passage
from stoic.textutil import normalize_for_match

# The model cites a passage by its exact corpus id: [[meditations:4.7]].
MARKER_RE = re.compile(r"\[\[([a-z_]+:[0-9]+(?:\.[0-9]+)*(?:/[0-9]+)?)\]\]")

# Near misses, for normalisation before validation. Smaller models reliably get
# the *reference* right and the *syntax* slightly wrong - single brackets, a
# stray space, or the printed label instead of the id. Parsing leniently costs
# nothing, because the id it produces is still checked against the passages
# actually supplied: normalisation can only ever turn a marker into a
# candidate, never into permission.
LOOSE_ID_RE = re.compile(
    r"\[\[?\s*([a-z_]+)\s*:\s*([0-9]+(?:\.[0-9]+)*(?:/[0-9]+)?)\s*\]?\]",
    re.IGNORECASE,
)
LOOSE_LABEL_RE = re.compile(r"\[\[?\s*([A-Z][A-Za-z.' ]{2,30}?)\s+([0-9]+(?:\.[0-9]+)*)\s*\]?\]")

# Quotation spans. Only quotes of real length are checked, so that scare quotes
# and single borrowed words do not trip the verifier.
QUOTE_RE = re.compile(r"[\"“]([^\"“”]{12,600})[\"”]")
MIN_QUOTED_WORDS = 6

# A paragraph longer than this that carries no citation is treated as an
# ungrounded assertion.
UNCITED_PARAGRAPH_WORDS = 28

HARD = "hard"
SOFT = "soft"


@dataclass(frozen=True)
class Violation:
    kind: str
    severity: str
    detail: str

    def __str__(self) -> str:
        return self.detail


@dataclass
class ValidationResult:
    violations: list[Violation] = field(default_factory=list)
    cited_ids: list[str] = field(default_factory=list)

    @property
    def hard_violations(self) -> list[Violation]:
        return [v for v in self.violations if v.severity == HARD]

    @property
    def ok(self) -> bool:
        return not self.hard_violations

    def repair_instructions(self) -> str:
        lines = [
            "Your previous answer failed verification against the corpus. "
            "Fix every point below and reply with the corrected answer only."
        ]
        for violation in self.violations:
            lines.append(f"- {violation.detail}")
        lines.append(
            "Cite only the passage ids supplied in this turn's SOURCES block, "
            "quote only wording that appears verbatim in those passages, and "
            "drop any claim you cannot ground in them."
        )
        return "\n".join(lines)


def normalize_markers(text: str, allowed: dict[str, Passage]) -> str:
    """Rewrite near-miss citation syntax into canonical markers.

    Only rewrites when the result names a passage that was actually supplied
    this turn, so this loosens parsing without loosening the guarantee.
    """
    if not allowed:
        return text

    by_label = {p.reference.lower(): pid for pid, p in allowed.items()}

    def from_id(match: re.Match) -> str:
        candidate = f"{match.group(1).lower()}:{match.group(2)}"
        return f"[[{candidate}]]" if candidate in allowed else match.group(0)

    def from_label(match: re.Match) -> str:
        label = f"{match.group(1).strip()} {match.group(2)}".lower()
        pid = by_label.get(label)
        return f"[[{pid}]]" if pid else match.group(0)

    text = LOOSE_ID_RE.sub(from_id, text)
    return LOOSE_LABEL_RE.sub(from_label, text)


def extract_markers(text: str) -> list[str]:
    """Every passage id cited in `text`, in order of first appearance."""
    seen: list[str] = []
    for match in MARKER_RE.finditer(text):
        pid = match.group(1)
        if pid not in seen:
            seen.append(pid)
    return seen


def strip_markers(text: str) -> str:
    return normalize_spaces(MARKER_RE.sub("", text))


def normalize_spaces(text: str) -> str:
    text = re.sub(r"[ \t]{2,}", " ", text)
    text = re.sub(r" +([.,;:!?])", r"\1", text)
    return text.strip()


def _quoted_spans(text: str) -> list[str]:
    spans = []
    for match in QUOTE_RE.finditer(text):
        quote = match.group(1).strip()
        if len(quote.split()) >= MIN_QUOTED_WORDS:
            spans.append(quote)
    return spans


def validate(
    text: str,
    allowed: dict[str, Passage],
    *,
    corpus_has: set[str] | None = None,
    require_citations: bool = True,
    also_quotable: Sequence[str] = (),
) -> ValidationResult:
    """Check one model answer against the passages retrieved for its turn.

    `allowed` maps passage id -> Passage for everything the model was shown.
    `corpus_has` optionally lists ids that exist in the corpus but were not
    retrieved, which produces a more useful repair message.

    `also_quotable` is text that may be quoted but never cited: in practice the
    person's own words, from earlier in this conversation or from the journal.
    Quoting somebody back to themselves is ordinary conversation, and without
    this it would be a hard failure - the quotation checker would look for
    their sentence in Epictetus, not find it, and withhold the answer.

    It widens nothing about Stoic claims. Markers still resolve only against
    `allowed`, so no journal entry can become a source for a claim about Stoic
    teaching; the guarantee is untouched. All this decides is whether a pair of
    quotation marks has to be found in the corpus or may be found in something
    the person actually said.
    """
    text = normalize_markers(text, allowed)
    result = ValidationResult()
    markers = extract_markers(text)
    result.cited_ids = [m for m in markers if m in allowed]
    seen_bad: set[str] = set()

    for pid in markers:
        if pid in allowed:
            continue
        seen_bad.add(pid)
        if corpus_has is not None and pid in corpus_has:
            result.violations.append(
                Violation(
                    kind="uncontexted_citation",
                    severity=HARD,
                    detail=(
                        f"You cited [[{pid}]], which exists but was not among the "
                        "passages retrieved for this turn. You may only cite "
                        "passages from the SOURCES block."
                    ),
                )
            )
        else:
            result.violations.append(
                Violation(
                    kind="fabricated_citation",
                    severity=HARD,
                    detail=(
                        f"You cited [[{pid}]], which does not exist in the corpus. "
                        "Remove it."
                    ),
                )
            )

    # Citation-shaped text that survived normalisation names a passage that was
    # not supplied. Left unflagged it would simply vanish from the rendered
    # answer, turning a bad citation into an invisible one - so it is reported
    # as the failed citation it is. Only the unambiguous `work:locus` shape is
    # treated this way; nothing in ordinary prose looks like that.
    for match in LOOSE_ID_RE.finditer(text):
        candidate = f"{match.group(1).lower()}:{match.group(2)}"
        if candidate in allowed or candidate in seen_bad:
            continue
        seen_bad.add(candidate)
        result.violations.append(
            Violation(
                kind=(
                    "uncontexted_citation"
                    if corpus_has is not None and candidate in corpus_has
                    else "fabricated_citation"
                ),
                severity=HARD,
                detail=(
                    f"You wrote {match.group(0)}, which does not name a passage from "
                    "this turn's SOURCES block. Cite only what you were given, using "
                    "the exact [[work:locus]] form."
                ),
            )
        )

    # Quotations must appear verbatim in some passage the model was given.
    haystacks = [normalize_for_match(p.text) for p in allowed.values()]
    haystacks.extend(normalize_for_match(said) for said in also_quotable if said)
    for quote in _quoted_spans(text):
        needle = normalize_for_match(quote)
        if not any(needle in hay for hay in haystacks):
            result.violations.append(
                Violation(
                    kind="unverified_quotation",
                    severity=HARD,
                    detail=(
                        f'You put quotation marks around "{quote[:90]}…", but that '
                        "wording does not appear in any supplied passage. Either "
                        "quote the passage exactly or paraphrase without quotes."
                    ),
                )
            )

    # A citation is required per CLAIM, not per message.
    #
    # This used to be two checks: a soft warning on any long paragraph without a
    # marker, and a hard failure if the whole answer cited nothing at all. That
    # pair contradicted the rule the model is actually given, which ends: "The
    # citation requirement applies to claims about Stoic philosophy, not to
    # plain conversation." The model was told it could converse, did so, and was
    # then withheld for it — so replying to what someone said about their own
    # life produced a refusal.
    #
    # It was also weaker than it looked: an answer citing one passage could make
    # three unsourced claims about Stoic thought and pass, because the only
    # per-paragraph check was soft. Requiring the citation where the claim is
    # made is stricter where it matters and silent where it should be.
    if require_citations:
        for paragraph in _paragraphs(text):
            if MARKER_RE.search(paragraph):
                continue
            if not makes_doctrinal_claim(paragraph):
                continue
            if _is_exempt(paragraph):
                continue
            result.violations.append(
                Violation(
                    kind="uncited_claim",
                    severity=HARD,
                    detail=(
                        "This states a position as Stoic teaching with no "
                        f'citation: "{paragraph[:110]}…". Cite the passage it '
                        "rests on, or say it as your own reading rather than "
                        "as what the Stoics held."
                    ),
                )
            )
    return result


# Wording that presents something as Stoic teaching rather than as the speaker's
# own reading of the person in front of them. Deliberately narrow and explicit,
# in the same style as challenges.is_non_answer: it names the act of
# attributing. "What you're describing sounds like managing other people's
# estimate of you" is the speaker thinking with someone and needs no citation;
# "the Stoics held that reputation is indifferent" is a claim about the texts
# and does.
#
# A false negative here is not a hole in the guarantee. Every marker is still
# checked against the passages supplied this turn, and every quotation against
# the text it is attributed to; those run unconditionally and catch invention.
# This check is about sourcing an assertion, not about preventing fabrication.
_DOCTRINAL = (
    r"\bthe\s+stoics?\b",
    r"\bstoicism\b",
    r"\bstoic\s+(philosophy|thought|view|doctrine|teaching|position|tradition)\b",
    r"\b(epictetus|marcus|aurelius|seneca|zeno|chrysippus|cleanthes)\b[^.?!]{0,40}?"
    r"\b(said|says|wrote|writes|held|holds|taught|teaches|argued|argues|"
    r"believed|believes|thought|thinks|calls|called|insists|insisted)\b",
    r"\baccording\s+to\b",
    r"\bin\s+the\s+(meditations|discourses|enchiridion|encheiridion)\b",
    r"\bas\s+(he|she|they)\s+(put|puts|wrote|writes|says|said)\s+it\b",
    r"\b(he|she|they)\s+(wrote|writes)\b",
)
_DOCTRINAL_RE = re.compile("|".join(_DOCTRINAL), re.IGNORECASE)


def makes_doctrinal_claim(paragraph: str) -> bool:
    """True when a paragraph asserts something as Stoic teaching.

    What it must NOT catch is ordinary conversation about the person's own
    situation, which the grounding rule explicitly permits and which a citation
    would only make stilted.
    """
    return bool(_DOCTRINAL_RE.search(paragraph))


def _paragraphs(text: str) -> list[str]:
    return [p.strip() for p in re.split(r"\n\s*\n", text) if p.strip()]


_EXEMPT_HINTS = (
    "surviving",
    "do not address",
    "does not address",
    "no passage",
    "cannot ground",
    "outside what",
    "?",
)


def _is_exempt(paragraph: str) -> bool:
    """Questions back to the user and honest-limitation statements need no citation."""
    lowered = paragraph.lower()
    if paragraph.rstrip().endswith("?"):
        return True
    return any(hint in lowered for hint in _EXEMPT_HINTS)


# ------------------------------------------------------------------ rendering


@dataclass
class RenderedAnswer:
    text: str  # markers replaced by [1], [2], … in order of appearance
    citations: list[dict]  # the referenced passages, in the same order


def render(
    text: str, allowed: dict[str, Passage], order: list[str] | None = None
) -> RenderedAnswer:
    """Replace passage-id markers with numbered references for display.

    The citation body never appears inline: the answer keeps a compact marker,
    and the passage, its reference and its source link travel alongside.

    Pass `order` - a list this mutates - to number across several calls. An
    answer rendered a paragraph at a time as it streams must keep counting: the
    third passage cited is [3] whether or not it appears in the first paragraph.
    """
    order = [] if order is None else order

    def substitute(match: re.Match) -> str:
        pid = match.group(1)
        if pid not in allowed:
            return ""  # validation rejects these; belt and braces for rendering
        if pid not in order:
            order.append(pid)
        return f"[{order.index(pid) + 1}]"

    rendered = normalize_spaces(MARKER_RE.sub(substitute, text))
    citations = []
    for index, pid in enumerate(order, start=1):
        passage = allowed[pid]
        citations.append({"n": index, **passage.as_dict()})
    return RenderedAnswer(text=rendered, citations=citations)
