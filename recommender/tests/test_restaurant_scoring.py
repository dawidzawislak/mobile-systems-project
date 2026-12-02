from datetime import datetime
from unittest.mock import Mock

from src.models import Location
from src.recommendation_engine import RecommendationEngine


def make_restaurant(place_id, categories, popularity=5):
    return {
        "id": place_id,
        "name": place_id,
        "categories": ["food"],
        "geoapify_categories": categories,
        "popularity": popularity,
        "lat": 50.061,
        "lng": 19.938,
        "opening_hours": "24/7",
    }


def rank_restaurants(places, food_preferences=None, limit=5):
    db = Mock()
    db.places.find.return_value = places

    engine = RecommendationEngine(db)
    engine.calculate_distance = Mock(return_value=0.0)

    suggestions = engine.get_restaurant_suggestions(
        location=Location(lat=50.061, lng=19.938),
        meal_type="dinner",
        meal_time=datetime(2026, 12, 2, 15, 0),
        visited_ids=set(),
        food_preferences=food_preferences or [],
        limit=limit,
    )

    return [place["id"] for place, _ in suggestions]


def test_extra_subcategories_do_not_improve_ranking():
    simple = make_restaurant(
        "simple",
        ["catering.restaurant"],
    )

    detailed = make_restaurant(
        "detailed",
        [
            "catering.restaurant",
            "catering.restaurant.french",
            "catering.restaurant.regional",
        ],
    )

    assert rank_restaurants([simple, detailed]) == ["simple", "detailed"]
    assert rank_restaurants([detailed, simple]) == ["detailed", "simple"]


def test_popularity_outweighs_number_of_categories():
    simple = make_restaurant(
        "simple",
        ["catering.restaurant"],
        popularity=6,
    )

    detailed = make_restaurant(
        "detailed",
        [
            "catering.restaurant",
            "catering.restaurant.french",
            "catering.restaurant.regional",
        ],
    )

    assert rank_restaurants([detailed, simple]) == ["simple", "detailed"]


def test_matching_meal_type_still_receives_bonus():
    cafe = make_restaurant(
        "cafe",
        ["catering.cafe"],
    )

    restaurant = make_restaurant(
        "restaurant",
        ["catering.restaurant"],
    )

    assert rank_restaurants([cafe, restaurant]) == ["restaurant", "cafe"]


def test_preferred_cuisine_still_receives_bonus():
    french = make_restaurant(
        "french",
        ["catering.restaurant.french"],
    )

    indian = make_restaurant(
        "indian",
        ["catering.restaurant.indian"],
    )

    assert rank_restaurants(
        [french, indian],
        ["catering.restaurant.indian"],
    ) == ["indian", "french"]


def test_preferred_cuisine_outranks_higher_score():
    french = make_restaurant(
        "french",
        ["catering.restaurant.french"],
        popularity=10,
    )

    indian = make_restaurant(
        "indian",
        ["catering.restaurant.indian"],
        popularity=5,
    )

    preferences = ["catering.restaurant.indian"]

    assert rank_restaurants(
        [french, indian],
        preferences,
    ) == ["indian", "french"]

    assert rank_restaurants(
        [french, indian],
        preferences,
        limit=1,
    ) == ["indian"]


def test_fallback_when_preferred_restaurant_is_closed():
    indian = make_restaurant(
        "indian",
        ["catering.restaurant.indian"],
    )
    indian["opening_hours"] = "closed"

    french = make_restaurant(
        "french",
        ["catering.restaurant.french"],
    )

    assert rank_restaurants(
        [indian, french],
        ["catering.restaurant.indian"],
    ) == ["french"]


def test_preferred_restaurants_are_sorted_by_score():
    indian = make_restaurant(
        "indian",
        ["catering.restaurant.indian"],
        popularity=5,
    )

    italian = make_restaurant(
        "italian",
        ["catering.restaurant.italian"],
        popularity=7,
    )

    french = make_restaurant(
        "french",
        ["catering.restaurant.french"],
        popularity=10,
    )

    assert rank_restaurants(
        [french, indian, italian],
        [
            "catering.restaurant.indian",
            "catering.restaurant.italian",
        ],
    ) == ["italian", "indian", "french"]

def test_no_preferences_preserves_score_order():
    french = make_restaurant(
        "french",
        ["catering.restaurant.french"],
        popularity=10,
    )

    indian = make_restaurant(
        "indian",
        ["catering.restaurant.indian"],
        popularity=5,
    )

    assert rank_restaurants(
        [indian, french],
    ) == ["french", "indian"]