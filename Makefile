PY = .venv/bin/python
.PHONY: setup test demo desk desk-web desk-check dev-eval four eval kit-checks mutants live-smoke

setup:            ## create .venv with pinned versions
	python3 -m venv .venv
	$(PY) -m pip install -q -r requirements-app.txt
test:             ## every offline test, no network or key
	$(PY) -m pytest
demo:             ## open http://127.0.0.1:8000
	$(PY) -m secondlook serve
desk:             ## the merchant desk, http://127.0.0.1:8012/desk/
	$(PY) -m uvicorn secondlook.desk.app:create_app --factory --host 127.0.0.1 --port 8012 --no-access-log
desk-web:         ## rebuild the interface after editing frontend/ (needs Node 22)
	cd frontend && npm ci && npm run build
desk-check:       ## click through the desk in Chromium (needs Playwright)
	python3 scripts/desk_check.py
dev-eval:         ## offline check of the evaluation adapter. make dev-eval KIT=/path/to/unpacked/kit
	$(PY) -m evaluation.run check --kit $(KIT)
four:             ## one conversation, four next steps, in the terminal
	$(PY) -m secondlook four T02
kit-checks:       ## the supplied integrity checks and SQL baseline
	$(PY) verify.py mini
	$(PY) run_baseline.py mini
eval:             ## reproduce the saved offline numbers into runs/
	rm -rf runs/repro-dev runs/repro-test
	$(PY) -m experiments.audit_baseline
	$(PY) -m experiments.run --split dev --scale mini --out runs/repro-dev
	$(PY) -m scoring.score runs/repro-dev
	$(PY) -m experiments.run --split test --scale mini --out runs/repro-test
	$(PY) -m scoring.score runs/repro-test
mutants:          ## break the code 11 ways and check the tests notice
	$(PY) scripts/mutants.py
live-smoke:       ## PAID: one request. make live-smoke SPEND=--yes-spend
	$(PY) -m secondlook live-smoke $(SPEND)
