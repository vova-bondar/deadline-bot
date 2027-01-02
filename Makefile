.PHONY: install lint format test coverage check run up down logs

install:
	pip install -e ".[dev]"

lint:
	ruff check .
	ruff format --check .

format:
	ruff check --fix .
	ruff format .

test:
	pytest

coverage:
	pytest --cov=deadline_bot --cov-report=term-missing

check: lint test

run:
	python -m deadline_bot

up:
	docker compose up -d --build

down:
	docker compose down

logs:
	docker compose logs -f bot
