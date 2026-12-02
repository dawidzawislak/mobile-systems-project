import pytest

from src.category_matching import matches_any_category, matches_category


@pytest.mark.parametrize(
    ("category", "preference", "expected"),
    [
        ("sport", "sport", True),
        ("sport.fitness.fitness_centre", "sport", True),
        ("sport", "sport.fitness", False),
        ("activity.sport_club", "sport", False),
        ("sporting_goods", "sport", False),
        ("building.commercial", "building", True),
        ("entertainment.cinema", "entertainment", True),
        ("catering.restaurant.indian", "catering.restaurant", True),
        ("catering.restaurant.french", "catering.restaurant.indian", False),
        ("catering.restaurant.indian", "catering.restaurant.ind", False),
        ("sport", "", False),
        ("", "sport", False),
    ],
)
def test_category_matching(category, preference, expected):
    assert matches_category(category, preference) is expected


def test_multiple_categories():
    assert matches_any_category(
        ["building", "entertainment.cinema"],
        ["sport", "entertainment"],
    )

    assert not matches_any_category(["sport"], ["sport.fitness"])
    assert not matches_any_category([], ["sport"])
    assert not matches_any_category(["sport"], [])