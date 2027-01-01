PY = .venv/bin/python
.venv/ready: requirements.txt
	python3 -m venv .venv
	$(PY) -m pip install -q -r requirements.txt
	touch $@

.PHONY: run check eval
run: .venv/ready
	$(PY) app.py
check: .venv/ready
	.venv/bin/ruff format --check .
	.venv/bin/ruff check .
	$(PY) -m coverage run --branch -m unittest discover
	$(PY) -m coverage report --include='refunds/*,app.py'
eval: .venv/ready
	$(PY) evaluate.py

.PHONY: eval-llm
.venv/evals-ready: .venv/ready requirements-eval.txt
	$(PY) -m pip install -q -r requirements-eval.txt
	touch $@

eval-llm: .venv/evals-ready
	$(PY) -m evals.run_eval $(ARGS)

.PHONY: eval-compare
eval-compare: .venv/evals-ready
	$(PY) -m evals.compare $(ARGS)
