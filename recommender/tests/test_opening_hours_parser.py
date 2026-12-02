from datetime import datetime, timezone

import pytest

from src.opening_hours_parser import (
    OpeningHoursParser,
    OpeningStatus,
)


@pytest.mark.parametrize(
    ("opening_hours", "check_time", "expected"),
    [
        (
            "24/7",
            "2026-12-02 03:00",
            True,
        ),
        (
            "Mo-Fr 09:00-17:00",
            "2026-12-02 12:00",
            True,
        ),
        (
            "Mo-Fr 09:00-17:00",
            "2026-12-06 12:00",
            False,
        ),
        (
            "Mo,We,Fr 09:00-17:00",
            "2026-12-02 12:00",
            True,
        ),
        (
            "Mo 22:00-02:00",
            "2026-11-30 01:00",
            False,
        ),
        (
            "Mo 22:00-02:00",
            "2026-11-30 23:00",
            True,
        ),
        (
            "Mo 22:00-02:00",
            "2026-12-01 01:00",
            True,
        ),
        (
            "Mo 22:00-02:00",
            "2026-12-01 03:00",
            False,
        ),
        (
            "Mo-Fr 10:00-24:00",
            "2026-12-02 23:30",
            True,
        ),
        (
            "Nov-Mar: 06:00-20:00",
            "2026-12-02 12:00",
            True,
        ),
        (
            "Nov-Mar: 06:00-20:00",
            "2026-07-01 12:00",
            False,
        ),
        (
            "Mo-Su 09:00-10:00,12:00-18:00",
            "2026-12-02 13:00",
            True,
        ),
        (
            "Mo-Su 09:00-10:00,12:00-18:00",
            "2026-12-02 11:00",
            False,
        ),
        (
            "Mo-Su 10:00-18:00; We off",
            "2026-12-02 12:00",
            False,
        ),
        (
            "Mo-Su 10:00-18:00",
            "2026-12-02 18:00",
            False,
        ),
        (
            "08:00-22:00",
            "2026-12-02 12:00",
            True,
        ),
        (
            "Mo-Su 09:00-18:00; PH off",
            "2026-01-01 12:00",
            False,
        ),
    ],
)
def test_opening_hours(opening_hours, check_time, expected):
    check_datetime = datetime.fromisoformat(check_time)

    assert OpeningHoursParser.is_open(
        opening_hours,
        check_datetime,
    ) is expected


@pytest.mark.parametrize(
    "opening_hours",
    [
        None,
        "",
        "   ",
        "invalid opening hours",
        "24/7 unknown",
    ],
)
def test_unknown_opening_hours(opening_hours):
    check_datetime = datetime(2026, 12, 2, 12, 0)

    assert OpeningHoursParser.get_status(
        opening_hours,
        check_datetime,
    ) == OpeningStatus.UNKNOWN

    assert not OpeningHoursParser.is_open(
        opening_hours,
        check_datetime,
    )


@pytest.mark.parametrize("opening_hours", ["closed", "off"])
def test_explicitly_closed(opening_hours):
    assert OpeningHoursParser.get_status(
        opening_hours,
        datetime(2026, 12, 2, 12, 0),
    ) == OpeningStatus.CLOSED


def test_open_status():
    assert OpeningHoursParser.get_status(
        "24/7",
        datetime(2026, 12, 2, 12, 0),
    ) == OpeningStatus.OPEN


def test_timezone_conversion():
    check_datetime = datetime(
        2026, 12, 2, 8, 30,
        tzinfo=timezone.utc,
    )

    assert OpeningHoursParser.is_open(
        "Mo-Fr 09:00-10:00",
        check_datetime,
    )

@pytest.mark.parametrize(
    ("opening_hours", "start", "max_minutes", "expected"),
    [
        ("24/7", "10:00", 120, 120),
        ("10:00-17:00", "16:30", 120, 30),
        ("10:00-17:00", "16:30", 30, 30),
        ("10:00-17:00", "17:00", 120, 0),
        ("10:00-17:00", "09:30", 120, 0),
        ("09:00-12:00,14:00-18:00", "11:30", 180, 30),
        ("09:00-12:00,14:00-18:00", "14:00", 60, 60),
        ("closed", "10:00", 120, 0),
        (None, "10:00", 120, 0),
        ("24/7 unknown", "10:00", 120, 0),
        ("invalid opening hours", "10:00", 120, 0),
    ],
)
def test_continuous_open_minutes(
    opening_hours,
    start,
    max_minutes,
    expected,
):
    assert OpeningHoursParser.get_open_minutes(
        opening_hours,
        datetime.fromisoformat(f"2026-12-02T{start}"),
        max_minutes,
    ) == expected

@pytest.mark.parametrize(
    ("distance", "expected"),
    [
        (0.0, 0),
        (0.01, 1),
        (0.03, 1),
        (0.1, 2),
        (0.5, 8),
        (1.0, 15),
        (3.0, 45),
    ],
)
def test_travel_time_estimation(distance, expected):
    from src.opening_hours_parser import calculate_travel_time

    assert calculate_travel_time(distance) == expected