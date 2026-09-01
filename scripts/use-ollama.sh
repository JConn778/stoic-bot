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

# 1. Is Ollama installed and running? -----------------------------------------
command -v ollama >/dev/null 2>&1 || fail \
  "Ollama is not installed. Get it from https://ollama.com then run this again."
ok "ollama is installed"

if ! curl -sf -m 3 http://localhost:11434/api/tags >/dev/null 2>&1; then
  echo "${dim}  Ollama is installed but not answering. Starting it…${off}"
  # The desktop app usually runs it already; this covers a bare CLI install.
  (ollama serve >/dev/null 2>&1 &)
  for _ in 1 2 3 4 5 6 7 8 9 10; do
    curl -sf -m 2 http://localhost:11434/api/tags >/dev/null 2>&1 && break
    sleep 1
  done
  curl -sf -m 2 http://localhost:11434/api/tags >/dev/null 2>&1 || fail \
    "Could not reach Ollama at localhost:11434. Open the Ollama app, then re-run."
fi
ok "ollama is running on localhost:11434"

# 2. Is the model pulled? ------------------------------------------------------
if ! ollama list 2>/dev/null | awk 'NR>1 {print $1}' | grep -qx "$MODEL"; then
  echo "${dim}  $MODEL is not downloaded yet. Pulling it — this is the slow part.${off}"
  ollama pull "$MODEL" || fail "Could not pull $MODEL. Check the name at https://ollama.com/library"
fi
ok "$MODEL is available"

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
