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
    assert timeline[0].scheduled_time == "08:22"

    assert timeline[1].place.id == "museum"
    assert timeline[1].scheduled_time == "09:24"

def test_visit_is_shortened_to_closing_time():
    museum = make_place(
        "museum",
        ["entertainment.museum"],
        "10:00-17:00",
    )
    museum["avg_visit_time"] = "30-90 min"

    engine = make_engine([museum])

    selected = engine.select_feasible_visit(
        candidates=[(museum, 0.0)],
        current_time=datetime(2026, 12, 2, 16, 30),
        end_of_day=datetime(2026, 12, 2, 20, 0),
    )

    assert selected is not None
    assert selected[3] == 30


def test_next_candidate_is_used_when_first_closes_too_soon():
    museum = make_place(
        "museum",
        ["entertainment.museum"],
        "10:00-17:00",
    )

    park = make_place(
        "park",
        ["leisure.park"],
        "24/7",
    )

    engine = make_engine([museum, park])

    selected = engine.select_feasible_visit(
        candidates=[(museum, 0.0), (park, 0.0)],
        current_time=datetime(2026, 12, 2, 16, 30),
        end_of_day=datetime(2026, 12, 2, 20, 0),
    )

    assert selected is not None
    assert selected[0]["id"] == "park"


def test_meal_cannot_exceed_end_of_day():
    restaurant = make_place(
        "restaurant",
        ["catering.restaurant"],
        "24/7",
    )

    engine = make_engine([restaurant])

    selected = engine.select_feasible_visit(
        candidates=[(restaurant, 0.0)],
        current_time=datetime(2026, 12, 2, 18, 30),
        end_of_day=datetime(2026, 12, 2, 19, 0),
        is_food=True,
    )

    assert selected is None


def test_outdoor_visit_with_missing_hours_remains_allowed():
    park = make_place(
        "park",
        ["leisure.park"],
        None,
    )

    engine = make_engine([park])

    selected = engine.select_feasible_visit(
        candidates=[(park, 0.0)],
        current_time=datetime(2026, 12, 2, 12, 0),
        end_of_day=datetime(2026, 12, 2, 18, 0),
    )

    assert selected is not None
    assert selected[3] == 60


def test_generator_skips_infeasible_preferred_attraction():
    museum = make_place(
        "museum",
        ["entertainment.museum"],
        "24/7",
    )
    museum["avg_visit_time"] = "90-120 min"

    park = make_place(
        "park",
        ["leisure.park"],
        "24/7",
    )
    park["avg_visit_time"] = "30-30 min"

    engine = make_engine(
        [museum, park],
        distance=0.0,
    )

    schedule = engine.generate_recommendations(
        start_location=LOCATION,
        end_location=LOCATION,
        days=[
            DayRequest(
                date="2026-12-02",
                start_time="16:00",
                end_time="16:40",
                meals=[],
            )
        ],
        preferred_categories=["entertainment.museum"],
        food_preferences=[],
    )

    assert len(schedule[0].timeline) == 1
    assert schedule[0].timeline[0].place.id == "park"
    assert schedule[0].timeline[0].end_time == "16:30"


def test_generator_selects_feasible_fallback_restaurant():
    indian = make_place(
        "indian",
        ["catering.restaurant.indian"],
        "12:00-18:30",
    )

    french = make_place(
        "french",
        ["catering.restaurant.french"],
        "24/7",
    )

    engine = make_engine(
        [indian, french],
        distance=0.0,
    )

    engine.calculate_meal_schedule = Mock(
        return_value=[
            (datetime(2026, 12, 2, 18, 0), "supper"),
        ]
    )

    schedule = engine.generate_recommendations(
        start_location=LOCATION,
        end_location=LOCATION,
        days=[
            DayRequest(
                date="2026-12-02",
                start_time="18:00",
                end_time="19:00",
                meals=["supper"],
            )
        ],
        preferred_categories=[],
        food_preferences=["catering.restaurant.indian"],
    )

    assert len(schedule[0].timeline) == 1
    assert schedule[0].timeline[0].restaurant.id == "french"
    assert schedule[0].timeline[0].end_time == "19:00"

def generate_test_day(
    engine,
    start,
    end,
    meals=None,
    preferences=None,
):
    schedule = engine.generate_recommendations(
        start_location=LOCATION,
        end_location=LOCATION,
        days=[
            DayRequest(
                date="2026-12-02",
                start_time=start,
                end_time=end,
                meals=meals or [],
            )
        ],
        preferred_categories=preferences or [],
        food_preferences=[],
    )

    return schedule[0]


def test_generator_waits_for_attraction_to_open():
    museum = make_place(
        "museum",
        ["entertainment.museum"],
        "10:00-18:00",
    )

    engine = make_engine([museum], distance=0.0)

    day = generate_test_day(
        engine,
        "09:00",
        "11:00",
        preferences=["entertainment.museum"],
    )

    assert len(day.timeline) == 1
    assert day.timeline[0].scheduled_time == "10:00"


