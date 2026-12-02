from datetime import datetime
from unittest.mock import Mock

import pytest

from src.models import DayRequest, Location
from src.recommendation_engine import RecommendationEngine


LOCATION = Location(lat=50.061, lng=19.938)


def make_place(place_id, categories, opening_hours):
    return {
        "id": place_id,
        "name": place_id,
        "categories": [],
        "geoapify_categories": categories,
        "popularity": 5,
        "lat": 50.061,
        "lng": 19.938,
        "opening_hours": opening_hours,
        "avg_visit_time": "60-60 min",
    }


def make_engine(places, distance=1.0):
    db = Mock()
    db.places.find.return_value = places

    engine = RecommendationEngine(db)
    engine.calculate_distance = Mock(return_value=distance)

    return engine


@pytest.mark.parametrize(
    ("opening_hours", "expected"),
    [
        ("Mo-Su 09:15-18:00", True),
        ("Mo-Su 08:00-09:10", False),
    ],
)
def test_attraction_availability_at_arrival(opening_hours, expected):
    museum = make_place(
        "museum",
        ["entertainment.museum"],
        opening_hours,
    )

    engine = make_engine([museum])

    candidates = engine.get_candidate_places(
        current_location=LOCATION,
        date=datetime(2026, 12, 2, 9, 0),
        visited_ids=set(),
        preferred_categories=["entertainment.museum"],
    )

    assert bool(candidates) is expected


@pytest.mark.parametrize(
    ("opening_hours", "expected"),
    [
        ("Mo-Su 18:15-23:00", True),
        ("Mo-Su 12:00-18:10", False),
    ],
)
def test_restaurant_availability_at_arrival(opening_hours, expected):
    restaurant = make_place(
        "restaurant",
        ["catering.restaurant"],
        opening_hours,
    )

    engine = make_engine([restaurant])

    suggestions = engine.get_restaurant_suggestions(
        location=LOCATION,
        meal_type="supper",
        meal_time=datetime(2026, 12, 2, 18, 0),
        visited_ids=set(),
        food_preferences=[],
    )

    assert bool(suggestions) is expected


def test_later_opening_attraction_is_scheduled():
    park = make_place(
        "park",
        ["leisure.park"],
        "24/7",
    )

    museum = make_place(
        "museum",
        ["entertainment.museum"],
        "Mo-Su 09:00-18:00",
    )

    engine = make_engine(
        [park, museum],
        distance=0.1,
    )

    schedule = engine.generate_recommendations(
        start_location=LOCATION,
        end_location=LOCATION,
        days=[
            DayRequest(
                date="2026-12-02",
                start_time="08:20",
                end_time="12:00",
                meals=[],
            )
        ],
        preferred_categories=["entertainment.museum"],
        food_preferences=[],
    )

    assert len(schedule) == 1

    timeline = schedule[0].timeline

    assert len(timeline) == 2

    assert timeline[0].place.id == "park"
    assert timeline[0].scheduled_time == "08:21"

    assert timeline[1].place.id == "museum"
    assert timeline[1].scheduled_time == "09:22"