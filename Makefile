# Windows: run the same commands in PowerShell (see README "Commands"). Make is optional.
PY ?= .venv/Scripts/python.exe

.PHONY: install lint test check serve explorer eval-dev eval-attack business-case video docker

install:
	$(PY) -m pip install -r requirements-dev.txt

lint:
	$(PY) -m ruff check .
	$(PY) -m ruff format --check .

test:
	$(PY) -m pytest --cov --cov-report=term-missing -v 2>&1 | tee runtime/pytest-output.txt

check: lint test
	$(PY) scripts/check_sealed.py

serve:
	$(PY) scripts/serve.py

explorer:
	$(PY) -m streamlit run explorer/streamlit_app.py

eval-dev:
	$(PY) -m eval.run_eval --set dev --arm C --label harness-check

eval-attack:
	$(PY) -m eval.run_eval --set dev --arm A --label security

business-case:
	$(PY) scripts/business_case.py --scenarios

video:
	$(PY) scripts/record_demo.py

docker:
	docker build -t s18-concierge .
	docker run --rm --name s18-concierge -p 18018:18018 s18-concierge
