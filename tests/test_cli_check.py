"""Tests for `stoic check`.

The command exists to answer one question empirically — *can this model cite
within the rules?* — so what matters is that its verdict tracks reality and
that a backend outage is never reported as a model that cites badly. Those are
different problems with different fixes, and conflating them is the same
defect the design audit caught in the web interface.
"""

from pathlib import Path

import pytest

from stoic import cli
from stoic.engine import Answer


class StubEngine:
    """Returns a scripted Answer per probe, in order."""

    def __init__(self, answers):
        self.answers = list(answers)
        self.asked = []

    def counsel(self, question, history=()):
        self.asked.append(question)
        return self.answers.pop(0)


def grounded_answer(n=2):
    return Answer(
        speaker="Stoic counsel",
        speaker_id="counsel",
        text="Start with what is yours to move [[meditations:4.7]].",
        grounded=True,
        citations=[{"n": i + 1, "reference": f"Meditations 4.{i}"} for i in range(n)],
    )


def unverified_answer():
    return Answer(
        speaker="Stoic counsel",
        speaker_id="counsel",
        text="Could not be verified.",
        grounded=False,
        withheld_reason="verification",
    )


def backend_down_answer():
    return Answer(
        speaker="Stoic counsel",
        speaker_id="counsel",
        text="Nothing is listening at http://localhost:11434/v1.",
        grounded=False,
        withheld_reason="backend",
    )


@pytest.fixture
def run_check(monkeypatch, capsys):
    """Run cmd_check against a stubbed engine and return (exit code, output)."""

    def _run(answers):
        engine = StubEngine(answers)
        monkeypatch.setattr(cli, "CorpusStore", type("S", (), {"open": staticmethod(lambda p: object())}))
        monkeypatch.setattr(cli, "StoicEngine", lambda store, settings: engine)
        monkeypatch.setattr(
            cli,
            "load_settings",
            lambda: type("S", (), {"corpus_path": Path("x"), "backend_label": "test-model"})(),
        )
        code = cli.cmd_check(None)
        return code, capsys.readouterr().out, engine

    return _run


def test_a_model_that_cites_correctly_every_time_passes(run_check):
    code, out, engine = run_check([grounded_answer() for _ in cli.PROBES])
    assert code == 0
    assert f"{len(cli.PROBES)}/{len(cli.PROBES)}" in out
    assert "doing the job" in out
    assert len(engine.asked) == len(cli.PROBES)


def test_a_model_that_never_cites_correctly_is_reported_unusable(run_check):
    code, out, _ = run_check([unverified_answer() for _ in cli.PROBES])
    assert code == 1
    assert f"0/{len(cli.PROBES)}" in out
    assert "Not usable" in out
    # The advice must point at the model, not at the corpus or the network.
    assert "Try a larger" in out


def test_one_withheld_answer_is_not_treated_as_a_broken_model(run_check):
    """A withheld answer is the guarantee working, not a fault to chase."""
    answers = [grounded_answer() for _ in cli.PROBES]
    answers[2] = unverified_answer()
    code, out, _ = run_check(answers)
    assert code == 0
    assert "working as" in out
    assert "Not usable" not in out


def test_an_unreachable_backend_is_never_reported_as_a_citation_failure(run_check):
    """The distinction the whole withheld_reason field exists to preserve.

    A model server that is down and a model that cites badly need completely
    different fixes. Reporting the first as the second sends someone to swap
    models when nothing was ever listening.
    """
    code, out, engine = run_check([backend_down_answer(), grounded_answer()])
    assert code == 1
    assert "could not reach the model" in out
    assert "never tested" in out
    assert "verification" not in out.lower()
    # It must stop at the first outage rather than burning the rest of the
    # probes against a backend that is plainly not there.
    assert len(engine.asked) == 1
