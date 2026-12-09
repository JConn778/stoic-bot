#!/usr/bin/env bash
# Regenerate lantern/site/ from the committed transcripts in lantern/examples/.
#
# Run from the repository root:   bash lantern/build.sh
#
# Stock bash and python3 (standard library plus this repository's own `stoic`
# package). No installs, no network, no model calls, no secrets; safe to run
# any number of times. Exits non-zero - and leaves the previous site in place -
# if any example's citations no longer pass stoic/citations.py.
set -euo pipefail

cd "$(dirname "${BASH_SOURCE[0]}")/.."
PYTHONPATH=. python3 -B lantern/build.py
