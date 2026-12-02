import pytest
from pydantic import ValidationError

from src.models import DayRequest, Location, RecommendRequest


@pytest.mark.parametrize(
    ("date", "start", "end"),
    [
        ("2026-02-30", "08:00", "19:00"),
        ("2026-13-01", "08:00", "19:00"),
        ("02-12-2026", "08:00", "19:00"),
        ("2026-12-02", "25:00", "19:00"),
        ("2026-12-02", "08:00", "24:00"),
        ("2026-12-02", "12:00", "12:00"),
        ("2026-12-02", "18:00", "12:00"),
        ("2026-12-02", "8:00", "19:00"),
    ],
)
def test_invalid_day(date, start, end):
    with pytest.raises(ValidationError):
        DayRequest(
            date=date,
            start_time=start,
            end_time=end,
        )


def test_valid_day():
    day = DayRequest(
        date="2026-12-02",
        start_time="08:00",
        end_time="19:00",
        meals=["breakfast", "dinner", "supper"],
    )

    assert day.start_time == "08:00"


@pytest.mark.parametrize(
    ("lat", "lng"),
    [
        (91, 19.938),
        (-91, 19.938),
        (50.061, 181),
        (50.061, -181),
        (float("nan"), 19.938),
        (50.061, float("inf")),
    ],
)
def test_invalid_coordinates(lat, lng):
    with pytest.raises(ValidationError):
        Location(lat=lat, lng=lng)


def test_invalid_meal_type():
    with pytest.raises(ValidationError):
        DayRequest(
            date="2026-12-02",
            start_time="08:00",
            end_time="19:00",
            meals=["brunch"],
        )


def test_empty_trip():
    location = Location(lat=50.061, lng=19.938)

    with pytest.raises(ValidationError):
        RecommendRequest(
            start_location=location,
            end_location=location,
            days=[],
        )