from collections.abc import Sequence

from src.category_matching import matches_any_category


OUTDOOR_CATEGORIES = (
    "leisure.park",
    "tourism.sights.memorial",
    "tourism.sights.square",
    "tourism.attraction.artwork",
)

UNKNOWN_HOURS_EXCLUSIONS = (
    "fee",
    "no_access",
    "access_limited",
    "building",
    "catering",
    "sport",
    "activity.sport_club",
    "religion.place_of_worship",
    "entertainment.museum",
    "entertainment.culture",
    "entertainment.cinema",
    "leisure.park.garden",
    "tourism.sights.memorial.tomb",
    "tourism.sights.memorial.aircraft",
)


def can_assume_outdoor_access(
    categories: Sequence[str],
    opening_hours: str | None,
) -> bool:
    """Allow selected outdoor attractions only when hours are missing."""
    if opening_hours is not None:
        if not isinstance(opening_hours, str) or opening_hours.strip():
            return False

    return (
        matches_any_category(categories, OUTDOOR_CATEGORIES)
        and not matches_any_category(categories, UNKNOWN_HOURS_EXCLUSIONS)
    )