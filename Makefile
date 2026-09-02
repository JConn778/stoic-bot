.PHONY: install setup corpus verify stats sample serve check journal doctor doctor-fix ollama whisper test clean

install:
	python3 -m pip install -e ".[dev]"

# The one to run. Builds the corpus, then ALWAYS verifies it - including when
# the build reported problems, which is exactly when the report matters most.
# (`make corpus && make verify` would skip the report in that case.)
setup:
	-@python3 -m stoic.ingest build
	@echo
	@python3 -m stoic.ingest verify

# Clones the public-domain source editions and builds data/corpus.sqlite3.
# Needs github.com on the first run; clones are cached in ~/.cache/stoic-bot.
corpus:
	python3 -m stoic.ingest build

verify:
	python3 -m stoic.ingest verify

stats:
	python3 -m stoic.ingest stats

# Print passages beside their sources so a person can confirm the numbering.
# `verify` proves the corpus is structurally sound; only this can establish
# that a passage really sits at the reference it claims.
# Override the sample with:  make sample SEED=7 COUNT=12
SEED ?= 1
COUNT ?= 8
sample:
	@python3 -m stoic.ingest sample --seed $(SEED) --count $(COUNT)

serve:
	python3 -m stoic.server

# Does the configured model actually cite within the rules? Runs four real
# turns and counts. Worth running whenever you change STOIC_MODEL.
check:
	@python3 -m stoic.cli check

# What you have worked through. Kept outside this folder, so updating by
# replacing it does not delete your record.
journal:
	@python3 -m stoic.cli journal

# Is anything on this machine redirecting Anthropic apps at a local model?
# That is what breaks signing in to them — not Ollama itself. Reports only;
# `make doctor-fix` disables what it finds, backing up every file first.
doctor:
	@bash scripts/doctor.sh

doctor-fix:
	@bash scripts/doctor.sh --fix

# Point Stoic-bot at Ollama and prove it works. Writes .env (STOIC_* only),
# pulls the model if needed, builds the corpus if needed, then runs `check`.
# Override the model:  make ollama MODEL=qwen2.5:14b
MODEL ?= llama3.1:8b
ollama:
	@bash scripts/use-ollama.sh $(MODEL)

# Fetch a speech model so Stoic-bot can hear you. One download, kept outside
# this folder. Nothing spoken ever leaves the machine.
#   make whisper MODEL=small.en   for a better, slower one
WHISPER ?= base.en
whisper:
	@bash scripts/use-whisper.sh $(WHISPER)

test:
	python3 -m pytest -q

clean:
	rm -rf data/corpus.sqlite3 data/cache __pycache__ .pytest_cache
