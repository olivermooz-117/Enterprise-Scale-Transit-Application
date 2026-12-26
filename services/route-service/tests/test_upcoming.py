from test_scheduling import make_route


def test_upcoming_hides_finished_trips(client):
    route = make_route(client).json()["id"]
    for year in (2020, 2099):
        body = {
            "route_id": route,
            "vehicle_id": 1,
            "starts_at": f"{year}-01-04T08:00:00+03:00",
        }
        assert client.post("/trips", json=body).status_code == 201

    assert len(client.get("/trips").json()) == 2
    found = client.get("/trips", params={"upcoming": True, "limit": 1}).json()
    assert [trip["starts_at"][:4] for trip in found] == ["2099"]
