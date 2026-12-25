import os
from locust import HttpUser, between, task


class TransitUser(HttpUser):
    wait_time = between(1, 4)

    def on_start(self):
        username = os.getenv("LOADTEST_USERNAME", "loadtest-operator")
        password = os.getenv("LOADTEST_PASSWORD", "change-this-before-running")
        response = self.client.post(
            "/api/fleet/auth/token",
            data={"username": username, "password": password},
            name="/api/fleet/auth/token",
        )
        if response.status_code != 200:
            self.token = None
            return
        self.token = response.json()["access_token"]
        self.headers = {"Authorization": f"Bearer {self.token}"}

    @task(5)
    def list_routes_and_trips(self):
        if self.token:
            self.client.get("/api/routes/trips", headers=self.headers)

    @task(4)
    def list_current_positions(self):
        if self.token:
            self.client.get("/api/tracking/positions", headers=self.headers)

    @task(3)
    def list_incidents(self):
        if self.token:
            self.client.get("/api/passenger/incidents", headers=self.headers)

    @task(2)
    def list_vehicles(self):
        if self.token:
            self.client.get("/api/fleet/vehicles", headers=self.headers)
