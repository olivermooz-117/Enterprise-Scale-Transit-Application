PIP = python -m pip

.PHONY: install test frontend-build up down logs loadtest

install:
	$(PIP) install -r services/fleet-service/requirements-dev.txt
	$(PIP) install -r services/route-service/requirements-dev.txt
	$(PIP) install -r services/tracking-service/requirements-dev.txt
	$(PIP) install -r services/passenger-service/requirements-dev.txt
	$(PIP) install -r services/api-gateway/requirements.txt
	$(PIP) install -r services/gps-simulator/requirements.txt

test:
	cd services/fleet-service && python -m pytest -q
	cd services/route-service && python -m pytest -q
	cd services/gps-simulator && python -m pytest -q
	cd services/tracking-service && python -m pytest -q
	cd services/passenger-service && python -m pytest -q
	cd services/api-gateway && python -m pytest -q

frontend-build:
	cd frontend && npm install && npm run build

up:
	docker compose up --build

down:
	docker compose down

logs:
	docker compose logs -f --tail=100

loadtest:
	$(PIP) install -r tests/load/requirements.txt
	locust -f tests/load/locustfile.py --host http://localhost:8080
