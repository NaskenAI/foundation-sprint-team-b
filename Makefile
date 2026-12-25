.PHONY: eval test typecheck

PYTHON ?= python

# Compare outcomes with the hand-written golden set for fixture 1.
# Pass ACTUAL=path/to/outcomes.csv once the pipeline produces outcomes.
eval:
	PYTHONPATH=src $(PYTHON) -m foundation_sprint.evaluation $(if $(ACTUAL),--actual $(ACTUAL))

test:
	$(PYTHON) -m pytest

typecheck:
	$(PYTHON) -m mypy src
