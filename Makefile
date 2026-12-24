PIP = python -m pip

.PHONY: install test up down

install:
	$(PIP) install -r services/fleet-service/requirements-dev.txt
	$(PIP) install -r services/route-service/requirements-dev.txt

test:
	cd services/fleet-service && python -m pytest -q
	cd services/route-service && python -m pytest -q

up:
	docker compose up --build

down:
	docker compose down
