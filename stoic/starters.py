"""The openings offered on the rail, in both the served app and the phone build.

Three rules, each of them a correction of what was here before.

**General, not particular.** The first set described situations: a co-founder
taking credit in front of the board, a promotion given to someone else. Written
that way an opening is only useful to whoever happens to be living it that week;
everyone else reads it as somebody else's problem and types nothing. These name
a *state* instead - angry, afraid, putting something off - because a state is
something you can recognise in yourself on an ordinary day, and the particulars
are then yours to supply. Bringing your own specifics is the point; the opening
only has to get you as far as the first sentence.

**The same ones every time.** The rail used to hold twelve and shuffle four into
view. Novelty is the wrong instinct here: these are meant to become familiar, a
short standing list you can run down when something is off and you cannot yet
name it. A question you have seen before and skipped is not a failure - it is
the one you were not ready for.

**Grounded in what the corpus can answer.** Each was checked against the actual
retrieval before being put here, not chosen because it sounded well. The corpus
is Epictetus and Marcus Aurelius, so these track what those two write about
directly: control, anger, reputation, fear, attention, loss, discontent. An
opening the texts cannot meet would produce a withheld answer, which is a poor
way to begin.
"""

from __future__ import annotations

# Ordered roughly as a day tends to go wrong: something is out of your hands,
# someone has angered you, you mind what they think, you are afraid, you are
# avoiding something, you have lost something, or nothing is wrong at all.
STARTERS: list[str] = [
    "What is actually mine to control here?",
    "I'm angry and it isn't fading.",
    "I care too much what other people think.",
    "I'm afraid of something that hasn't happened.",
    "What am I putting off, and why?",
    "I'm grieving and I don't know how to carry it.",
    "Nothing is wrong and I still feel restless.",
]
