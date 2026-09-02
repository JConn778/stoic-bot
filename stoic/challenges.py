"""Daily challenges: the Stoics putting a question to you, rather than waiting.

Two things this module is careful about.

**The challenge must be grounded like everything else.** A challenge posed "by
the Stoics" is a claim about Stoic thought, so it rests on a retrieved passage
and cites it. What this module supplies is only the *form* of the question --
an inventory, a premeditation, an audit. Those forms are product design and are
not attributed to anyone; the substance comes from the corpus.

**A challenge that cannot be satisfied is a nag.** Pressing for a better answer
is worth doing only when the standard is real and reachable. So the standard is
engagement, not virtue: a specific, honest answer is accepted even when it is
short or unflattering, and only evasion is pressed. The number of presses is
capped, and the mechanical check below refuses to fire on anything but an
explicit non-answer.
"""

from __future__ import annotations

import datetime as _dt
import re
from dataclasses import dataclass

# How many times a response may be pressed before the challenge is let go.
MAX_PRESSES = 2


@dataclass(frozen=True)
class ChallengeForm:
    id: str
    # What shape of question this is. Neutral scaffolding, not a Stoic claim.
    shape: str
    # Guidance to the model on how to build this kind of challenge.
    instruction: str
    # What a serious answer to this form looks like, used when pressing.
    good_answer: str


FORMS: list[ChallengeForm] = [
    ChallengeForm(
        id="inventory",
        shape="an inventory of the day",
        instruction=(
            "Ask them to account for where their attention actually went today - "
            "not how they feel about it. Ask for specifics they can count: hours, "
            "occasions, the thing they reached for. Tie it to what the passage "
            "says about attention or time."
        ),
        good_answer="named, countable things they actually did today",
    ),
    ChallengeForm(
        id="premeditation",
        shape="a rehearsal of something not yet lost",
        instruction=(
            "Name something ordinary they rely on and ask them to think through "
            "losing it - not as a fear, as a rehearsal. Ask what would actually "
            "change and what would not."
        ),
        good_answer="a concrete thing named, and an honest account of what its loss would change",
    ),
    ChallengeForm(
        id="hypothetical",
        shape="a scenario to test a principle against",
        instruction=(
            "Put a specific, plausible situation to them and ask what they would "
            "do - not what a Stoic would do. Make the situation cost something "
            "either way, so the answer cannot be free."
        ),
        good_answer="a decision they would actually make, with the cost acknowledged",
    ),
    ChallengeForm(
        id="audit",
        shape="an audit of something they are already doing",
        instruction=(
            "Ask them to examine a commitment, habit or arrangement they are "
            "currently in, and say plainly what it is for. Press on whether the "
            "reason they give is the real one."
        ),
        good_answer="a real commitment named, and a reason that is not a slogan",
    ),
    ChallengeForm(
        id="retrospective",
        shape="an examination of a recent reaction",
        instruction=(
            "Ask them to take one specific reaction they had recently - an "
            "irritation, a flinch, a sulk - and separate what happened from what "
            "they added to it."
        ),
        good_answer="one identifiable incident, with the event and the judgement pulled apart",
    ),
    ChallengeForm(
        id="definition",
        shape="a test of a word they lean on",
        instruction=(
            "Take a word people use to explain themselves - 'busy', 'need', "
            "'unfair', 'have to' - and ask them to say what they mean by it in "
            "their own case, precisely enough that it could be checked."
        ),
        good_answer="a definition specific enough to be wrong",
    ),
]

# Themes the corpus can actually ground. Each is a retrieval query, not a claim.
THEMES: list[tuple[str, str]] = [
    ("attention", "time delay postpone present moment"),
    ("anger", "anger insult provoked revenge"),
    ("loss", "death loss mortal grief"),
    ("possessions", "wealth possessions fortune poverty"),
    ("fear", "fear future anxious danger"),
    ("desire", "desire craving restrain appetite"),
    ("duty", "duty work part social"),
    ("reputation", "reputation praise blame opinion of others"),
    ("control", "power control will choice externals"),
    ("judgement", "opinion judgment assent appearance"),
]


def query_for_theme(theme: str) -> str | None:
    """The retrieval query behind a theme name, so a reply can be judged
    against the same ground the challenge was built on."""
    for name, query in THEMES:
        if name == theme:
            return query
    return None


