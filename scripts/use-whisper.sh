#!/usr/bin/env bash
# Give Stoic-bot ears: fetch a whisper model so it can hear you speak.
#
# Nothing about this reaches the network except the one model download, and the
# audio never does at all — whisper.cpp runs on this machine, which is the whole
# reason it is here rather than the browser's own speech recognition.
#
#   bash scripts/use-whisper.sh            # base.en, about 150MB
#   bash scripts/use-whisper.sh small.en   # better, about 500MB, slower
#   bash scripts/use-whisper.sh tiny.en    # quick and noticeably worse

set -uo pipefail

MODEL="${1:-base.en}"
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

bold=$(tput bold 2>/dev/null || printf '')
red=$(tput setaf 1 2>/dev/null || printf '')
green=$(tput setaf 2 2>/dev/null || printf '')
dim=$(tput dim 2>/dev/null || printf '')
off=$(tput sgr0 2>/dev/null || printf '')

fail() { printf '%s✗%s %s\n' "$red" "$off" "$*"; exit 1; }
ok()   { printf '%s✓%s %s\n' "$green" "$off" "$*"; }

echo
echo "${bold}Giving Stoic-bot ears${off}"
echo

# 1. The library. ---------------------------------------------------------------
# Installed into whatever Python is running, which under `make serve` is the
# project's own .venv. Nothing is installed system-wide and nothing is exported.
if python3 -c "import pywhispercpp" 2>/dev/null; then
  ok "pywhispercpp is installed"
else
  echo "  Installing pywhispercpp (whisper.cpp, compiled, no PyTorch)…"
  python3 -m pip install --quiet pywhispercpp \
    || fail "pip could not install pywhispercpp.
  If you are outside the project's virtual environment, activate it first:
      source .venv/bin/activate"
  ok "pywhispercpp installed"
fi

# 2. The model. -----------------------------------------------------------------
DEST="$(python3 -c "from stoic.listen import model_file; print(model_file('$MODEL'))" 2>/dev/null)"
[ -n "$DEST" ] || fail "could not work out where models are kept"

if [ -f "$DEST" ]; then
  ok "$MODEL is already here"
else
  SIZE="$(du -h "$DEST" 2>/dev/null | cut -f1)"
  echo "  Downloading $MODEL. This is the slow part, and it happens once."
  echo "  ${dim}It is saved outside this folder, so updating Stoic-bot does not"
  echo "  delete it: $DEST${off}"
  python3 - "$MODEL" <<'PY' || fail "the download did not finish"
import sys
from pywhispercpp.utils import download_model
download_model(sys.argv[1])
PY
  [ -f "$DEST" ] || fail "the model is still not at $DEST"
  ok "$MODEL downloaded"
fi

# 3. Prove it loads. ------------------------------------------------------------
python3 - "$MODEL" <<'PY' || fail "the model is there but would not load"
import sys
from stoic.listen import open_transcriber
if open_transcriber(sys.argv[1]) is None:
    raise SystemExit(1)
PY
ok "the model loads"

echo
echo "${bold}Done.${off} Run ${bold}make serve${off} and the microphone will be there."
echo "${dim}To turn it off again without deleting anything, put STOIC_LISTEN=off in .env.${off}"
echo
