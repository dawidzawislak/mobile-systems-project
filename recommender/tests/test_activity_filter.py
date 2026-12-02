import pytest

from src.activity_filter import is_activity_allowed


@pytest.mark.parametrize(
    ("categories", "preferences", "expected"),
    [
        (["sport.fitness.fitness_centre"], [], False),
        (["sport.fitness.fitness_centre"], ["entertainment.museum"], False),
        (["sport.fitness.fitness_centre"], ["sport"], True),
        (["sport.fitness.fitness_centre"], ["sport.fitness"], True),
        (["sport.stadium"], ["sport.fitness"], False),
        (["building", "building.sport", "sport.stadium"], ["building"], False),
        (["activity.sport_club"], [], False),
        (["activity.sport_club"], ["activity.sport_club"], True),
        (["leisure.park"], [], True),
        (["leisure.park.garden"], ["entertainment.museum"], True),
        (["entertainment.theme_park"], [], True),
        (["leisure.spa.sauna"], ["leisure"], False),
        (["leisure.spa.sauna"], ["leisure.spa"], True),
        (["entertainment.activity_park.trampoline"], [], False),
        (["entertainment.activity_park.trampoline"], ["entertainment"], False),
        (
            ["sport.sports_centre", "entertainment.activity_park.climbing"],
            ["entertainment.activity_park.climbing"],
            True,
        ),
        (
            ["sport.sports_centre", "entertainment.activity_park.climbing"],
            ["entertainment.activity_park"],
            True,
        ),
    ],
)
def test_activity_filter(categories, preferences, expected):
    assert is_activity_allowed(categories, preferences) is expected