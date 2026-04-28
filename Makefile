.PHONY: install test run demo clean

install:
	python -m venv .venv
	.venv/bin/pip install -r requirements.txt

test:
	.venv/bin/python -m pytest

run:
	.venv/bin/python -m uvicorn app.main:app --reload --port 8000

demo:
	.venv/bin/python scripts/demo.py

clean:
	rm -f olla.db olla.db-* _test.db
	rm -rf .pytest_cache __pycache__ */__pycache__ */*/__pycache__
