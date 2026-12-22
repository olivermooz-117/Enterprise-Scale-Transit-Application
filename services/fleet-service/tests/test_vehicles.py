def register(client, registration="KDA 123A", capacity=33):
    return client.post(
        "/vehicles", json={"registration": registration, "capacity": capacity}
    )


def test_register_normalises_registration(client):
    response = register(client, "kda 123a")
    assert response.status_code == 201
    assert response.json()["registration"] == "KDA123A"
    assert response.json()["status"] == "available"


def test_duplicate_registration_is_rejected(client):
    register(client)
    assert register(client, "kda123a").status_code == 409


def test_invalid_capacity_is_rejected(client):
    assert register(client, capacity=0).status_code == 422


def test_filter_by_status(client):
    first = register(client).json()
    register(client, "KDB 456B")
    client.patch(f"/vehicles/{first['id']}/status", json={"status": "maintenance"})

    found = client.get("/vehicles", params={"status": "maintenance"}).json()
    assert [v["id"] for v in found] == [first["id"]]


def test_retired_vehicle_stays_retired(client):
    url = f"/vehicles/{register(client).json()['id']}/status"
    assert client.patch(url, json={"status": "retired"}).status_code == 200
    assert client.patch(url, json={"status": "available"}).status_code == 409


def test_unknown_vehicle(client):
    response = client.patch("/vehicles/999/status", json={"status": "available"})
    assert response.status_code == 404