def _rotation() -> list[tuple[str, str]]:
    """Every (form, theme) pairing, in an order that spreads the themes evenly.

    The first version drew the form from one hash of the date and the theme from
    another, independently - which clumps. Over a sample month "reputation",
    "judgement" and "loss" each came up five times while "control" and "desire"
    came up once, and the same theme returned inside three days on ten
    occasions. Posed once a day that does not read as variety; it reads as a
    machine picking at random, which is what it was.

    So the themes simply take turns: day `i` gets theme `i % 10`, which spreads
    them perfectly - each one every tenth day, none ever twice running - and the
    form is stepped alongside so the pairing still changes.

    Every pairing appears once per cycle as long as `len(THEMES) + 1` and
    `len(FORMS)` share no factor. That holds at 10 and 6, and a test says so,
    because adding an eleventh theme would quietly break it: 12 and 6 share a
    factor, and the rotation would then reach ten of its sixty pairings.
    """
    themes = [theme for theme, _ in THEMES]
    return [
        (FORMS[(i + i // len(themes)) % len(FORMS)].id, themes[i % len(themes)])
        for i in range(len(themes) * len(FORMS))
    ]


ROTATION = _rotation()


# Below this an overlap is coincidence. "Should I buy a house? The mortgage
# worries me." scores zero against every theme; the ones that genuinely match
# score seven or eight.
THEME_FLOOR = 3


def theme_for(text: str) -> str | None:
    """Which theme this is about, or None if it is not about any of them.

    The themes are the only vocabulary this program has for what a piece of
    writing is *about*, and the lexicon already knows that "temper" and "angry"
    belong together even though they share no letters. That is what makes a
    journal searchable: two entries written weeks apart in different words are
    findable because they are about the same thing.
    """
    from stoic import lexicon

    words = set(lexicon.expand(text))
    if not words:
        return None
    best, score = None, 0
    for name, query in THEMES:
        overlap = len(words & set(lexicon.expand(query)))
        if overlap > score:
            best, score = name, overlap
    return best if score >= THEME_FLOOR else None


def for_date(
    day: _dt.date | None = None,
    recent: list[tuple[str, str]] | None = None,
) -> tuple[ChallengeForm, str, str]:
    """Pick the day's form and theme. Stable for a given date, different the next.

    Deterministic rather than random so that a challenge does not change when
    the page is reloaded, and so two people comparing notes on the same day are
    talking about the same question.

    `recent` is the (form, theme) pairings already worked through lately, newest
    first, from the journal. The rotation alone keeps sixty days between
    repeats; this covers the case it cannot see - somebody who answers most days
    for months, where the cycle comes round again. A pairing already answered is
    stepped over rather than posed twice.
    """
    day = day or _dt.date.today()
    avoid = set(recent or ())
    start = day.toordinal() % len(ROTATION)
    form_id, name = ROTATION[start]
    if avoid:
        for step in range(len(ROTATION)):
            candidate = ROTATION[(start + step) % len(ROTATION)]
            if candidate not in avoid:
                form_id, name = candidate
                break
    form = next(f for f in FORMS if f.id == form_id)
    return form, name, query_for_theme(name)


# Explicit non-answers. Deliberately narrow: a short reply can be an excellent
# one ("I doomscrolled for three hours"), so only outright refusals to engage
# are caught here. Everything else is a judgement, and goes to the model.
_EVASIONS = (
    r"i don'?t know",
    r"no idea",
    r"not sure",
    r"idk",
    r"nothing (?:much|really|special)?$",
    r"^n/?a$",
    r"^(?:the )?usual$",
    r"^same as (?:usual|always)$",
    r"^(?:ok|okay|fine|sure|yes|no|maybe|dunno)[.!]?$",
)
_EVASION_RE = re.compile("|".join(_EVASIONS), re.IGNORECASE)


# Questions ABOUT the challenge, as distinct from answers to it. A person who
# does not yet understand what is being asked cannot answer it, and treating
# their question as a bad answer punishes exactly the care you want from them.
#
# Deliberately narrow, in the same way _EVASIONS is. Every pattern here names
# the challenge or the asking of it ("you mean", "you asking", "the question"),
# because plenty of genuine answers are themselves questions — "What would I
# even do differently?" is engagement, not confusion, and must not land here.
_CLARIFYING = (
    r"\b(what|who|which|how)\s+do\s+you\s+mean\b",
    r"\bdo\s+you\s+mean\b",
    r"\bare\s+you\s+asking\b",
    r"\bwhen\s+you\s+(say|said|ask|asked)\b",
    r"\bcan\s+you\s+(clarify|rephrase|explain)\b",
    r"\bcould\s+you\s+(clarify|rephrase|explain)\b",
    r"\bnot\s+sure\s+what\s+(you|this|the\s+question)\b",
    r"\bwhat\s+(is|are)\s+(this|the)\s+(question|challenge)\b",
    r"\bis\s+(this|that)\s+(a\s+)?hypothetical\b",
    r"\bfor\s+context\b",
)
_CLARIFYING_RE = re.compile("|".join(_CLARIFYING), re.IGNORECASE)


def is_clarifying_question(text: str) -> bool:
    """True when someone is asking what the challenge means, not answering it.

    Requires an actual question mark as well as a phrase that refers to the
    asking. Both, so that a statement containing "when you said" — which is
    often the start of a real answer — is not mistaken for confusion.
    """
    stripped = text.strip()
    if "?" not in stripped:
        return False
    return bool(_CLARIFYING_RE.search(stripped))


def is_non_answer(text: str) -> bool:
    """True only for an explicit refusal to engage, not merely a short reply."""
    stripped = text.strip().rstrip(".!")
    if not stripped:
        return True
    if len(stripped.split()) > 12:
        return False
    return bool(_EVASION_RE.search(stripped))
