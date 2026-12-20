PYTHON ?= python3

.PHONY: test demo preview build check

demo:
	$(PYTHON) -B -m watcher --demo

test:
	$(PYTHON) -B -m unittest discover -s tests -v

preview:
	$(PYTHON) -B -m tools.preview

build:
	$(PYTHON) -B -m tools.build

check: test build
	$(PYTHON) -B dist/the-watcher.pyz --demo --once >/dev/null
	$(PYTHON) -B dist/the-watcher.pyz --demo --json | $(PYTHON) -m json.tool >/dev/null
