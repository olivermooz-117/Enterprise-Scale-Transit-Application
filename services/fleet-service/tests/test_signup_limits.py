from app.main import SIGNUPS_PER_MINUTE


def signup(client, username):
    body = {"username": username, "password": "a-long-passphrase-123"}
    return client.post("/auth/register", json=body)


def test_reserved_and_lookalike_names_are_refused(client):
    assert signup(client, "Admin").status_code == 409
    assert signup(client, "amina").status_code == 201
    assert signup(client, "AMINA").status_code == 409


def test_signups_are_throttled(client):
    codes = [signup(client, f"rider{n}").status_code for n in range(SIGNUPS_PER_MINUTE)]
    assert set(codes) == {201}
    blocked = signup(client, "one-too-many")
    assert blocked.status_code == 429
    assert int(blocked.headers["Retry-After"]) > 0
