"""The version has exactly one source, and this is what keeps it that way.

`pyproject.toml` no longer states a version - it reads `stoic.__version__` via
setuptools' dynamic version support. That wiring is declarative and easy to
get subtly wrong (a typo in the attr path, a stale build leaving the old
number cached), so this exercises it rather than re-reading the same file by
hand: it asks the installed package's own metadata what version it thinks it
is, and checks that against the value the app itself reports.
"""

from __future__ import annotations

import importlib.metadata

import stoic


def test_the_installed_package_agrees_with_the_module():
    """If these ever disagree, `pyproject.toml`'s dynamic wiring has broken -
    most likely a stale `pip install -e .` from before this was set up."""
    assert importlib.metadata.version("stoic-bot") == stoic.__version__


def test_it_looks_like_a_version():
    """Loose on purpose - this guards against an empty string or a stray
    object, not against a particular numbering scheme."""
    parts = stoic.__version__.split(".")
    assert len(parts) == 3
    assert all(part.isdigit() for part in parts)
