#!/usr/bin/env bash
# Point Stoic-bot at a model running on this machine, and check it works.
#
# Writes .env with STOIC_* only. Nothing here is exported to your shell, set on
# your system, or named ANTHROPIC_* — so this cannot affect signing in to any
# Anthropic app. That is the whole reason it is a file and not an export.
#
#   bash scripts/use-ollama.sh              # uses llama3.1:8b
#   bash scripts/use-ollama.sh qwen2.5:14b  # or name your own

set -uo pipefail

MODEL="${1:-llama3.1:8b}"
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
ENV_FILE="$ROOT/.env"

bold=$(tput bold 2>/dev/null || printf '')
red=$(tput setaf 1 2>/dev/null || printf '')
green=$(tput setaf 2 2>/dev/null || printf '')
dim=$(tput dim 2>/dev/null || printf '')
off=$(tput sgr0 2>/dev/null || printf '')

fail() { printf '%s✗%s %s\n' "$red" "$off" "$*"; exit 1; }
ok()   { printf '%s✓%s %s\n' "$green" "$off" "$*"; }

echo
echo "${bold}Pointing Stoic-bot at Ollama${off}"
echo

# 1. Is the Ollama SERVER answering? -------------------------------------------
# Deliberately not `command -v ollama`. The `ollama` command is an optional
# convenience symlink; declining it is a perfectly reasonable way to keep the
# install small, and the server still runs. What matters is the port.
serving() { curl -sf -m 3 http://localhost:11434/api/tags >/dev/null 2>&1; }

if ! serving; then
  if command -v ollama >/dev/null 2>&1; then
    echo "${dim}  Ollama is installed but not answering. Starting it…${off}"
    (ollama serve >/dev/null 2>&1 &)
    for _ in 1 2 3 4 5 6 7 8 9 10; do serving && break; sleep 1; done
  fi
fi
if ! serving; then
  echo "${red}✗${off} Nothing is answering at localhost:11434."
  echo
  echo "  Open the Ollama app (it runs in the menu bar) and wait for it to"
  echo "  finish starting, then run this again."
  echo
  echo "  ${dim}If you have not installed it yet: https://ollama.com${off}"
  exit 1
fi
ok "Ollama is answering on localhost:11434"

# 2. Is the model pulled? ------------------------------------------------------
# Asked over the API so this works whether or not the CLI symlink exists.
# Parsed rather than grepped: matching "name":"x" against the raw body depends
# on the server emitting compact JSON, which is not promised.
have_model() {
  curl -sf -m 5 http://localhost:11434/api/tags 2>/dev/null | python3 -c "
import json, sys
try:
    names = {m.get('name','') for m in json.load(sys.stdin).get('models', [])}
except Exception:
    sys.exit(1)
# A tag-less name matches its :latest form, the way ollama itself treats it.
want = '$MODEL'
sys.exit(0 if want in names or f'{want}:latest' in names else 1)
"
}
if ! have_model; then
  echo "${dim}  $MODEL is not downloaded yet. This is the slow part — several GB.${off}"
  if command -v ollama >/dev/null 2>&1; then
    ollama pull "$MODEL" || fail "Could not pull $MODEL. Check https://ollama.com/library"
  else
    # No CLI: pull over the API, rendering the progress stream as it arrives.
    #
    # This previously ended in `tail -1`, which waits for end-of-stream before
    # printing anything at all — so a multi-gigabyte download showed a blank
    # line for ten minutes and looked hung. A progress display that only
    # appears once the work is finished is worse than none: it tells you to
    # kill something that is working.
    echo "${dim}  (pulling over the API, since the ollama command is not installed)${off}"
    curl -sN -m 7200 http://localhost:11434/api/pull \
      -d "{\"name\":\"$MODEL\"}" 2>/dev/null \
      | python3 -u -c '
import json, sys

last = ""
for line in sys.stdin:
    line = line.strip()
    if not line:
        continue
    try:
        msg = json.loads(line)
    except ValueError:
        continue
    if msg.get("error"):
        sys.stderr.write("\n  " + str(msg["error"]) + "\n")
        sys.exit(1)
    status = msg.get("status", "")
    total, done = msg.get("total"), msg.get("completed")
    if total and done:
        text = "  %s  %d%%  of %.1f GB" % (status, done * 100 // total, total / 1e9)
    else:
        text = "  " + status
    if text != last:
        # \r keeps it to one line that updates, rather than thousands of lines.
        sys.stdout.write("\r" + text.ljust(58))
        sys.stdout.flush()
        last = text
sys.stdout.write("\n")
'
    have_model || fail \
      "Could not pull $MODEL. Check the name at https://ollama.com/library"
  fi
fi
ok "$MODEL is available"

# Models live in ~/.ollama/models, never beside the app bundle, so where you
# keep the app has no bearing on this several-GB download.
if [ -d "$HOME/.ollama/models" ]; then
  echo "${dim}  models are in ~/.ollama/models ($(du -sh "$HOME/.ollama/models" 2>/dev/null | cut -f1))${off}"
fi

# 3. Write .env ----------------------------------------------------------------
if [ -f "$ENV_FILE" ]; then
  STAMP=$(date +%Y%m%d-%H%M%S)
  cp "$ENV_FILE" "$ENV_FILE.bak-$STAMP"
  echo "${dim}  existing .env backed up to .env.bak-$STAMP${off}"
fi

cat > "$ENV_FILE" <<EOF
# Written by scripts/use-ollama.sh. Only STOIC_* variables, only this file.
# Nothing here is exported to your shell or set on your system.
STOIC_PROVIDER=local
STOIC_BASE_URL=http://localhost:11434/v1
STOIC_MODEL=$MODEL

# A local model is slower and gets an extra chance to fix a bad citation.
STOIC_TIMEOUT=300
STOIC_REPAIR_ATTEMPTS=2
STOIC_PARALLEL_VOICES=1
EOF
ok "wrote .env  →  $MODEL via localhost:11434"

# 4. Is there a corpus to cite? ------------------------------------------------
if [ ! -f "$ROOT/data/corpus.sqlite3" ]; then
  echo
  echo "${dim}No corpus yet — building it (about a second).${off}"
  (cd "$ROOT" && python3 -m stoic.ingest build) || fail "Corpus build failed."
fi
ok "corpus is present"

# 5. Prove it works ------------------------------------------------------------
echo
echo "${bold}Now testing whether $MODEL can cite within the rules…${off}"
echo "${dim}Four real questions. A local model takes a minute or two.${off}"
echo
cd "$ROOT" && exec python3 -m stoic.cli check
