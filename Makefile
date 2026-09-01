.PHONY: install setup corpus verify stats serve test clean

install:
	python3 -m pip install -e ".[dev]"

# The one to run. Builds the corpus, then ALWAYS verifies it - including when
# the build reported problems, which is exactly when the report matters most.
# (`make corpus && make verify` would skip the report in that case.)
setup:
	-@python3 -m stoic.ingest build
	@echo
	@python3 -m stoic.ingest verify

# Downloads the public-domain source texts and builds data/corpus.sqlite3.
# Requires outbound network access to en.wikisource.org.
corpus:
	python3 -m stoic.ingest build

verify:
	python3 -m stoic.ingest verify

stats:
	python3 -m stoic.ingest stats

serve:
	python3 -m stoic.server

test:
	python3 -m pytest -q

clean:
	rm -rf data/corpus.sqlite3 data/cache __pycache__ .pytest_cache
