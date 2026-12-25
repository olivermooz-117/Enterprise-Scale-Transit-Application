from app.simulator import interpolate


def test_interpolation_returns_midpoint():
    point = interpolate(
        {"latitude": -1.0, "longitude": 36.0},
        {"latitude": -2.0, "longitude": 38.0},
        0.5,
    )
    assert point == (-1.5, 37.0)
