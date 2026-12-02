import pytest

from src.availability_policy import can_assume_outdoor_access


@pytest.mark.parametrize(
    ("categories", "opening_hours", "expected"),
    [
        (["leisure.park"], None, True),
        (["leisure.park.nature_reserve"], "", True),
        (["tourism.sights.memorial"], "   ", True),
        (["tourism.sights.square"], None, True),
        (["tourism.attraction.artwork"], None, True),
        (["entertainment.museum"], None, False),
        (["entertainment.cinema"], None, False),
        (["catering.restaurant"], None, False),
        (["leisure.park", "no_access"], None, False),
        (["leisure.park", "access_limited.private"], None, False),
        (["leisure.park.garden", "fee"], None, False),
        (["tourism.sights.memorial.monument", "fee"], None, False),
        (["tourism.sights.memorial.tomb"], None, False),
        (["tourism.sights.memorial.aircraft"], None, False),
        (["tourism.attraction.artwork", "building"], None, False),
        (["leisure.park", "sport.fitness"], None, False),
        (["leisure.park"], "closed", False),
        (["leisure.park"], "invalid opening hours", False),
        (["leisure.park"], "24/7", False),
        ([], None, False),
    ],
)
def test_outdoor_access_policy(categories, opening_hours, expected):
    assert can_assume_outdoor_access(
        categories,
        opening_hours,
    ) is expected