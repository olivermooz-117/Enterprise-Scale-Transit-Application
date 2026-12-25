from app import ratelimit


def attempt(client, username="ghost"):
    data = {"username": username, "password": "wrong"}
    return client.post("/auth/token", data=data)


def test_repeated_failures_are_throttled_per_username(client):
    codes = [attempt(client).status_code for _ in range(ratelimit.LIMIT)]
    assert set(codes) == {401}

    blocked = attempt(client)
    assert blocked.status_code == 429
    assert int(blocked.headers["Retry-After"]) > 0
    assert attempt(client, "someone-else").status_code == 401


def test_passenger_can_check_a_vehicle_exists(client):
    body = {"registration": "KDA123A", "capacity": 33}
    vehicle = client.post("/vehicles", json=body).json()["id"]
    assert client.get(f"/vehicles/{vehicle}/exists").status_code == 204
    assert client.get("/vehicles/999/exists").status_code == 404
