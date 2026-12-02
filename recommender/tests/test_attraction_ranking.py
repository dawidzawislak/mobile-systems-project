from datetime import datetime
from unittest.mock import Mock

from src.models import Location
from src.recommendation_engine import RecommendationEngine


def make_place(
    place_id,
    categories,
    distance=0.1,
    popularity=5,
    opening_hours="24/7",
):
    return {
        "id": place_id,
        "name": place_id,
        "categories": [],
        "geoapify_categories": categories,
        "popularity": popularity,
        "lat": 50.061,
        "lng": 19.938 + distance / 100,
        "opening_hours": opening_hours,
        "test_distance": distance,
    }


def rank_places(
    places,
    preferences,
    visited_ids=None,
    max_distance_km=20.0,
):
    db = Mock()
    db.places.find.return_value = places

    engine = RecommendationEngine(db)

    distances = {
        place["lng"]: place["test_distance"]
        for place in places
    }

    engine.calculate_distance = Mock(
        side_effect=lambda _, coords: distances[coords["lng"]]
    )

    candidates = engine.get_candidate_places(
        current_location=Location(lat=50.061, lng=19.938),
        date=datetime(2026, 12, 2, 12, 0),
        visited_ids=visited_ids or set(),
        preferred_categories=preferences,
        max_distance_km=20.0,
    )

    return [place["id"] for place, _, _ in candidates]


def test_preferred_attraction_outranks_higher_scoring_fallback():
    museum = make_place(
        "museum",
        ["entertainment.museum"],
        distance=12,
    )

    park = make_place("park", ["leisure.park"])

    assert rank_places(
        [park, museum],
        ["entertainment.museum"],
    ) == ["museum", "park"]


def test_preferred_attractions_still_use_score():
    far = make_place(
        "far",
        ["entertainment.museum"],
        distance=2,
    )

    near = make_place(
        "near",
        ["entertainment.museum"],
        distance=0.5,
    )

    assert rank_places(
        [far, near],
        ["entertainment.museum"],
    ) == ["near", "far"]


def test_only_tourist_fallbacks_are_allowed():
    house = make_place(
        "house",
        ["building.residential"],
    )

    station = make_place(
        "station",
        ["service.fire_station", "tourism.sights"],
    )

    park = make_place("park", ["leisure.park"])

    assert rank_places(
        [house, station, park],
        ["entertainment.museum"],
    ) == ["park"]


def test_no_preferences_uses_tourist_fallbacks():
    club = make_place(
        "club",
        ["adult.nightclub"],
    )

    park = make_place("park", ["leisure.park"])

    assert rank_places(
        [club, park],
        [],
    ) == ["park"]


def test_explicit_non_fallback_category_is_allowed():
    cinema = make_place(
        "cinema",
        ["entertainment.cinema"],
    )

    assert rank_places(
        [cinema],
        ["entertainment.cinema"],
    ) == ["cinema"]


def test_closed_preferred_attraction_uses_fallback():
    museum = make_place(
        "museum",
        ["entertainment.museum"],
        opening_hours="closed",
    )

    park = make_place("park", ["leisure.park"])

    assert rank_places(
        [museum, park],
        ["entertainment.museum"],
    ) == ["park"]


def test_no_valid_candidates_returns_empty_list():
    gym = make_place(
        "gym",
        ["sport.fitness.fitness_centre", "building"],
    )

    house = make_place(
        "house",
        ["building.residential"],
    )

    assert rank_places(
        [gym, house],
        ["entertainment.museum"],
    ) == []

def test_outdoor_attraction_with_missing_hours_is_allowed():
    park = make_place(
        "park",
        ["leisure.park"],
        opening_hours=None,
    )

    assert rank_places(
        [park],
        ["leisure.park"],
    ) == ["park"]


def test_indoor_attraction_with_missing_hours_is_rejected():
    museum = make_place(
        "museum",
        ["entertainment.museum"],
        opening_hours=None,
    )

    assert rank_places(
        [museum],
        ["entertainment.museum"],
    ) == []


def test_explicitly_closed_outdoor_attraction_is_rejected():
    park = make_place(
        "park",
        ["leisure.park"],
        opening_hours="closed",
    )

    assert rank_places(
        [park],
        ["leisure.park"],
    ) == []