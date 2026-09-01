"""Guard the one Python-version trap this project actually hit.

Every module here starts with `from __future__ import annotations`, which turns
annotations into strings and makes `X | None` harmless at import time on old
Pythons. That is true for ordinary code — and false for Pydantic, which
evaluates those strings at runtime to build its validators. On Python 3.9, the
version macOS still ships, evaluating "str | None" raises TypeError and the web
interface will not start at all.

The failure is invisible to reading the file, invisible to linting, and
invisible to the test suite on a modern interpreter: the models import fine on
3.10+ regardless. So it is checked at the source level instead.
"""

import ast
import pathlib

import pytest

SERVER = pathlib.Path(__file__).resolve().parent.parent / "stoic" / "server.py"


def _pydantic_models(tree):
    for node in ast.walk(tree):
        if isinstance(node, ast.ClassDef) and any(
            isinstance(b, ast.Name) and b.id == "BaseModel" for b in node.bases
        ):
            yield node


def _uses_pep604(annotation):
    """True if the annotation contains an `X | Y` union anywhere."""
    return any(
        isinstance(n, ast.BinOp) and isinstance(n.op, ast.BitOr)
        for n in ast.walk(annotation)
    )


def test_request_models_avoid_pep604_unions():
    tree = ast.parse(SERVER.read_text(encoding="utf-8"))
    models = list(_pydantic_models(tree))
    assert models, "no Pydantic models found — has server.py been restructured?"

    offenders = [
        f"{model.name}.{stmt.target.id}"
        for model in models
        for stmt in model.body
        if isinstance(stmt, ast.AnnAssign)
        and isinstance(stmt.target, ast.Name)
        and _uses_pep604(stmt.annotation)
    ]
    assert not offenders, (
        "Pydantic evaluates annotations at runtime, so these break on Python 3.9 "
        f"even with `from __future__ import annotations`: {offenders}. "
        "Use typing.Optional[X] / typing.Union[X, Y] in request models."
    )


def test_the_models_still_validate_what_they_should():
    """The rewrite must not have loosened anything."""
    pytest.importorskip("pydantic")
    from stoic.server import ChallengeReplyRequest

    ok = ChallengeReplyRequest(challenge="c", answer="a")
    assert ok.theme is None

    with_theme = ChallengeReplyRequest(challenge="c", answer="a", theme="focus")
    assert with_theme.theme == "focus"

    from pydantic import ValidationError

    with pytest.raises(ValidationError):
        ChallengeReplyRequest(challenge="c", answer="a", theme="x" * 41)
