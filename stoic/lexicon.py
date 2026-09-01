"""A retrieval aid: everyday wording mapped to the vocabulary of the translations.

This is a search index, not a claim about doctrine. Someone writing "my boss
humiliated me in front of the team" shares almost no words with a Victorian
translation of Epictetus, so the raw query retrieves nothing useful. Each entry
below widens such a query toward the words these editions actually use.

Nothing here asserts what the Stoics taught. It only decides which passages get
read; what those passages say is then quoted from the corpus itself.
"""

from __future__ import annotations

from stoic.textutil import content_words

# trigger words (stem prefixes are matched) -> vocabulary used by the editions
CONCEPT_LEXICON: list[tuple[tuple[str, ...], tuple[str, ...]]] = [
    (
        ("anxious", "anxiety", "worry", "worried", "afraid", "fear", "dread", "panic", "nervous"),
        ("fear", "anxious", "future", "externals", "power", "will", "confidence", "danger"),
    ),
    (
        ("angry", "anger", "rage", "furious", "resentful", "irritated", "annoyed", "hate"),
        ("anger", "provoked", "insult", "injury", "wrong", "revenge", "gentle", "pardon"),
    ),
    (
        ("death", "dying", "died", "grief", "grieving", "mourn", "loss", "funeral", "bereaved"),
        ("death", "die", "mortal", "grief", "mourning", "lament", "nature", "return"),
    ),
    (
        ("money", "wealth", "rich", "poor", "poverty", "salary", "debt", "afford"),
        ("wealth", "riches", "poverty", "possessions", "fortune", "indifferent", "enough"),
    ),
    (
        ("insult", "criticism", "criticised", "criticized", "judged", "reputation",
         "embarrassed", "humiliated", "shame", "blamed", "disrespect"),
        ("reputation", "opinion", "praise", "blame", "censure", "shame", "revile", "contempt"),
    ),
    (
        ("control", "powerless", "helpless", "stuck", "cannot", "unable", "depends"),
        ("power", "control", "will", "choice", "externals", "our own", "not our own"),
    ),
    (
        ("procrastinate", "procrastination", "lazy", "discipline", "habit", "routine",
         "willpower", "putting", "avoid", "avoiding", "postpone", "postponing",
         "delay", "someday", "dragging", "stalling"),
        ("delay", "postpone", "habit", "exercise", "practice", "training", "resolve"),
    ),
    (
        ("desire", "craving", "want", "greed", "temptation", "addicted", "envy", "jealous"),
        ("desire", "aversion", "appetite", "restrain", "moderation", "temperance", "envy"),
    ),
    (
        ("friend", "friendship", "family", "marriage", "partner", "relationship", "lonely", "love"),
        ("friend", "friendship", "kinship", "neighbour", "fellow", "society", "affection"),
    ),
    (
        ("pain", "illness", "sick", "sickness", "disease", "injury", "body", "tired", "exhausted"),
        ("pain", "disease", "sickness", "body", "endure", "bear", "health"),
    ),
    (
        ("luck", "unlucky", "unfair", "misfortune", "fate", "random", "chance", "why me"),
        ("fortune", "fate", "chance", "providence", "nature", "universe", "whole"),
    ),
    (
        ("purpose", "meaning", "pointless", "duty", "work", "job", "career", "should"),
        ("duty", "office", "nature", "reason", "social", "common", "work", "part"),
    ),
    (
        ("time", "busy", "distracted", "rushed", "wasting", "hurry", "later", "someday"),
        ("time", "brief", "span", "life", "hasten", "delay", "present", "moment"),
    ),
    (
        ("decision", "choice", "choose", "deciding", "dilemma", "torn", "unsure"),
        ("choice", "will", "judgment", "assent", "deliberate", "reason", "right"),
    ),
    (
        ("failure", "failed", "mistake", "regret", "guilt", "ashamed", "wrong"),
        ("error", "fault", "amend", "correct", "ignorance", "progress", "again"),
    ),
    (
        ("change", "uncertainty", "unknown", "future", "plan", "unpredictable"),
        ("change", "nature", "flux", "providence", "accept", "welcome", "whatever"),
    ),
]


def expand(query: str) -> list[str]:
    """Return the user's own content words plus any triggered vocabulary."""
    words = content_words(query)
    expanded: list[str] = list(words)
    seen = set(words)

    for triggers, vocabulary in CONCEPT_LEXICON:
        if not _triggered(words, triggers):
            continue
        for term in vocabulary:
            for token in term.split():
                if token not in seen:
                    seen.add(token)
                    expanded.append(token)
    return expanded


# Only these endings count as the same word. A looser prefix rule fires
# "control" on "kubernetes controller", which is exactly the kind of false
# match that drags irrelevant passages into a turn.
_INFLECTIONS = ("", "s", "d", "ed", "es", "ing", "ly")


def _triggered(words: list[str], triggers: tuple[str, ...]) -> bool:
    vocabulary = {
        trigger + suffix for trigger in triggers for suffix in _INFLECTIONS
    }
    return any(word in vocabulary for word in words)
