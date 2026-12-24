def vehicle_id(client):
    body = {"registration": "KDA123A", "capacity": 33}
    return client.post("/vehicles", json=body).json()["id"]


def schedule(client, vehicle, due_on="2027-01-15"):
    return client.post(
        f"/vehicles/{vehicle}/maintenance",
        json={"description": "Brake inspection", "due_on": due_on},
    )


def test_open_tasks_are_filtered_by_due_date(client):
    vehicle = vehicle_id(client)
    early = schedule(client, vehicle).json()
    schedule(client, vehicle, "2027-03-01")

    found = client.get("/maintenance", params={"due_before": "2027-01-31"}).json()
    assert [task["id"] for task in found] == [early["id"]]


def test_task_completes_only_once(client):
    url = f"/maintenance/{schedule(client, vehicle_id(client)).json()['id']}/complete"
    assert client.post(url).status_code == 200
    assert client.post(url).status_code == 409
    assert client.get("/maintenance").json() == []


def test_retired_vehicle_gets_no_new_work(client):
    vehicle = vehicle_id(client)
    client.patch(f"/vehicles/{vehicle}/status", json={"status": "retired"})
    assert schedule(client, vehicle).status_code == 409
