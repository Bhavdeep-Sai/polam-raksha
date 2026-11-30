"""Tests for location geocoding resolution across multiple regions."""

import pytest

from app.modules.logistics.geocoding import (
    is_legacy_default_coords,
    resolve_location_coordinates,
)


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("label", "expected_lat", "expected_lon"),
    [
        ("Chittoor", 13.2172, 79.1003),
        ("Kavuri Vari palli, Chittoor", 13.2172, 79.1003),
        ("Tirupati, AP", 13.6288, 79.4192),
        ("Madanapalle", 13.5503, 78.5029),
        ("Tadikonda Mandal, Guntur", 16.42, 80.45),
        ("Vijayawada, Krishna", 16.5062, 80.648),
        ("Nellore", 14.4426, 79.9865),
        ("Visakhapatnam", 17.6868, 83.2185),
        ("Hyderabad", 17.385, 78.4867),
        ("Warangal", 17.9689, 79.5941),
        ("Kurnool", 15.8281, 78.0373),
        ("Anantapur", 14.6819, 77.6006),
    ],
)
async def test_resolve_location_coordinates_distinct_regions(
    label: str,
    expected_lat: float,
    expected_lon: float,
) -> None:
    lat, lon = await resolve_location_coordinates(label, allow_network=False)
    assert abs(lat - expected_lat) < 0.25
    assert abs(lon - expected_lon) < 0.25


def test_is_legacy_default_coords_flags_non_guntur_labels() -> None:
    assert is_legacy_default_coords(16.42, 80.45, "Chittoor") is True
    assert is_legacy_default_coords(16.42, 80.45, "Kavuri Vari palli, Chittoor") is True
    assert is_legacy_default_coords(16.42, 80.45, "Tadikonda Mandal, Guntur") is False
    assert is_legacy_default_coords(13.2172, 79.1003, "Chittoor") is False
