from datetime import datetime

import pytest

from src.schedule_policy import (
    get_meal_window,
    get_attraction_duration_override,
)


def at(value):
    return datetime.fromisoformat(f"2026-12-02T{value}")


@pytest.mark.parametrize(
    ("meal", "start", "end", "target"),
    [
        ("dinner", "08:20", "19:30", "14:30"),
        ("supper", "08:20", "19:30", "18:30"),
        ("supper", "08:20", "17:00", None),
        ("supper", "18:00", "19:00", "18:00"),
        ("breakfast", "09:00", "12:00", "09:00"),
    ],
)
def test_meal_window(meal, start, end, target):
    window = get_meal_window(
        meal,
        at(start),
        at(end),
    )

    assert (
        window[1] if window else None
    ) == (
        at(target) if target else None
    )


@pytest.mark.parametrize(
    ("name", "category", "expected"),
    [
        (
            "Płyta upamiętniająca Hołd Pruski",
            "tourism.sights.memorial",
            (5, 10),
        ),
        (
            "Pomnik",
            "tourism.sights.memorial.monument",
            (10, 15),
        ),
        (
            "Plac",
            "tourism.sights.square",
            (10, 20),
        ),
        (
            "Muzeum",
            "entertainment.museum",
            None,
        ),
        (
            "Krypta",
            "tourism.sights.memorial.tomb",
            None,
        ),
    ],
)
def test_visit_duration_override(name, category, expected):
    place = {
        "name": name,
        "geoapify_categories": [category],
    }

    assert get_attraction_duration_override(place) == expected