def test_generator_retries_unavailable_meal():
    restaurant = make_place(
        "restaurant",
        ["catering.restaurant"],
        "19:00-23:00",
    )

    engine = make_engine([restaurant], distance=0.0)

    day = generate_test_day(
        engine,
        "18:00",
        "20:30",
        meals=["supper"],
    )

    assert day.total_meals == 1
    assert day.timeline[0].scheduled_time == "19:00"
    assert day.unscheduled_meals == []


def test_generator_reports_unscheduled_meals():
    engine = make_engine([], distance=0.0)

    day = generate_test_day(
        engine,
        "08:00",
        "12:00",
        meals=["breakfast", "supper"],
    )

    assert day.total_meals == 0
    assert day.unscheduled_meals == ["breakfast", "supper"]


def test_generator_reserves_time_for_next_meal():
    museum = make_place(
        "museum",
        ["entertainment.museum"],
        "24/7",
    )
    museum["avg_visit_time"] = "90-120 min"

    restaurant = make_place(
        "restaurant",
        ["catering.restaurant"],
        "24/7",
    )

    engine = make_engine(
        [museum, restaurant],
        distance=0.0,
    )

    day = generate_test_day(
        engine,
        "13:30",
        "16:30",
        meals=["dinner"],
        preferences=["entertainment.museum"],
    )

    assert day.total_meals == 1
    assert day.timeline[0].item_type == "meal"
    assert day.timeline[0].scheduled_time == "14:30"

def test_return_time_is_reserved():
    museum = make_place(
        "museum",
        ["entertainment.museum"],
        "24/7",
    )

    museum["lng"] = 19.950

    park = make_place(
        "park",
        ["leisure.park"],
        "24/7",
    )

    engine = make_engine(
        [museum, park],
        distance=2.0,
    )

    selected = engine.select_feasible_visit(
        candidates=[(museum, 0.5), (park, 0.0)],
        current_time=datetime(2026, 12, 2, 17, 0),
        end_of_day=datetime(2026, 12, 2, 18, 30),
        end_location=LOCATION,
    )

    assert selected is not None
    assert selected[0]["id"] == "park"


def test_generator_includes_return_travel_time():
    museum = make_place(
        "museum",
        ["entertainment.museum"],
        "24/7",
    )

    museum["lng"] = 19.950

    engine = make_engine(
        [museum],
        distance=1.0,
    )

    day = generate_test_day(
        engine,
        "16:00",
        "18:00",
        preferences=["entertainment.museum"],
    )

    assert len(day.timeline) == 1
    assert day.start_time == "16:00"
    assert day.timeline[0].scheduled_time == "16:15"
    assert day.timeline[0].end_time == "17:15"

    assert day.return_travel_time_min == 15
    assert day.return_time == "17:30"


def test_empty_itinerary_returns_directly_to_destination():
    destination = Location(lat=50.061, lng=19.950)

    engine = make_engine([], distance=1.0)

    schedule = engine.generate_recommendations(
        start_location=LOCATION,
        end_location=destination,
        days=[
            DayRequest(
                date="2026-12-02",
                start_time="16:00",
                end_time="18:00",
                meals=[],
            )
        ],
        preferred_categories=[],
        food_preferences=[],
    )

    day = schedule[0]

    assert day.timeline == []
    assert day.return_time == "16:15"
    assert day.return_travel_time_min == 15


def test_loads_places_once_for_multiple_days_with_meal_retries():
    engine = make_engine([])

    schedule = engine.generate_recommendations(
        start_location=LOCATION,
        end_location=LOCATION,
        days=[
            DayRequest(
                date=date,
                start_time="11:00",
                end_time="16:00",
                meals=["lunch"],
            )
            for date in ("2026-12-02", "2026-12-03")
        ],
        preferred_categories=[],
        food_preferences=[],
    )

    assert [day.unscheduled_meals for day in schedule] == [["lunch"], ["lunch"]]
    engine.db.places.find.assert_called_once_with()


def test_impossible_direct_journey_is_rejected():
    from src.recommendation_engine import InvalidItineraryError

    destination = Location(lat=50.061, lng=19.980)

    engine = make_engine([], distance=3.0)

    with pytest.raises(InvalidItineraryError):
        engine.generate_recommendations(
            start_location=LOCATION,
            end_location=destination,
            days=[
                DayRequest(
                    date="2026-12-02",
                    start_time="16:00",
                    end_time="16:30",
                    meals=[],
                )
            ],
            preferred_categories=[],
            food_preferences=[],
        )


def test_distant_attraction_is_rejected():
    museum = make_place(
        "museum",
        ["entertainment.museum"],
        "24/7",
    )

    engine = make_engine([museum], distance=6.0)

    candidates = engine.get_candidate_places(
        current_location=LOCATION,
        date=datetime(2026, 12, 2, 12, 0),
        visited_ids=set(),
        preferred_categories=["entertainment.museum"],
        max_distance_km=5.0,
    )

    assert candidates == []
